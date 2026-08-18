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

class ApplicationData(BaseModel):
    token: str
    amount: float
    purpose: str
    status: str


def _detect_amount_and_purpose(message: str):
    """Simple heuristic to extract an amount and purpose from a user message.
    Returns (amount: float|None, purpose: str|None)
    """
    # Find first currency-like pattern, e.g. $22,000 or 22000
    amount = None
    amount_match = re.search(r"\$?([\d,]+(?:\.\d+)?)", message)
    if amount_match:
        try:
            amt_text = amount_match.group(1).replace(",", "")
            amount = float(amt_text)
        except Exception:
            amount = None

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

    return amount, purpose


@app.post("/api/applications")
def create_application(payload: ApplicationCreate):
    token = str(uuid.uuid4())
    APPLICATION_STORE[token] = {
        "token": token,
        "amount": payload.amount,
        "purpose": payload.purpose,
        "status": "draft",
    }
    url = f"http://localhost:3000/apply.html?token={token}"
    return {"token": token, "url": url}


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

    # Detect lending intent and amounts
    amount, purpose = _detect_amount_and_purpose(message)
    if amount and purpose:
        app_token = str(uuid.uuid4())
        APPLICATION_STORE[app_token] = {
            "token": app_token,
            "amount": amount,
            "purpose": purpose,
            "status": "draft",
        }
        url = f"http://localhost:3000/apply.html?token={app_token}"
        response_text = (
            f"Great — I've created a draft loan application for ${int(amount):,} for '{purpose}'.\n"
            f"You can finish the application here: {url}"
        )
        return {"response": response_text, "session_id": session_id, "url": url}

    # No lending intent detected — return a friendly reply
    return {"response": assistant_text, "session_id": session_id}


@app.post("/api/chat/reset")
def reset_chat():
    new_session = str(uuid.uuid4())
    return {"success": True, "new_session_id": new_session}
