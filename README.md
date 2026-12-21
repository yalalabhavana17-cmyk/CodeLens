# CodeLens

An Agentic RAG system for codebase understanding and change impact analysis.

## Local setup

### Backend
1. Create and activate a Python 3.13 virtual environment in `backend`.
2. Install dependencies: `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and fill in the Google OAuth client ID, PostgreSQL URL, a random application signing secret, and Gemini API key.
4. Run `uvicorn main:app --reload` from the `backend` directory.

### Frontend
1. Run `npm install` from `frontend`.
2. Copy `.env.example` to `.env.local` and set the Google OAuth client ID and backend URL.
3. Run `npm run dev`.

## Google sign-in

1. In Google Cloud Console, create/select a project and configure the OAuth consent screen.
2. Create an OAuth 2.0 **Web application** client.
3. Add the local frontend origin `http://localhost:5173` and your production Vercel origin to Authorized JavaScript origins.
4. Set the client ID as `GOOGLE_CLIENT_ID` on the backend and `VITE_GOOGLE_CLIENT_ID` on the frontend. This uses Google Identity Services ID-token verification and does not require a client secret or redirect URI.
5. Configure the consent screen audience before sharing the app with reviewers.

## PostgreSQL

Create a PostgreSQL database (Neon is the suggested managed provider). Set `DATABASE_URL` to its TLS-enabled connection URL. The backend creates `users` and `analysis_history` tables on first Google sign-in.

This feature stores account details and analysis activity metadata only. Uploaded ZIP files, source code, and analysis output are not persisted by this history layer.

## Deploy backend to Render

1. Create a Render Web Service connected to this repository.
2. Set root directory to `backend`, build command to `pip install -r requirements.txt`, and start command to `uvicorn main:app --host 0.0.0.0 --port $PORT`.
3. Configure environment variables:
   - `DATABASE_URL`: PostgreSQL connection URL
   - `GOOGLE_CLIENT_ID`: Google Web OAuth client ID
   - `APP_JWT_SECRET`: random secret with at least 32 characters
   - `FRONTEND_ORIGIN`: exact Vercel origin, e.g. `https://your-app.vercel.app`
   - `GEMINI_API_KEY`: Gemini API key for AI features
4. Deploy and verify `https://YOUR-RENDER-SERVICE.onrender.com/health`.

Generate a signing secret locally with:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Deploy frontend to Vercel

1. Import the repository into Vercel and set the project root directory to `frontend`.
2. Add `VITE_API_BASE_URL` (your Render backend URL, no trailing slash) and `VITE_GOOGLE_CLIENT_ID` (same Google client ID).
3. Deploy. Add the final Vercel origin to Google Authorized JavaScript origins and Render's `FRONTEND_ORIGIN`; redeploy the backend if you change its environment.

## Notes

- Never commit real `.env` files or share API keys/secrets in chat.
- The API requires a valid signed-in session for analysis endpoints. `/`, `/health`, API docs, and Google sign-in are public.
- Analysis history is user-scoped and records endpoint activity timestamps, not analysis results.
- The current session token is held in browser session storage and expires after eight hours.
- The existing GAT/PyTorch dependencies make the backend comparatively large; verify the first Render build logs and service memory limits. Free hosting may sleep or be insufficient for this ML stack.
