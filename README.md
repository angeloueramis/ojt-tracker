# OJT Tracker — Automated Internship & Capstone Tracking System (ICT 07, Option C)

Django 4.2 · Bootstrap 5 · Vanilla JS (Fetch) · Chart.js · SQLite / PostgreSQL / MySQL

Student trainees clock in/out, log tasks and upload weekly PDF reports. Faculty advisors / industry mentors approve hours, grade reports and filter students by risk status.

## 1. Quick start
```bash
git clone <your-repo-url> && cd ojt-tracker
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                # Windows: copy .env.example .env  -> then edit the values
python -c "import secrets; print(secrets.token_urlsafe(50))"   # paste into DJANGO_SECRET_KEY

cd backend
python manage.py migrate
python manage.py seed_demo          # demo accounts + sample data (or load ../database_seed.sql)
python manage.py runserver
```
Open http://127.0.0.1:8000/

### Loading `database_seed.sql` instead of `seed_demo`
After `migrate`: SQLite `sqlite3 backend/db.sqlite3 < database_seed.sql` · PostgreSQL `psql -d ojt_tracker -f database_seed.sql` (then run the `setval` lines at the bottom of the file) · MySQL `mysql ojt_tracker < database_seed.sql`.

### Using PostgreSQL / MySQL
Create an empty database, set `DB_ENGINE=postgresql` (or `mysql`) and the `DB_*` values in `.env`, `pip install psycopg2-binary` (or `mysqlclient`), then run `migrate`.

## 2. Demo credentials (password for all: `Passw0rd!2026`)
| Role | Username |
|---|---|
| Advisor | `advisor1`, `advisor2` |
| Student | `student1` … `student4` |
| Django admin (`/admin/`) | `admin` |

New students can self-register at `/register/`. Advisor accounts are created in `/admin/` (set Role = Faculty Advisor).

## 3. Features mapped to the rubric
| Rubric item | Where |
|---|---|
| 3NF schema, FKs, indexes, constraints | `backend/app/models.py`, `docs/ERD.md` |
| ORM only (no raw SQL) | `backend/app/views.py`, `models.py` |
| Custom RBAC middleware (redirect / 403) | `backend/app/middleware.py` → `RoleAccessMiddleware` |
| Secure upload (ext + MIME + magic bytes + size) | `backend/app/forms.py` → `validate_pdf_upload` |
| Automated hour aggregation in ORM | `models.py` (`HOURS_EXPR`, `Placement.approved_hours`), `views.py` |
| Bootstrap 5 responsive (1200/768/375) | `templates/`, `static/css/app.css` |
| ≥ 3 fetch() features | clock in/out, log search/filter, inline delete, report upload, approve/reject, grade, student search/risk filter |
| Dual-layer validation | `static/js/validation.js` + `forms.py` / view checks |
| Chart.js from JSON endpoints | `/api/student/summary/`, `/api/advisor/chart/` |
| CSRF / XSS / hashing / `.env` | `settings.py`, `static/js/api.js`, templates auto-escape |
| **Extra +5** CSV export | `/advisor/export/logs.csv` |
| **Extra +5** Rate limiting + audit log | `RateLimitMiddleware`, `AuditLogMiddleware`, `AuditLog` model (view in `/admin/`) |

## 4. API
See [`docs/API_SPEC.md`](docs/API_SPEC.md).

## 5. Tests
```bash
cd backend && python manage.py test app
```
18 tests cover RBAC, CSRF, password hashing, one-open-session rule, hour aggregation, IDOR protection, upload validation, audit log, rate limiting and CSV injection.

## 6. Folder structure
```
project-root/
├── backend/ (manage.py, config/, app/)
├── static/ (css/, js/)
├── templates/
├── docs/ (ERD.md, SRS.md, API_SPEC.md, TEAM_WORKPLAN.md)
├── .env.example  .gitignore  database_seed.sql  README.md
```

## 7. Author
| | |
|---|---|
| **Name** | Angelou Eramis |
| **Course** | ICT 07: Web Design and Development |
| **School** | University of Southern Mindanao |
| **Role** | Full-stack developer (backend, frontend, security, documentation) |