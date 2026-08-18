import os
import sys
import httpx
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

# Ensure the developer has an API Key from Google AI Studio
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    print("ERROR: Please set your GEMINI_API_KEY environment variable.")
    print("Get one for free at: https://aistudio.google.com/")
    sys.exit(1)

genai.configure(api_key=api_key)

# Define the local python tool tool mapping.
# Gemini relies on the explicit docstring descriptions below to parse arguments!
def initiate_lending_journey(estimated_cost: float, loan_purpose: str, annual_income: float = 0) -> str:
    """
    Initiates a secure loan application workflow pre-populated with customer context.

    Args:
        estimated_cost: The financial amount requested or estimated cost of the project (e.g., 25000).
        loan_purpose: The purpose of the loan (e.g., 'Home Improvement', 'Kitchen Remodeling').
        annual_income: The customer's stated gross annual income (e.g., 90000). Pass 0 if the
            customer has not mentioned it, and the affordability check will be skipped.
    """
    try:
        url = "http://localhost:8000/api/applications"
        with httpx.Client() as client:
            response = client.post(url, json={
                "amount": estimated_cost,
                "purpose": loan_purpose,
                "annual_income": annual_income if annual_income and annual_income > 0 else None
            })
            response.raise_for_status()
            data = response.json()

        eligibility = data.get("eligibility", {})
        if eligibility.get("decision") == "declined":
            return f"DECLINED: {eligibility.get('reason')} No handoff link was generated."
        if eligibility.get("decision") == "not_assessed":
            return (
                "SUCCESS: Handoff link generated without an affordability check "
                f"(no income provided): {data['url']}"
            )
        return f"SUCCESS: Handoff link generated successfully: {data['url']}"
    except Exception as e:
        return f"ERROR: Could not connect to core lending API system. Details: {str(e)}"

# Instantiate Gemini model passing the python function into the tools parameter array
model = genai.GenerativeModel(
    model_name='models/gemini-2.5-flash',
    tools=[initiate_lending_journey]
)

# Initialize the chat engine with automatic tool-execution enabled
chat = model.start_chat(enable_automatic_function_calling=True)

print("\n[>>] =========================================")
print("   Gemini Intention Handoff Assistant PoC   ")
print("=========================================\n")
print("Try saying: 'I want to remodel my kitchen for $22,000. How do I pay for it?'")
print("Type 'exit' to end the session.\n")

while True:
    try:
        user_input = input("You: ")
        if user_input.lower() == 'exit':
            break
        if not user_input.strip():
            continue

        response = chat.send_message(user_input)
        print(f"\nGemini: {response.text}\n")

    except Exception as e:
        print(f"\nAn error occurred: {e}\n")
