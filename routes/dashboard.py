"""대시보드."""
from datetime import timedelta

from flask import Blueprint, render_template
from sqlalchemy.orm import joinedload, selectinload

from models import (
    PHASE_NAMES,
    STATUS_AFTER,
    STATUS_UPCOMING,
    STATUS_WITHIN,
    Employee,
    OnboardingTask,
    status_filter,
    today,
)

bp = Blueprint("dashboard", __name__)


@bp.route("/")
def index():
    t = today()
    base = Employee.query.options(selectinload(Employee.tasks), joinedload(Employee.department))
    counts = {
        "all": Employee.query.count(),
        STATUS_UPCOMING: status_filter(Employee.query, STATUS_UPCOMING).count(),
        STATUS_WITHIN: status_filter(Employee.query, STATUS_WITHIN).count(),
        STATUS_AFTER: status_filter(Employee.query, STATUS_AFTER).count(),
    }
    within = status_filter(base, STATUS_WITHIN).order_by(Employee.hire_date).all()
    attention = [e for e in within if e.needs_attention]
    counts["attention"] = len(attention)

    task_q = OnboardingTask.query.options(
        joinedload(OnboardingTask.employee).joinedload(Employee.department)
    ).filter(OnboardingTask.status != "완료")
    due_this_week = (
        task_q.filter(OnboardingTask.end_date >= t, OnboardingTask.end_date <= t + timedelta(days=6))
        .order_by(OnboardingTask.end_date)
        .all()
    )
    overdue = task_q.filter(OnboardingTask.end_date < t).order_by(OnboardingTask.end_date).all()
    near_90 = [e for e in within if e.days_since_hire >= 80]

    phase_dist = {name: 0 for name in PHASE_NAMES[1:]}
    for e in within:
        phase_dist[e.current_phase] = phase_dist.get(e.current_phase, 0) + 1
    max_phase = max(phase_dist.values()) if phase_dist else 0

    return render_template(
        "dashboard.html",
        counts=counts,
        attention=attention,
        due_this_week=due_this_week,
        overdue=overdue,
        near_90=near_90,
        phase_dist=phase_dist,
        max_phase=max_phase,
    )
