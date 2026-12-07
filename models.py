"""SQLAlchemy 모델과 온보딩 계산 규칙."""
import sqlite3
from datetime import date, datetime, timedelta

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, event
from sqlalchemy.engine import Engine

db = SQLAlchemy()

ONBOARDING_DAYS = 90
ATTENTION_GAP = 20  # 진행률이 경과 비율보다 20%p 이상 낮으면 '관심 필요'

# (구간명, CSS 클래스, 시작 일차, 끝 일차)
PHASES = [
    ("프리보딩", "preboarding", None, 0),
    ("첫 주", "week1", 1, 7),
    ("첫 달", "month1", 8, 30),
    ("정착기", "settle", 31, 60),
    ("수습 마무리", "wrapup", 61, 90),
]
PHASE_NAMES = [p[0] for p in PHASES]
PHASE_CLASS = {p[0]: p[1] for p in PHASES}
OWNER_ROLES = ["입사자", "팀장", "버디", "인사팀"]
HIRE_TYPES = ["신입", "경력", "인턴"]
TEMPLATE_TARGETS = ["신입", "경력", "인턴", "공통"]
TASK_STATUSES = ["대기", "진행중", "완료"]

STATUS_UPCOMING = "upcoming"
STATUS_WITHIN = "within90"
STATUS_AFTER = "after90"
STATUS_LABELS = {
    STATUS_UPCOMING: "입사 예정",
    STATUS_WITHIN: "90일 이내",
    STATUS_AFTER: "90일 이후",
}


@event.listens_for(Engine, "connect")
def _enable_sqlite_fk(dbapi_conn, _record):
    # SQLite 전용 설정 (Postgres 는 외래키가 항상 켜져 있음)
    if not isinstance(dbapi_conn, sqlite3.Connection):
        return
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


def today() -> date:
    return date.today()


def phase_for_day(day: int) -> str:
    """입사 일차(1일차=입사일)로 온보딩 구간을 구한다."""
    if day < 1:
        return "프리보딩"
    for name, _cls, start, end in PHASES[1:]:
        if start <= day <= end:
            return name
    return "온보딩 완료"


def offset_to_date(hire_date: date, offset: int) -> date:
    """템플릿 오프셋을 날짜로 바꾼다. 1 = 입사일, -1 = 입사 하루 전."""
    if offset >= 1:
        return hire_date + timedelta(days=offset - 1)
    return hire_date + timedelta(days=offset)


class Department(db.Model):
    __tablename__ = "department"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.Text, nullable=False, unique=True)

    employees = db.relationship("Employee", back_populates="department")


class Employee(db.Model):
    __tablename__ = "employee"
    __table_args__ = (
        CheckConstraint("hire_type IN ('신입','경력','인턴')", name="ck_employee_hire_type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    emp_no = db.Column(db.Text, nullable=False, unique=True)
    name = db.Column(db.Text, nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey("department.id", ondelete="SET NULL"))
    position = db.Column(db.Text)
    job_title = db.Column(db.Text)
    hire_type = db.Column(db.Text, nullable=False, default="신입")
    hire_date = db.Column(db.Date, nullable=False, index=True)
    email = db.Column(db.Text)
    phone = db.Column(db.Text)
    manager_id = db.Column(db.Integer, db.ForeignKey("employee.id", ondelete="SET NULL"))
    buddy_id = db.Column(db.Integer, db.ForeignKey("employee.id", ondelete="SET NULL"))
    memo = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    department = db.relationship("Department", back_populates="employees")
    manager = db.relationship("Employee", remote_side="Employee.id", foreign_keys=[manager_id])
    buddy = db.relationship("Employee", remote_side="Employee.id", foreign_keys=[buddy_id])
    tasks = db.relationship(
        "OnboardingTask",
        back_populates="employee",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="[OnboardingTask.start_date, OnboardingTask.sort_order, OnboardingTask.id]",
    )

    # ----- 계산 속성 (DB에 저장하지 않음) -----
    @property
    def days_since_hire(self) -> int:
        """입사 당일 = 1일차. 입사 전이면 0 이하."""
        return (today() - self.hire_date).days + 1

    @property
    def status_key(self) -> str:
        d = self.days_since_hire
        if d < 1:
            return STATUS_UPCOMING
        if d <= ONBOARDING_DAYS:
            return STATUS_WITHIN
        return STATUS_AFTER

    @property
    def onboarding_status(self) -> str:
        return STATUS_LABELS[self.status_key]

    @property
    def day_label(self) -> str:
        d = self.days_since_hire
        if d < 1:
            return f"D-{1 - d}"
        return f"D+{d}"

    @property
    def days_remaining(self):
        if self.status_key != STATUS_WITHIN:
            return None
        return ONBOARDING_DAYS - self.days_since_hire

    @property
    def current_phase(self) -> str:
        return phase_for_day(self.days_since_hire)

    @property
    def d90_date(self) -> date:
        return self.hire_date + timedelta(days=ONBOARDING_DAYS - 1)

    def milestone(self, day: int) -> date:
        return self.hire_date + timedelta(days=day - 1)

    @property
    def progress(self) -> int:
        if not self.tasks:
            return 0
        return round(sum(t.progress or 0 for t in self.tasks) / len(self.tasks))

    @property
    def expected_progress(self) -> int:
        d = self.days_since_hire
        if d < 1:
            return 0
        return min(100, round(d / ONBOARDING_DAYS * 100))

    @property
    def needs_attention(self) -> bool:
        return (
            self.status_key == STATUS_WITHIN
            and self.progress <= self.expected_progress - ATTENTION_GAP
        )

    @property
    def delayed_task_count(self) -> int:
        return sum(1 for t in self.tasks if t.is_delayed)


class OnboardingTask(db.Model):
    __tablename__ = "onboarding_task"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_task_dates"),
        CheckConstraint("progress BETWEEN 0 AND 100", name="ck_task_progress"),
        CheckConstraint("status IN ('대기','진행중','완료')", name="ck_task_status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(
        db.Integer, db.ForeignKey("employee.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.Text, nullable=False)
    description = db.Column(db.Text)
    phase = db.Column(db.Text, nullable=False, default="첫 주")
    owner_role = db.Column(db.Text, nullable=False, default="입사자")
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    progress = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.Text, nullable=False, default="대기")
    depends_on_id = db.Column(db.Integer, db.ForeignKey("onboarding_task.id", ondelete="SET NULL"))
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    employee = db.relationship("Employee", back_populates="tasks")
    depends_on = db.relationship("OnboardingTask", remote_side="OnboardingTask.id")

    @property
    def is_delayed(self) -> bool:
        return self.status != "완료" and self.end_date < today()

    @property
    def display_status(self) -> str:
        return "지연" if self.is_delayed else self.status

    @property
    def phase_class(self) -> str:
        return PHASE_CLASS.get(self.phase, "week1")

    def sync_status_progress(self):
        """상태와 진행률을 서로 맞춘다."""
        if self.status == "완료":
            self.progress = 100
        elif self.progress >= 100:
            self.status = "완료"
            self.progress = 100
        elif self.progress > 0 and self.status == "대기":
            self.status = "진행중"


class OnboardingTemplate(db.Model):
    __tablename__ = "onboarding_template"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.Text, nullable=False)
    target_type = db.Column(db.Text, nullable=False, default="공통")

    items = db.relationship(
        "TemplateItem",
        back_populates="template",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="[TemplateItem.sort_order, TemplateItem.id]",
    )


class TemplateItem(db.Model):
    __tablename__ = "template_item"
    __table_args__ = (
        CheckConstraint("duration_days >= 1", name="ck_item_duration"),
        CheckConstraint("start_offset <> 0", name="ck_item_offset"),
    )

    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(
        db.Integer, db.ForeignKey("onboarding_template.id", ondelete="CASCADE"), nullable=False
    )
    title = db.Column(db.Text, nullable=False)
    description = db.Column(db.Text)
    phase = db.Column(db.Text, nullable=False)
    owner_role = db.Column(db.Text, nullable=False)
    start_offset = db.Column(db.Integer, nullable=False)
    duration_days = db.Column(db.Integer, nullable=False, default=1)
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    template = db.relationship("OnboardingTemplate", back_populates="items")


# ----- 조회 도우미 -----
def status_filter(query, status_key: str):
    """온보딩 상태별 SQL 필터 (입사일 범위로 계산)."""
    t = today()
    within_from = t - timedelta(days=ONBOARDING_DAYS - 1)
    if status_key == STATUS_UPCOMING:
        return query.filter(Employee.hire_date > t)
    if status_key == STATUS_WITHIN:
        return query.filter(Employee.hire_date <= t, Employee.hire_date >= within_from)
    if status_key == STATUS_AFTER:
        return query.filter(Employee.hire_date < within_from)
    return query


def apply_template(employee: Employee, template: OnboardingTemplate, replace: bool = False) -> int:
    """템플릿 업무를 입사일 기준 날짜로 만들어 직원에게 추가한다. 생성 건수를 돌려준다."""
    if replace:
        employee.tasks.clear()  # delete-orphan 으로 기존 업무 삭제
        db.session.flush()
    base_order = len(employee.tasks)
    count = 0
    for i, item in enumerate(template.items):
        start = offset_to_date(employee.hire_date, item.start_offset)
        task = OnboardingTask(
            employee=employee,
            title=item.title,
            description=item.description,
            phase=item.phase,
            owner_role=item.owner_role,
            start_date=start,
            end_date=start + timedelta(days=item.duration_days - 1),
            progress=0,
            status="대기",
            sort_order=base_order + i,
        )
        db.session.add(task)
        count += 1
    return count
