# Warehouse Management System — Backend API

Django 5 + Django REST Framework API for the 5×5 Warehouse Management System.

## Supported Runtime
- **Python**: 3.11+

## Local Setup

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
python manage.py migrate --noinput
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000 --noreload
```

## Environment Variables

| Variable | Description | Default |
| --- | --- | --- |
| `DJANGO_DEBUG` | Enable debug mode (`True`/`False`) | `True` |
| `DJANGO_SECRET_KEY` | Django cryptographic secret key | Dev fallback when `DEBUG=True` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hostnames | `127.0.0.1,localhost` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed frontend origins | `http://localhost:5173,http://127.0.0.1:5173` |
| `SQLITE_PATH` | Path to SQLite database file (for local evaluation) | `./db.sqlite3` |
| `DATABASE_URL` | PostgreSQL connection URL (for hosted deployment). For Supabase, use the IPv4 **Session Pooler** URL (`aws-0-<region>.pooler.supabase.com:5432`) rather than the IPv6-only direct `db.<ref>.supabase.co` host. | Unset |
| `EVAL_ADMIN_USERNAME` / `EVAL_ADMIN_PASSWORD` | Demo Admin credentials for `seed_demo` | `demo_admin` |
| `EVAL_AUDITOR_USERNAME` / `EVAL_AUDITOR_PASSWORD` | Demo Auditor credentials for `seed_demo` | `demo_auditor` |
| `EVAL_TECHNICIAN_USERNAME` / `EVAL_TECHNICIAN_PASSWORD` | Demo Technician credentials for `seed_demo` | `demo_technician` |

## Health Check
- `GET /api/health/` — unauthenticated readiness endpoint returning `200 OK` when the API and database are ready.
