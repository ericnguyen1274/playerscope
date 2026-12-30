# Architecture

One Starlette process serves `/api/v1` and the built React app. PostgreSQL stores the data.
`ai-engine` will be a separate worker (Phase 7).

## Differences from the specification
The build environment could not install packages, so these were chosen to keep everything tested:

| Specified | Used now |
|---|---|
| FastAPI | Starlette (the framework FastAPI is built on). No generated API docs. |
| SQLAlchemy, Alembic | Plain parameterised SQL; `app/db/migrate.py` applies numbered SQL files. |
| psycopg | `app/db/pg.py`, a small libpq client, one connection per request. Replace before production. |
| Vite, React Router, TanStack Query | esbuild and small hooks in `frontend/src/lib.tsx`. |
| Tailwind, Recharts, Lucide | Hand-written CSS and SVG. |

The frontend is not type-checked, because React type definitions were unavailable.

## Data rules
- Database: sport and season consistency, one active submission per scout, player and match, one current
  verified value per statistic, append-only audit log.
- Application: per-sport metric validation, percentages derived and never typed, only the author edits or
  submits, scouts see only their own submissions, submitted values do not reach verified statistics.

## External providers
`app/providers.py` searches API-Football or TheSportsDB from the server. Import refetches by provider ID, records it in
`player_external_ids` to prevent duplicates, and downloads photos only from the providers' image hosts.

## Video and reports
The app stores uploads and queues `analysis_jobs`; `ai-engine/worker.py` processes them. Identity is mapped by a
person. Movement figures are estimates and never enter verified statistics. Reports are rule-based; an
optional language model can rewrite the same evidence. An admin may approve their own submission (audited);
reviewers may not.

## Not built yet
Automatic pass, shot and ball-event detection (maps are placed by the scout); automatic pitch calibration; team tactics and
lineup comparison; match image and document upload; NBA provider and automatic sync of squads or match statistics; rate limits beyond login.
