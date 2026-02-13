AI GitHub Dev Assistant

Full‑stack example app (Next.js frontend + FastAPI backend) that lets you connect your GitHub account, select a repository, run an AI prompt to modify files, preview diffs, and commit/push changes.

Requirements
- Python 3.9+
- Node 18+

Setup

1) Copy .env.example -> .env and fill values

2) Backend
   cd backend
   python -m venv .venv
   . .venv/bin/activate   # or .\.venv\Scripts\activate on Windows
   pip install -r requirements.txt
   uvicorn main:app --reload --port 8000

3) Frontend
   cd frontend
   npm install
   npm run dev

Usage
- Open http://localhost:3000
- Click "Login with GitHub" which opens GitHub OAuth popup
- Select a repo, enter an AI prompt and Run AI
- Preview diffs and Push to the repository

Notes
- This is an example. The AI step is a mock function `generate_code` in backend/generate_code.py.
- Do not use this code with production credentials without auditing security (token handling, storage, and cloning with tokens in URLs).
