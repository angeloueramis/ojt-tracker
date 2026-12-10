"""python manage.py seed_demo  -> creates demo advisors, students, companies, logs and reports."""
import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from app.models import Company, Placement, Report, TimeLog, User

DEMO_PASSWORD = "Passw0rd!2026"


class Command(BaseCommand):
    help = "Seed demo data (safe to re-run: skips if demo users exist)."

    @transaction.atomic
    def handle(self, *args, **opts):
        if User.objects.filter(username="advisor1").exists():
            self.stdout.write("Demo data already present.")
            return
        random.seed(7)
        advisors = []
        for u, f, l in [("advisor1", "Maria", "Santos"), ("advisor2", "Jose", "Reyes")]:
            a = User(username=u, first_name=f, last_name=l, email=f"{u}@example.edu", role="advisor")
            a.set_password(DEMO_PASSWORD)
            a.save()
            advisors.append(a)
        admin = User(username="admin", email="admin@example.edu", is_staff=True, is_superuser=True, role="advisor")
        admin.set_password(DEMO_PASSWORD)
        admin.save()

        companies = [Company.objects.create(name=n, address=a) for n, a in [
            ("Davao Digital Solutions", "Davao City"), ("Kabacan Agri-Tech Hub", "Kabacan, Cotabato"),
            ("Mindanao Cloud Works", "Cagayan de Oro"), ("Cotabato Data Labs", "Kidapawan City")]]

        today = timezone.localdate()
        students = [("student1", "Ana", "Dela Cruz", "2022-0001", 0, 0, "good"),
                    ("student2", "Ben", "Garcia", "2022-0002", 0, 1, "late"),
                    ("student3", "Carla", "Mendoza", "2022-0003", 1, 2, "good"),
                    ("student4", "Diego", "Ramos", "2022-0004", 1, 3, "idle")]
        tasks = ["Built REST endpoints for the inventory module", "Fixed responsive layout bugs on the dashboard",
                 "Wrote unit tests for the billing service", "Documented the deployment checklist",
                 "Optimised slow SQL queries with indexes", "Attended sprint planning and code review"]
        for username, f, l, num, adv, comp, mode in students:
            s = User(username=username, first_name=f, last_name=l, email=f"{username}@example.edu",
                     role="student", student_number=num)
            s.set_password(DEMO_PASSWORD)
            s.save()
            p = Placement.objects.create(student=s, advisor=advisors[adv], company=companies[comp],
                                         required_hours=486, start_date=today - timedelta(days=45),
                                         end_date=today + timedelta(days=75))
            days_back = {"good": 28, "late": 30, "idle": 25}[mode]
            for d in range(days_back, 0, -1):
                day = today - timedelta(days=d)
                if day.weekday() >= 5:
                    continue
                if mode == "idle" and d < 14:          # no logs in the last two weeks => at risk
                    continue
                start = timezone.make_aware(timezone.datetime(day.year, day.month, day.day, 8, 0))
                hrs = 8 if mode != "late" else 4
                status = "approved" if d > 5 else ("pending" if d > 2 else "pending")
                if mode == "late" and d == 20:
                    status = "rejected"
                TimeLog.objects.create(placement=p, clock_in=start, clock_out=start + timedelta(hours=hrs),
                                       tasks=random.choice(tasks), status=status,
                                       reviewed_by=advisors[adv] if status != "pending" else None,
                                       reviewed_at=timezone.now() if status != "pending" else None,
                                       remarks="Missing time-out proof." if status == "rejected" else "")
        self.stdout.write(self.style.SUCCESS(
            f"Seeded 2 advisors, 4 students. Demo password for all accounts: {DEMO_PASSWORD}"))
