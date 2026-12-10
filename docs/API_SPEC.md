# REST / JSON API Spec

All endpoints require a logged-in session. Unsafe methods (POST/DELETE) must send the header `X-CSRFToken`.
Every response is JSON: `{"ok": true, ...}` or `{"ok": false, "error": "message", "field": "optional"}`.
Status codes: `401` not logged in · `403` wrong role · `404` not yours/not found · `409` conflict · `429` rate-limited.

## Student (role = student)
| Method | URL | Body | Purpose |
|---|---|---|---|
| POST | `/api/student/clock-in/` | – | Start a session (409 if one is already open) |
| POST | `/api/student/clock-out/` | `{"tasks": "text (5-2000 chars)"}` | End the session and submit it for review |
| GET | `/api/student/summary/` | – | Approved/pending hours, %, risk, open session, weekly chart data |
| GET | `/api/student/logs/?q=&status=` | – | Search/filter own logs |
| DELETE | `/api/student/logs/<id>/` | – | Delete own **pending** log |
| GET | `/api/student/reports/` | – | List own weekly reports |
| POST | `/api/student/reports/` | multipart: `week_number` (1-52), `file` (PDF ≤ 5 MB) | Upload weekly report (extension + MIME + `%PDF-` signature + size checks) |

## Advisor (role = advisor)
| Method | URL | Body | Purpose |
|---|---|---|---|
| GET | `/api/advisor/students/?q=&risk=` | – | Advisees with progress; `risk` = on_track / at_risk / completed |
| GET | `/api/advisor/chart/` | – | Chart.js data: % per student + risk counts |
| GET | `/api/advisor/logs/?status=pending` | – | Logs of own advisees |
| POST | `/api/advisor/logs/<id>/review/` | `{"action": "approve"\|"reject", "remarks": "..."}` | Approve/reject (reason required for reject) |
| GET | `/api/advisor/reports/` | – | Reports of own advisees |
| POST | `/api/advisor/reports/<id>/grade/` | `{"grade": 0-100, "feedback": "..."}` | Grade a report |

## Pages & downloads
`/login/` `/register/` `/logout/` (POST) · `/student/` · `/advisor/` · `/advisor/export/logs.csv` (CSV export) · `/reports/<id>/download/` (owner or assigned advisor only)
