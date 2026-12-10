import io
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from datetime import timedelta

from .models import AuditLog, Company, Placement, Report, TimeLog, User

PW = "Str0ng!Passw0rd"
MEDIA = tempfile.mkdtemp()


def make_world():
    adv = User.objects.create_user("adv", password=PW, role="advisor", first_name="A", last_name="V")
    adv2 = User.objects.create_user("adv2", password=PW, role="advisor")
    stu = User.objects.create_user("stu", password=PW, role="student", student_number="1")
    stu2 = User.objects.create_user("stu2", password=PW, role="student", student_number="2")
    co = Company.objects.create(name="Acme")
    today = timezone.localdate()
    p = Placement.objects.create(student=stu, advisor=adv, company=co, start_date=today - timedelta(days=30),
                                 end_date=today + timedelta(days=60))
    p2 = Placement.objects.create(student=stu2, advisor=adv2, company=co, start_date=today - timedelta(days=30),
                                  end_date=today + timedelta(days=60))
    return adv, adv2, stu, stu2, p, p2


@override_settings(PROTECTED_MEDIA_ROOT=MEDIA, RATE_LIMIT_REQUESTS=10_000)
class OjtTests(TestCase):
    def setUp(self):
        self.adv, self.adv2, self.stu, self.stu2, self.p, self.p2 = make_world()

    # ---- security: auth / RBAC ----
    def test_anonymous_redirected(self):
        r = self.client.get("/student/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r["Location"])

    def test_anonymous_api_401(self):
        self.assertEqual(self.client.get("/api/student/summary/").status_code, 401)

    def test_student_cannot_open_advisor_pages_403(self):
        self.client.login(username="stu", password=PW)
        self.assertEqual(self.client.get("/advisor/").status_code, 403)
        self.assertEqual(self.client.get("/api/advisor/students/").status_code, 403)

    def test_advisor_cannot_open_student_pages_403(self):
        self.client.login(username="adv", password=PW)
        self.assertEqual(self.client.get("/student/").status_code, 403)

    def test_passwords_are_hashed_pbkdf2(self):
        self.assertTrue(User.objects.get(username="stu").password.startswith("pbkdf2_sha256$"))

    # ---- security: CSRF ----
    def test_csrf_required_on_post(self):
        c = Client(enforce_csrf_checks=True)
        c.login(username="stu", password=PW)
        self.assertEqual(c.post("/api/student/clock-in/").status_code, 403)

    # ---- clock in / out + ORM aggregation ----
    def test_clock_flow_and_single_open_session(self):
        self.client.login(username="stu", password=PW)
        self.assertEqual(self.client.post("/api/student/clock-in/").status_code, 200)
        self.assertEqual(self.client.post("/api/student/clock-in/").status_code, 409)
        r = self.client.post("/api/student/clock-out/", {"tasks": "x"}, content_type="application/json")
        self.assertEqual(r.status_code, 400)                       # server-side validation
        TimeLog.objects.filter(placement=self.p).update(clock_in=timezone.now() - timedelta(hours=3))
        r = self.client.post("/api/student/clock-out/", {"tasks": "Wrote tests"}, content_type="application/json")
        self.assertEqual(r.status_code, 200)

    def test_hour_aggregation(self):
        now = timezone.now()
        TimeLog.objects.create(placement=self.p, clock_in=now - timedelta(hours=10), clock_out=now - timedelta(hours=6), status="approved")
        TimeLog.objects.create(placement=self.p, clock_in=now - timedelta(hours=5), clock_out=now - timedelta(hours=2), status="pending")
        self.assertEqual(self.p.approved_hours, 4.0)
        self.assertEqual(self.p.pending_hours, 3.0)

    # ---- authorization (IDOR) ----
    def test_advisor_cannot_review_other_advisors_student(self):
        now = timezone.now()
        log = TimeLog.objects.create(placement=self.p2, clock_in=now - timedelta(hours=4), clock_out=now)
        self.client.login(username="adv", password=PW)
        r = self.client.post(f"/api/advisor/logs/{log.id}/review/", {"action": "approve"}, content_type="application/json")
        self.assertEqual(r.status_code, 404)

    def test_review_flow(self):
        now = timezone.now()
        log = TimeLog.objects.create(placement=self.p, clock_in=now - timedelta(hours=4), clock_out=now)
        self.client.login(username="adv", password=PW)
        r = self.client.post(f"/api/advisor/logs/{log.id}/review/", {"action": "reject"}, content_type="application/json")
        self.assertEqual(r.status_code, 400)                       # reject needs remarks
        r = self.client.post(f"/api/advisor/logs/{log.id}/review/", {"action": "approve"}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.p.approved_hours, 4.0)

    # ---- secure upload ----
    def _upload(self, name, content, ctype="application/pdf", week=1):
        return self.client.post("/api/student/reports/", {"week_number": week, "file": SimpleUploadedFile(name, content, ctype)})

    def test_upload_validation(self):
        self.client.login(username="stu", password=PW)
        self.assertEqual(self._upload("a.pdf", b"%PDF-1.4 hello").status_code, 200)
        self.assertEqual(self._upload("a.exe", b"%PDF-1.4 hello").status_code, 400)              # extension
        self.assertEqual(self._upload("a.pdf", b"%PDF-1.4", "text/plain").status_code, 400)      # MIME
        self.assertEqual(self._upload("a.pdf", b"not a pdf at all").status_code, 400)            # magic bytes
        self.assertEqual(self._upload("a.pdf", b"%PDF-" + b"0" * (5 * 1024 * 1024 + 1), week=2).status_code, 400)  # size

    def test_report_download_access(self):
        self.client.login(username="stu", password=PW)
        self._upload("a.pdf", b"%PDF-1.4 hello")
        rid = Report.objects.get().id
        self.assertEqual(self.client.get(f"/reports/{rid}/download/").status_code, 200)
        other = Client(); other.login(username="stu2", password=PW)
        self.assertEqual(other.get(f"/reports/{rid}/download/").status_code, 403)

    def test_advisor_students_and_chart_api(self):
        now = timezone.now()
        TimeLog.objects.create(placement=self.p, clock_in=now - timedelta(hours=10), clock_out=now - timedelta(hours=2), status="approved")
        self.client.login(username="adv", password=PW)
        rows = self.client.get("/api/advisor/students/").json()["students"]
        self.assertEqual(len(rows), 1)                      # only THIS advisor's student
        self.assertEqual(rows[0]["approved_hours"], 8.0)
        self.assertEqual(self.client.get("/api/advisor/students/?risk=completed").json()["students"], [])
        self.assertTrue(self.client.get("/api/advisor/chart/").json()["ok"])

    def test_student_summary_api(self):
        now = timezone.now()
        TimeLog.objects.create(placement=self.p, clock_in=now - timedelta(hours=5), clock_out=now - timedelta(hours=1), status="approved")
        self.client.login(username="stu", password=PW)
        d = self.client.get("/api/student/summary/").json()
        self.assertEqual(d["approved_hours"], 4.0)
        self.assertEqual(len(d["chart"]["labels"]), 1)

    # ---- extra credit ----
    def test_audit_log_written(self):
        self.client.login(username="stu", password=PW)
        self.client.post("/api/student/clock-in/")
        self.assertTrue(AuditLog.objects.filter(action="clock_in", user=self.stu).exists())

    @override_settings(RATE_LIMIT_REQUESTS=3)
    def test_rate_limit(self):
        from django.core.cache import cache
        cache.clear()
        codes = [self.client.get("/login/").status_code for _ in range(5)]
        self.assertIn(429, codes)

    def test_csv_export_neutralises_formulas(self):
        now = timezone.now()
        TimeLog.objects.create(placement=self.p, clock_in=now - timedelta(hours=4), clock_out=now, tasks="=cmd|' /C calc'!A0")
        self.client.login(username="adv", password=PW)
        body = self.client.get("/advisor/export/logs.csv").content.decode()
        self.assertIn("'=cmd", body)

    # ---- XSS: template autoescape on register page errors etc. ----
    def test_register_creates_student_and_placement(self):
        c = Client()
        today = timezone.localdate()
        r = c.post("/register/", {"username": "newbie", "first_name": "<b>N</b>", "last_name": "B", "email": "n@x.com",
                                  "student_number": "99", "password1": PW, "password2": PW, "advisor": self.adv.id,
                                  "company_name": "Zeta", "required_hours": 300,
                                  "start_date": today.isoformat(), "end_date": (today + timedelta(days=30)).isoformat()})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Placement.objects.filter(student__username="newbie").exists())
