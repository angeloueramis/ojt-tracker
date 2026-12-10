# Team Work Plan — ICT 07 Senior Project (OJT Tracker, Django)

Two partners, two parts, one shared start and one shared finish. **Both of you must be able to explain the whole system in the defense**, so Step 0 and Step 9 are done together.

| | Part A — Backend & Security | Part B — Frontend & Async UX |
|---|---|---|
| Rubric points owned | Backend/DB **30** + Security/Git **15** = **45** | Frontend UI/UX **25** + JS Async **20** = **45** |
| Shared | Documentation & Defense **10** (A writes SRS, ERD, API spec; B writes README, screenshots, demo script) | |
| Main folders | `backend/`, `database_seed.sql`, `.env.example`, `docs/ERD.md`, `docs/API_SPEC.md`, `docs/SRS.md` | `templates/`, `static/`, `README.md` |
| Git branches | `feature/backend-*` | `feature/frontend-*` |

---
## Step 0 — Together (about 1 hour)
1. Pick the theme: **Option C (OJT Tracker)**, stack: **Django 4.2 + Bootstrap 5 + Fetch + Chart.js** (max 3 members, you are 2: fine).
2. Create a **private GitHub repo**, add your partner and your adviser/instructor if required. Add `.gitignore` and `.env.example` first (they are in this project).
3. Create the folder structure from section 7 of the guidelines (already done in this project).
4. Agree on the **API contract** (`docs/API_SPEC.md`). This is what lets you work in parallel: Part B codes against the URLs and JSON shapes while Part A builds them.
5. Rules: never commit to `main` directly; open a Pull Request, the *other* partner reviews and merges; small commits with clear messages (`feat:`, `fix:`, `docs:`). The rubric grades "git commit history cleanliness" and each partner's contribution is visible there.

```bash
git init && git add . && git commit -m "chore: project skeleton, gitignore, env template"
git branch -M main && git remote add origin <url> && git push -u origin main
git checkout -b feature/backend-models        # Partner A
git checkout -b feature/frontend-base         # Partner B
```

---
# PART A — Backend, Database & Security (45 pts)

### A1. Environment & settings (`backend/config/settings.py`)
* `python -m venv venv`, `pip install -r requirements.txt`, copy `.env.example` → `.env`.
* Settings read **everything secret** from `.env` (`DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DB_*`). Check with `git status` that `.env` is **not** tracked.
* Commit: `feat: env-based settings with dotenv`

### A2. Database design in 3NF (`backend/app/models.py`, `docs/ERD.md`)
* Tables: `User` (custom, with `role`), `Company`, `Placement`, `TimeLog`, `Report`, `AuditLog`.
* Declare PKs, FKs, **indexes** and **constraints** explicitly (see `Meta.constraints` / `Meta.indexes`).
* Never store hours: derive them from `clock_in`/`clock_out` (this is your 3NF argument).
* Run `python manage.py makemigrations && python manage.py migrate`.
* Commit: `feat: 3NF models with constraints and indexes`

### A3. Authentication & registration (`forms.py`, `views.py`, `urls.py`)
* Django's `UserCreationForm` → PBKDF2-SHA256 salted hashes (explicit in `PASSWORD_HASHERS`).
* Student registration creates the `Placement` in one `transaction.atomic()`.
* Commit: `feat: login, logout, student registration`

### A4. RBAC middleware (`middleware.py` → `RoleAccessMiddleware`)
* Not logged in → redirect to `/login/` (JSON `401` for `/api/`). Wrong role → **HTTP 403** + `403.html`.
* Test it by hand: log in as a student and open `/advisor/`.
* Commit: `feat: role-based access control middleware`

### A5. Student API (`views.py`)
`clock-in`, `clock-out`, `summary`, `logs` (search/filter), `DELETE log`, `reports` (list/upload).
* DB constraint `one_open_session_per_placement` stops double clock-ins; the view maps the `IntegrityError` to HTTP 409.
* **Secure upload**: `validate_pdf_upload()` checks extension, MIME type, size ≤ 5 MB and the `%PDF-` signature; the file name on disk is server-generated; files live **outside** the public static/media URLs and are served only by `download_report` after an ownership check.
* Commit: `feat: student API with secure PDF upload`

### A6. Advisor API (`views.py`)
`students` (search + risk filter), `chart`, `logs`, `review` (approve/reject), `reports`, `grade`.
* **Object-level authorization**: every query is scoped with `placement__advisor=request.user` (prevents IDOR). A 404 is returned for another advisor's records.
* Hour totals use **one annotated query** (`Sum(..., filter=Q(...))`), not a query per student.
* Commit: `feat: advisor API with scoped queries and ORM aggregation`

### A7. Security hardening (15 pts, audited at defense)
| Control | Where | How to demonstrate |
|---|---|---|
| SQL injection | ORM only, zero raw SQL | grep the repo for `raw(`/`execute(` → none |
| CSRF | `CsrfViewMiddleware` + `X-CSRFToken` header in `api.js` | `curl -X POST` without token → 403 |
| XSS | template auto-escape; `esc()`/`textContent` in JS | register as `<script>alert(1)</script>` → shown as text |
| Password hashing | PBKDF2-SHA256 | open the DB: `pbkdf2_sha256$600000$...` |
| Secrets | `.env` + `.gitignore` | `git ls-files | grep .env` → only `.env.example` |
| Cookies/headers | `HttpOnly`, `SameSite`, `nosniff`, `X-Frame-Options: DENY`, `Secure` when `DEBUG=False` | browser dev tools |
* Commit: `feat: security headers and cookie hardening`

### A8. Seed data & tests
* `python manage.py seed_demo`, then `python manage.py export_seed_sql ../database_seed.sql`.
* `python manage.py test app` must show all tests passing (18 included).
* Commit: `test: security and API tests`, `feat: demo seed data and SQL export`

### A9. Extra credit (+10) — Part A owns both
1. **CSV export**: `export_logs_csv` (cells starting with `= + - @` are neutralised to stop CSV/Excel formula injection).
2. **Rate limiting + audit logging**: `RateLimitMiddleware` (HTTP 429 + `Retry-After`) and `AuditLogMiddleware` (IP, timestamp, action → `AuditLog`, visible in `/admin/`).
* Commit: `feat(extra): csv export, rate limiting, audit log`

**Part A is done when:** all API endpoints in `docs/API_SPEC.md` answer correctly, tests pass, ERD/SRS/API docs are written, and the security table above can be demonstrated live.

---
# PART B — Frontend, UX & Asynchronous JS (45 pts)

### B1. Base layout & design system (`templates/base.html`, `static/css/app.css`)
* Bootstrap 5.3 via CDN + **custom CSS variables** (`--pine`, `--amber`…) overriding Bootstrap tokens; one typeface (Public Sans).
* Navbar collapses on mobile, skip-link, visible focus, toast container, `<meta name="csrf-token">`.
* Commit: `feat: base layout, theme variables, navbar`

### B2. Auth pages (`registration/login.html`, `register.html`, `403.html`, `404.html`)
* HTML5 validation attributes (`required`, `minlength`, `type=date`) + `validation.js` that adds Bootstrap's `was-validated` and focuses the first invalid field.
* Commit: `feat: login and registration UI with client-side validation`

### B3. Fetch helper (`static/js/api.js`)
* One `api()` wrapper: adds `X-CSRFToken` on every non-GET, sends JSON or `FormData`, handles `401` (redirect), never throws on HTTP errors.
* `esc()` for every value put into `innerHTML` (**XSS defence**), `toast()` using `textContent`.
* Commit: `feat: CSRF-aware fetch wrapper and XSS-safe helpers`

### B4. Student dashboard (`student_dashboard.html`, `student.js`)
* **Punch-clock card** (live HH:MM:SS timer) → Clock in = `fetch POST`; Clock out opens a **Bootstrap Modal** with a validated textarea.
* **Progress bar + hours** from `/api/student/summary/`.
* **Chart.js** stacked bar (approved vs pending hours per week) from the same JSON.
* **Logs table** with debounced search + status filter (AJAX), **inline row deletion** with confirm modal.
* **Offcanvas** "Weekly reports" panel: client-side PDF check (type + 5 MB) then `FormData` upload.
* Commit (split into several): `feat: punch clock`, `feat: progress and weekly chart`, `feat: async log table`, `feat: report upload offcanvas`

### B5. Advisor dashboard (`advisor_dashboard.html`, `advisor.js`)
* Students table: **AJAX search + risk filter** (no reload), progress bars, status chips.
* **Two Chart.js charts** (completion per student, risk doughnut) from `/api/advisor/chart/`.
* Tabs: *Logs to review* → **review modal** (approve / reject with required reason); *Reports* → **grade modal** (0-100 validated).
* CSV export button.
* Commit: `feat: advisor tables, charts, review and grade modals`

### B6. Responsive QA (25 pts live on this)
Test at **1200 px, 768 px and 375 px** (Chrome DevTools → device toolbar). Rules: no horizontal page scrollbar (tables sit inside `.table-wrap`), buttons full-width on mobile, tap targets ≥ 44 px. Take 3 screenshots per page for the docs.

### B7. Accessibility & feedback components
Labels on every input, `aria-label` on charts/progress bars, toasts with `role=status/alert`, disabled buttons while a request is in flight, helpful empty states ("No logs match…").

### B8. Documentation (shared 10 pts)
Write `README.md` (setup, credentials, features), add screenshots to `docs/`, write a **5-minute demo script** (see below).

**Part B is done when:** every page works at the three widths, ≥ 3 features use `fetch()` without reloads (you have 8), at least one Chart.js chart is fed by JSON, and client + server validation both visibly work.

---
# Step 9 — Together: integration, rehearsal, submission

### Integration order
1. Merge A's branches first, then B's (or vice versa); pull `main` often.
2. Run the full demo on a **fresh clone** with a fresh virtualenv and an empty DB: follow your own README exactly.
3. Fix whatever breaks, commit on a branch, PR, merge.

### Demo script (5 minutes)
1. Register a student (show client-side error, then server-side error such as duplicate student number).
2. Clock in → clock out in the modal → see it as *pending* + chart update. Delete a pending log inline.
3. Upload a non-PDF (rejected), then a real PDF.
4. Log in as advisor → filter *At risk* → approve one log, reject one with a reason → progress changes.
5. Grade the report. Export CSV.
6. Show the security proof table (A7) and `/admin/` audit log.

### Questions to rehearse (each partner answers both sides)
* Why is this schema in 3NF? Why don't you store hours? (A)
* How does the middleware decide 401 vs 403? Why can't advisor 2 approve advisor 1's logs? (A)
* How does CSRF protection work for `fetch()`? Where does the token come from? (A + B)
* Where could XSS happen in the JS table, and how did you stop it? (B)
* What is the difference between client-side and server-side validation, and why both? (B + A)
* How do you prevent a fake PDF from being uploaded? (A)
* How does the chart get its data? What happens if the request fails? (B)

### Final compliance checklist (tick before the Sprint 4 deadline)
- [ ] Repo follows the required structure; `.env` is **not** in Git (`git ls-files | grep "^.env$"` prints nothing)
- [ ] `.env.example`, `.gitignore`, `database_seed.sql`, `README.md` exist
- [ ] 3NF schema with explicit PK/FK/indexes (ERD in `docs/`)
- [ ] No raw SQL; ORM only
- [ ] Custom RBAC middleware: redirect for anonymous, **403** for wrong role
- [ ] CSRF on every POST/DELETE incl. `fetch()`; output escaped; passwords hashed
- [ ] Responsive at 1200 / 768 / 375 px, no horizontal scroll
- [ ] ≥ 3 async features; ≥ 1 Chart.js chart from a JSON endpoint
- [ ] Secure upload (MIME + size) and automatic hour aggregation in ORM
- [ ] README: setup steps, demo credentials, API docs link
- [ ] Both partners have meaningful commits (`git shortlog -sn`)
- [ ] Extra credit (optional, max +10): CSV export ✔, rate limit + audit log ✔
- [ ] Repo link submitted before the Sprint 4 deadline

## Tips so your commit history looks professional
* One feature = one branch = one Pull Request = a few small commits.
* Message format: `feat: …`, `fix: …`, `docs: …`, `test: …`, `refactor: …`.
* Do not commit `db.sqlite3`, `venv/`, `__pycache__/`, uploaded files or `.env` (all ignored already).
