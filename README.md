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

Environment
- Optionally create a `.env` with GEMINI_API_KEY to enable the google-generativeai integration in the backend. If not provided, the backend will use a heuristic extractor to find amounts and purposes in user messages.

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

Notes
- Applications are stored in-memory (non-persistent) for this PoC.
- The backend includes optional google-generativeai usage when GEMINI_API_KEY is set in the environment, but it falls back to simple heuristics if unavailable.

