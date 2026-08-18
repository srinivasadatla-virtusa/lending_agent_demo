from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import uuid
import re
import os

# Optional Gemini integration (will be used only if GEMINI_API_KEY is set)
try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except Exception:
    GEMINI_AVAILABLE = False

app = FastAPI(title="Lending Gemini PoC API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store for draft applications
APPLICATION_STORE = {}

DEFAULT_MAX_LOAN_TO_INCOME = 0.5

_MONEY = r"\$?\s?([\d,]+(?:\.\d+)?)\s*(k)?"

# Patterns where a currency figure describes earnings rather than a loan request.
# Matched directionally (cue before the figure, or annual-period cue after it) so a
# figure in one clause is not claimed by an income word in the next.
INCOME_PATTERNS = (
    r"(?:annual\s+|gross\s+|yearly\s+)*(?:income|salary|earnings|wage|wages)\s*"
    r"(?:of|is|are|:|at|about|around|approximately|roughly)?\s*" + _MONEY,
    r"(?:earn|earns|earning|make|makes|making|take\s+home|bring\s+in|"
    r"am\s+paid|get\s+paid|paid)\s*"
    r"(?:about|around|approximately|roughly)?\s*" + _MONEY,
    _MONEY + r"\s*(?:/|per\s+|a\s+)(?:year|yr|annum)\b",
    _MONEY + r"\s*(?:annually|p\.?a\.?)\b",
)


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None

class ChatResponse(BaseModel):
    response: str
    session_id: str
    url: Optional[str] = None

class ApplicationCreate(BaseModel):
    amount: float
    purpose: str
    annual_income: Optional[float] = None

class Eligibility(BaseModel):
    decision: str
    reason: str
    loan_to_income_ratio: Optional[float] = None
    max_loan_to_income_ratio: float

class ApplicationData(BaseModel):
    token: str
    amount: float
    purpose: str
    annual_income: Optional[float] = None
    status: str
    eligibility: Eligibility


def _max_loan_to_income():
    """Affordability limit as a fraction of annual income. Override with
    AFFORDABILITY_MAX_LOAN_TO_INCOME (e.g. 0.4 for 40%)."""
    try:
        value = float(os.getenv("AFFORDABILITY_MAX_LOAN_TO_INCOME", DEFAULT_MAX_LOAN_TO_INCOME))
    except (TypeError, ValueError):
        return DEFAULT_MAX_LOAN_TO_INCOME
    if value <= 0:
        return DEFAULT_MAX_LOAN_TO_INCOME
    return value


def _parse_money(digits: str, thousands_suffix: Optional[str]):
    try:
        value = float(digits.replace(",", ""))
    except ValueError:
        return None
    if thousands_suffix:
        value *= 1000
    return value


def _money_matches(message: str):
    """Find currency-like figures. Returns (value, start, end) per figure, where
    start/end bound the digits themselves so spans can be compared reliably.
    """
    matches = []
    for match in re.finditer(_MONEY + r"\b", message, re.IGNORECASE):
        value = _parse_money(match.group(1), match.group(2))
        if value is None:
            continue
        matches.append((value, match.start(1), match.end(1)))
    return matches


def _detect_income(message: str):
    """Find a figure that describes annual earnings. Returns (value, (start, end))
    for the earliest such figure, or None.
    """
    found = None
    for pattern in INCOME_PATTERNS:
        for match in re.finditer(pattern, message, re.IGNORECASE):
            value = _parse_money(match.group(1), match.group(2))
            if value is None:
                continue
            span = match.span(1)
            if found is None or span[0] < found[1][0]:
                found = (value, span)
    return found


def _detect_amount_purpose_and_income(message: str):
    """Simple heuristic to extract a loan amount, purpose, and annual income
    from a user message. Returns (amount, purpose, annual_income), any of
    which may be None.
    """
    income_hit = _detect_income(message)
    annual_income = income_hit[0] if income_hit else None
    income_span = income_hit[1] if income_hit else None

    amount = None
    for value, start, end in _money_matches(message):
        if income_span and start < income_span[1] and end > income_span[0]:
            continue
        amount = value
        break

    # Try to find purpose after words like 'for' or 'for a'
    purpose = None
    purpose_match = re.search(r"for\s+(?:a\s+)?([\w\s]+?)(?:\.|\,|$)", message, re.IGNORECASE)
    if purpose_match:
        purpose = purpose_match.group(1).strip()

    # If no explicit purpose, look for keywords
    if not purpose:
        keywords = ["home", "kitchen", "remodel", "business", "car", "education", "improvement"]
        for kw in keywords:
            if kw in message.lower():
                purpose = kw
                break

    return amount, purpose, annual_income


def _detect_amount_and_purpose(message: str):
    """Backwards-compatible wrapper returning (amount, purpose)."""
    amount, purpose, _ = _detect_amount_purpose_and_income(message)
    return amount, purpose


def _evaluate_affordability(amount: float, annual_income: Optional[float]):
    """Decide whether a requested amount is affordable against annual income.
    The limit is inclusive: a request exactly at the limit is approved.
    """
    limit = _max_loan_to_income()

    if annual_income is None:
        return {
            "decision": "not_assessed",
            "reason": "No annual income was provided, so affordability could not be assessed.",
            "loan_to_income_ratio": None,
            "max_loan_to_income_ratio": limit,
        }

    if annual_income <= 0:
        return {
            "decision": "declined",
            "reason": "The stated annual income must be greater than zero.",
            "loan_to_income_ratio": None,
            "max_loan_to_income_ratio": limit,
        }

    ratio = amount / annual_income
    if ratio <= limit:
        decision = "approved"
        reason = (
            f"The requested amount is {ratio:.0%} of the stated annual income, "
            f"within the {limit:.0%} affordability limit."
        )
    else:
        decision = "declined"
        reason = (
            f"The requested amount is {ratio:.0%} of the stated annual income, "
            f"above the {limit:.0%} affordability limit."
        )

    return {
        "decision": decision,
        "reason": reason,
        "loan_to_income_ratio": round(ratio, 4),
        "max_loan_to_income_ratio": limit,
    }


def _create_application(amount: float, purpose: str, annual_income: Optional[float] = None):
    token = str(uuid.uuid4())
    eligibility = _evaluate_affordability(amount, annual_income)
    entry = {
        "token": token,
        "amount": amount,
        "purpose": purpose,
        "annual_income": annual_income,
        "status": "declined" if eligibility["decision"] == "declined" else "draft",
        "eligibility": eligibility,
    }
    APPLICATION_STORE[token] = entry
    return entry


def _application_url(token: str):
    return f"http://localhost:3000/apply.html?token={token}"


@app.post("/api/applications")
def create_application(payload: ApplicationCreate):
    entry = _create_application(payload.amount, payload.purpose, payload.annual_income)
    declined = entry["eligibility"]["decision"] == "declined"
    return {
        "token": entry["token"],
        "url": None if declined else _application_url(entry["token"]),
        "status": entry["status"],
        "eligibility": entry["eligibility"],
    }


@app.get("/api/applications/{token}")
def get_application(token: str):
    entry = APPLICATION_STORE.get(token)
    if not entry:
        raise HTTPException(status_code=404, detail="Application not found")
    return entry


@app.post("/api/chat")
def chat_endpoint(req: ChatRequest):
    session_id = req.session_id or str(uuid.uuid4())
    message = req.message or ""

    # Try to use Gemini (optional) to extract intent if available
    if GEMINI_AVAILABLE and os.getenv("GEMINI_API_KEY"):
        try:
            genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
            model = genai.GenerativeModel(model_name="models/gemini-2.5-flash")
            # For a PoC we do a quick text completion to echo back intent detection
            resp = model.generate(prompt=message, max_output_tokens=200)
            # Note: In a production setup you'd parse structured tool calls from Gemini responses
            assistant_text = resp.last
        except Exception:
            assistant_text = None
    else:
        assistant_text = None

    # If Gemini didn't produce a usable answer, fall back to heuristics
    if not assistant_text:
        # Basic acknowledgement
        assistant_text = "Thanks — I heard you."

    # Detect lending intent, amounts, and stated income
    amount, purpose, annual_income = _detect_amount_purpose_and_income(message)
    if amount and purpose:
        entry = _create_application(amount, purpose, annual_income)
        eligibility = entry["eligibility"]
        limit = eligibility["max_loan_to_income_ratio"]

        if eligibility["decision"] == "declined":
            if annual_income:
                response_text = (
                    f"Thanks — based on the annual income you mentioned (${int(annual_income):,}), "
                    f"a ${int(amount):,} loan for '{purpose}' is above our affordability guideline.\n"
                    f"We can currently consider up to {limit:.0%} of annual income, "
                    f"which is about ${int(annual_income * limit):,}.\n"
                )
            else:
                response_text = (
                    f"Thanks — I can't take a ${int(amount):,} request for '{purpose}' any further. "
                    f"{eligibility['reason']}\n"
                )
            response_text += (
                "I haven't started an application. If that income figure isn't right, or you'd like "
                "to try a smaller amount, tell me and we'll take another look."
            )
            return {
                "response": response_text,
                "session_id": session_id,
                "url": None,
                "eligibility": eligibility,
            }

        url = _application_url(entry["token"])
        response_text = (
            f"Great — I've created a draft loan application for ${int(amount):,} for '{purpose}'.\n"
        )
        if eligibility["decision"] == "approved":
            response_text += (
                f"Based on the annual income you mentioned (${int(annual_income):,}), this is within "
                f"our {limit:.0%} affordability guideline.\n"
            )
        else:
            response_text += (
                "Let me know your annual income and I can check it against our affordability "
                "guideline before you submit.\n"
            )
        response_text += f"You can finish the application here: {url}"

        return {
            "response": response_text,
            "session_id": session_id,
            "url": url,
            "eligibility": eligibility,
        }

    # No lending intent detected — return a friendly reply
    return {"response": assistant_text, "session_id": session_id}


@app.post("/api/chat/reset")
def reset_chat():
    new_session = str(uuid.uuid4())
    return {"success": True, "new_session_id": new_session}
