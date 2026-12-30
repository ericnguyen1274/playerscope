# PlayerScope v2

Football and basketball scouting platform. See `docs/VERIFICATION.md` for what has and has not been run.

## Run (Docker Desktop required)
    docker compose up --build
Open http://localhost:8000 and create an account. No `.env` is needed for local use.
Stop with Ctrl+C. Data is kept in the `playerscope_pgdata` volume.

To keep people signed in across restarts, copy `.env.example` to `.env` and set `JWT_SECRET`.

## Run without Docker
Needs Python 3.11+, PostgreSQL 15+ (with libpq on the library path).

    pip install -r backend/requirements.txt
    export DATABASE_URL=postgresql://USER:PASSWORD@localhost:5432/playerscope JWT_SECRET=<32+ characters>
    python backend/start.py

## Change the frontend
The built files in `frontend/dist` are served by the backend. After editing `frontend/src`:

    cd frontend && npm install && npm run build

`dist` is in `.gitignore`, so build before deploying from a git checkout.

## Tests
    pip install pytest PyJWT uvicorn starlette && bash scripts/test.sh   # Linux, PostgreSQL server binaries
    node scripts/e2e.cjs http://localhost:8000                           # needs playwright; throwaway database only

## Video analysis
`docker compose up --build` also builds the `ai` service (PyTorch and Ultralytics: a large first download).
1. Open a player, upload a video (MP4 H.264 or WebM).
2. When it finishes, open it and tap the player.
3. Click four pitch or court corners (fixed camera only) to get distance, zones and playing style.

The first video downloads the YOLO11 weights. Without a GPU, expect analysis to take much longer than the clip.

## Accounts
The first account is the admin. Admins assign reviewer roles in Settings. Only approved submissions
count as verified statistics.

## Online player search
In Player Explorer, type at least 3 letters. Matching players appear as cards with their photo; "Add to PlayerScope"
saves the player and photo to your database. Keys go in `.env` (never in the frontend), then run
`docker compose up --build`.

| Setting | Use |
|---|---|
| `API_FOOTBALL_KEY` | Football. Free key at https://dashboard.api-football.com (100 requests a day). Search by surname. |
| `THESPORTSDB_KEY` | Basketball, and football without the key above. The default free key `123` returns very few results. |

On a player page, **Online data** has two actions. "Update profile" re-reads height, weight, birth date, club, shirt
number and preferred foot; what arrives depends on the provider. "Load statistics" (football, needs `API_FOOTBALL_KEY`)
shows figures per competition for one season. The free API-Football plan is reported to cover 2022/23 to 2024/25 only.
These figures are kept apart from scout-verified statistics.

"Load full history" lists a player's clubs and loads up to six seasons per press (the free plan also limits requests
per minute and per day). Seasons your plan does not open are listed.

**Teams & Matches → Past seasons** shows results and a computed table for the top two divisions of England, Spain,
Italy, Germany and France, 2010/11 onwards, from [openfootball](https://github.com/openfootball/football.json)
(public domain, no key). A missing file is reported as such.

The integration has only been tested against a local stand-in, not the real services. Photos belong to their rights
holders: check each provider's terms before publishing them. No overall ratings are shown, because neither provider
supplies them here and they are not invented.

## Teams and leagues
`backend/app/data/catalogue.json` is loaded at start-up: 15 leagues in 7 countries or regions, season 2026/27
(2026 for VBA and WNBA). It does not update itself. NBA teams come from general knowledge; the others
were checked on the web on 2026-12-28. Edit the file, or add missing teams and leagues in the app.
