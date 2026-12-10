# Software Requirements Specification — OJT Tracker (Option C)

## 1. Purpose
A web portal that tracks student OJT hours, daily logs and weekly PDF reports, and lets faculty advisors / industry mentors verify hours and grade submissions.

## 2. Users
| Role | Capabilities |
|---|---|
| Student Trainee | Register, clock in/out, submit task logs, upload weekly PDF reports, view live completion % |
| Faculty Advisor / Industry Mentor | Review logs (approve/reject), grade reports, filter students by risk, export CSV, view charts |

## 3. Functional requirements
| ID | Requirement |
|---|---|
| FR-1 | Users authenticate with username/password; passwords stored as PBKDF2-SHA256 hashes. |
| FR-2 | Unauthenticated users are redirected to login; wrong-role access returns HTTP 403. |
| FR-3 | A student can have only one open clock-in session. |
| FR-4 | Hours are computed from timestamps by ORM aggregation; only approved hours count toward completion. |
| FR-5 | Students upload weekly PDF reports (PDF only, ≤ 5 MB, validated server-side). |
| FR-6 | Advisors approve/reject logs and grade reports; they can only act on their own advisees. |
| FR-7 | Advisor dashboard filters students by risk status without page reload. |
| FR-8 | Dashboards show Chart.js charts fed by JSON endpoints. |
| FR-9 (extra) | CSV export of logs; audit log of sensitive actions; per-IP rate limiting. |

## 4. Non-functional requirements
Responsive at 1200 / 768 / 375 px · CSRF on all unsafe requests · output escaping (XSS) · ORM only (no raw SQL) · secrets in `.env` · 3NF schema.

## 5. Risk-status rule
`completed` if approved hours ≥ required; `at_risk` if completion is more than 20 points behind the expected pace for the elapsed placement time, or no log in 7+ days; otherwise `on_track`.
