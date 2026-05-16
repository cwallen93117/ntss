# NTSS

USHPA National Team Selection Series — modernized.

## Stack

- **Frontend:** React + TypeScript + Vite (`web/`)
- **Backend:** Django 5 + DRF (`api/`)
- **DB:** PostgreSQL 16
- **Queue:** Redis + RQ
- **Reverse proxy:** Caddy
- All services run via `docker compose`.

## Quick start

```bash
cp .env.example .env
# edit .env: set POSTGRES_PASSWORD and DJANGO_SECRET_KEY
docker compose up -d
docker compose logs -f
```

Then visit `http://<vm-ip>/` (React app) and `http://<vm-ip>/api/health/` (Django health endpoint).

## Services

| URL                          | Target            |
|------------------------------|-------------------|
| `/`                          | React app (Vite dev) |
| `/api/*`                     | Django API        |
| `/api/docs/`                 | Swagger UI        |
| `/admin/`                    | Django admin      |
| `/django-rq/`                | RQ dashboard      |

## Make targets

`make up | down | logs | ps | shell-api | shell-db | migrate | makemigrations | rebuild`

## Project layout

```
api/
  ntss/
    settings.py
    urls.py
    health/      # /api/health/
    public/      # public ranking endpoints (TBD)
    ranking/     # port of legacy recalc.php (TBD)
web/
  src/
caddy/
  Caddyfile
docker-compose.yml
```

## Phase status

- [x] Phase 0a — Proxmox VM bring-up
- [x] Phase 0b — Skeleton (Django + Vite + Postgres up)
- [ ] Phase 1 — Ranking engine port + golden tests
- [ ] Phase 2 — Public site (replaces index.php / pilot.php / competition.php)
- [ ] Phase 3 — Admin (Django admin customized)
- [ ] Phase 4 — Organizer self-serve (magic-link auth, upload wizard)
- [ ] Phase 5 — Long-tail parsers (Airscore JSON, PDF)
- [ ] Phase 6 — AWS migration

<!-- auto-deploy ping 2026-05-15T22:43:53.5306999-04:00 -->
