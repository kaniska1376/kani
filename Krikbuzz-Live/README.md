# Krikbuzz Live

A mobile-first simulated T20 match centre with persistent ball events, fan accounts, predictions, leaderboard and moderated chat.

## Run locally
```sh
cd Krikbuzz-Live
python -m venv .venv
# Activate the virtual environment
pip install -r requirements.txt
python app.py
```
Open http://localhost:5000. Set SECRET_KEY to a strong random value before deployment. Set DB_PATH to a writable persistent SQLite path. ADMIN_EMAIL grants admin on first signup for that email; configure before registering and protect access to registration in production.

## API
- GET /api/health, /api/matches
- POST /api/auth/signup and /api/auth/login
- GET /api/matches/demo/balls?since=0
- WS /ws?matchId=demo&since=0
- POST /api/matches/demo/predictions (innings, over [zero-based], bucket)
- GET /api/matches/demo/leaderboard
- GET/POST /api/matches/demo/chat
- POST /api/matches/demo/ask
- POST /api/matches/demo/simulate (admin)
Authenticated requests use Bearer tokens. Predictions lock when an over starts. Exact bucket earns 10 points; adjacent bucket earns 3. Chat is limited to five messages per ten seconds per user.

## Deployment
Use a single worker with threads: `gunicorn -w 1 --threads 20 -b 0.0.0.0:$PORT app:app`. Configure WebSocket upgrade support and a persistent disk. SQLite and the in-process simulator are designed for a single instance. No live deployment has been configured yet.
