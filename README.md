# Lending Gemini PoC

This repository is a small proof-of-concept that demonstrates using Google Gemini (optional) with a chat UI to create pre-populated loan applications.

What I added
- server/api.py — FastAPI backend with endpoints:
  - POST /api/chat
  - POST /api/chat/reset
  - POST /api/applications
  - GET /api/applications/{token}
- frontend/
  - index.html — Chat UI
  - apply.html — Pre-populated application form
  - css/style.css — Basic styling
  - js/chat.js — Frontend chat logic

Requirements
- Python 3.10+
- Install dependencies:

```bash
pip install -r requirements.txt
```

Income capture & affordability check
- The chat extractor now also picks up a stated gross annual income ("I earn $90,000 a year", "my salary is 80k", "gross income of $120,000 p.a.") alongside the loan amount and purpose.
- Every application is evaluated against a loan-to-income limit, which defaults to 50% of annual income and is inclusive — a request exactly at the limit is approved.
- Three outcomes:
  - `approved` — a draft application is created and the handoff link is returned.
  - `declined` — the record is stored with status `declined` and **no** handoff link is issued. The application page shows the reason and does not render the form.
  - `not_assessed` — no income was mentioned, so the draft is created as before and the page invites the applicant to supply income.

Environment
- Optionally create a `.env` with GEMINI_API_KEY to enable the google-generativeai integration in the backend. If not provided, the backend will use a heuristic extractor to find amounts and purposes in user messages.
- `AFFORDABILITY_MAX_LOAN_TO_INCOME` sets the affordability limit as a fraction of annual income (default `0.5`). Invalid or non-positive values fall back to the default.

Run
1. Start the backend API:

```bash
python -m uvicorn server.api:app --host localhost --port 8000
```

2. Serve the frontend (from repository root):

```bash
cd frontend
python -m http.server 3000
```

3. Open the chat UI:

http://localhost:3000/

Testing
- In the chat box type: "I want to remodel my kitchen for $22,000" and press Send. The backend should detect the amount and purpose and return a link to a pre-populated application.
- Click the application link to open the form at apply.html (it will fetch application details by token).
- Affordability approve: "I want to remodel my kitchen for $22,000 and I earn $90,000 a year" — 24% of income, so a link is returned and the form shows the income and a passed check.
- Affordability decline: "I need $30,000 for a car, my annual income is $40,000" — 75% of income, so no link is issued and the reply explains the limit.
- Boundary: with the default limit, $45,000 against $90,000 income is approved and $45,001 is declined.

Notes
- Applications are stored in-memory (non-persistent) for this PoC.
- The backend includes optional google-generativeai usage when GEMINI_API_KEY is set in the environment, but it falls back to simple heuristics if unavailable.

