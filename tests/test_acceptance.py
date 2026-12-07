"""PRD 8장 인수 시나리오 자동 테스트.  실행: .venv\\Scripts\\python.exe -m unittest discover tests -v"""
import os
import re
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = "sqlite:///" + _tmp.name.replace("\\", "/")
os.environ["APP_PASSWORD"] = "1234"

from app import create_app  # noqa: E402
from models import Employee, OnboardingTask, db  # noqa: E402
import seed as seed_module  # noqa: E402


class AcceptanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed_module.seed(force=True)
        cls.app = create_app()
        cls.app.config["TESTING"] = True

    def setUp(self):
        self.c = self.app.test_client()

    # ----- 도우미 -----
    def token(self, path="/login"):
        html = self.c.get(path).get_data(as_text=True)
        m = re.search(r'name="csrf_token" value="([^"]+)"', html) or re.search(r'name="csrf-token" content="([^"]+)"', html)
        return m.group(1)

    def login(self):
        r = self.c.post("/login", data={"password": "1234", "csrf_token": self.token()})
        self.assertEqual(r.status_code, 302)
        return self.token("/")

    def add_employee(self, tok, emp_no, hire, template=""):
        return self.c.post("/employees/new", data={
            "csrf_token": tok, "emp_no": emp_no, "name": "테스트" + emp_no, "department_id": "1",
            "hire_date": hire.isoformat(), "hire_type": "신입", "template_id": template,
        })

    def emp(self, emp_no):
        with self.app.app_context():
            e = Employee.query.filter_by(emp_no=emp_no).one()
            return e.days_since_hire, e.onboarding_status, e.days_remaining, len(e.tasks), e.id

    # ----- 시나리오 -----
    def test_01_login_ok(self):
        r = self.c.post("/login", data={"password": "1234", "csrf_token": self.token()})
        self.assertEqual(r.headers["Location"], "/")

    def test_02_login_wrong(self):
        r = self.c.post("/login", data={"password": "0000", "csrf_token": self.token()})
        self.assertEqual(r.status_code, 200)
        self.assertIn("비밀번호가 올바르지 않습니다", r.get_data(as_text=True))

    def test_03_requires_login(self):
        r = self.c.get("/employees")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])
        self.assertEqual(self.c.get("/api/gantt/all").status_code, 401)

    def test_04_to_07_status_boundaries(self):
        tok = self.login()
        t = date.today()
        cases = [("T04", t, 1, "90일 이내", 89), ("T05", t - timedelta(days=89), 90, "90일 이내", 0),
                 ("T06", t - timedelta(days=90), 91, "90일 이후", None),
                 ("T07", t + timedelta(days=1), 0, "입사 예정", None)]
        for emp_no, hire, day, status, remain in cases:
            self.assertEqual(self.add_employee(tok, emp_no, hire).status_code, 302)
            d, s, r, _n, _id = self.emp(emp_no)
            self.assertEqual((d, s, r), (day, status, remain), emp_no)

    def test_08_template_applied(self):
        tok = self.login()
        hire = date.today()
        self.add_employee(tok, "T08", hire, template="1")
        _d, _s, _r, n, emp_id = self.emp("T08")
        self.assertEqual(n, 18)
        with self.app.app_context():
            first = OnboardingTask.query.filter_by(employee_id=emp_id).order_by(OnboardingTask.start_date).first()
            self.assertEqual(first.start_date, hire - timedelta(days=7))

    def test_09_tabs(self):
        self.login()
        html = self.c.get("/employees?status=within90").get_data(as_text=True)
        self.assertIn("박민준", html)
        self.assertNotIn("김지현</a>", html)  # 90일 이후 직원은 제외
        html = self.c.get("/employees?status=after90").get_data(as_text=True)
        self.assertIn("김지현", html)

    def test_10_gantt_api(self):
        self.login()
        _d, _s, _r, _n, emp_id = self.emp("E2026006")
        self.assertEqual(self.c.get(f"/gantt/employee/{emp_id}").status_code, 200)
        j = self.c.get(f"/api/gantt/employee/{emp_id}").get_json()
        self.assertEqual(set(j["milestones"]), {"d30", "d60", "d90"})
        self.assertTrue(j["tasks"])
        allj = self.c.get("/api/gantt/all").get_json()
        names = {e["name"] for e in allj["employees"]}
        self.assertTrue({"박민준", "윤서아", "강태오", "조은비", "임시우"} <= names)
        self.assertNotIn("김지현", names)  # 90일 이후
        self.assertNotIn("송다인", names)  # 입사 예정

    def test_11_patch_task_dates(self):
        tok = self.login()
        _d, _s, _r, _n, emp_id = self.emp("E2026007")
        task = self.c.get(f"/api/gantt/employee/{emp_id}").get_json()["tasks"][-1]
        new_start = (date.fromisoformat(task["start"]) + timedelta(days=2)).isoformat()
        new_end = (date.fromisoformat(task["end"]) + timedelta(days=2)).isoformat()
        r = self.c.patch(f"/api/tasks/{task['id']}", json={"start": new_start, "end": new_end},
                         headers={"X-CSRFToken": tok})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        with self.app.app_context():
            saved = db.session.get(OnboardingTask, task["id"])
            self.assertEqual(saved.start_date.isoformat(), new_start)
        bad = self.c.patch(f"/api/tasks/{task['id']}", json={"start": new_end, "end": new_start},
                           headers={"X-CSRFToken": tok})
        self.assertEqual(bad.status_code, 400)
        no_token = self.c.patch(f"/api/tasks/{task['id']}", json={"start": new_start})
        self.assertEqual(no_token.status_code, 400)

    def test_12_delayed(self):
        self.login()
        with self.app.app_context():
            late = [t for t in OnboardingTask.query.all() if t.is_delayed]
        self.assertTrue(late)
        self.assertIn("지연 업무", self.c.get("/").get_data(as_text=True))

    def test_13_delete_cascade(self):
        tok = self.login()
        self.add_employee(tok, "T13", date.today(), template="1")
        _d, _s, _r, n, emp_id = self.emp("T13")
        self.assertEqual(n, 18)
        self.c.post(f"/employees/{emp_id}/delete", data={"csrf_token": tok})
        with self.app.app_context():
            self.assertIsNone(db.session.get(Employee, emp_id))
            self.assertEqual(OnboardingTask.query.filter_by(employee_id=emp_id).count(), 0)

    def test_14_duplicate_emp_no(self):
        tok = self.login()
        r = self.add_employee(tok, "E2026006", date.today())
        self.assertEqual(r.status_code, 200)
        self.assertIn("이미 존재하는 사번입니다", r.get_data(as_text=True))

    def test_15_csv(self):
        self.login()
        r = self.c.get("/employees/export.csv")
        body = r.get_data()
        self.assertTrue(body.startswith(b"\xef\xbb\xbf"))
        self.assertIn("박민준", body.decode("utf-8-sig"))

    def test_16_all_pages_render(self):
        self.login()
        for path in ["/", "/employees", "/employees/new", "/employees/1", "/employees/1/edit",
                     "/employees/1/tasks/new", "/tasks/1/edit", "/gantt", "/templates",
                     "/templates/new", "/templates/1/edit", "/departments"]:
            self.assertEqual(self.c.get(path).status_code, 200, path)


if __name__ == "__main__":
    unittest.main()
