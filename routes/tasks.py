"""온보딩 업무 관리."""
from datetime import timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from models import (
    OWNER_ROLES,
    PHASE_NAMES,
    TASK_STATUSES,
    Employee,
    OnboardingTask,
    db,
    phase_for_day,
    today,
)
from utils import parse_date, parse_int, safe_next

bp = Blueprint("tasks", __name__)


def _creates_cycle(task: OnboardingTask, dep: OnboardingTask | None) -> bool:
    seen = set()
    while dep is not None:
        if dep.id == task.id or dep.id in seen:
            return True
        seen.add(dep.id)
        dep = dep.depends_on
    return False


def _fill_task(task: OnboardingTask, form) -> list[str]:
    errors = []
    task.title = (form.get("title") or "").strip()
    task.description = (form.get("description") or "").strip() or None
    task.phase = form.get("phase") if form.get("phase") in PHASE_NAMES else "첫 주"
    task.owner_role = form.get("owner_role") if form.get("owner_role") in OWNER_ROLES else "입사자"
    start, end = parse_date(form.get("start_date")), parse_date(form.get("end_date"))
    progress = parse_int(form.get("progress"), 0)
    task.status = form.get("status") if form.get("status") in TASK_STATUSES else "대기"
    task.sort_order = parse_int(form.get("sort_order"), 0)

    if not task.title:
        errors.append("업무명을 입력하세요.")
    if not start or not end:
        errors.append("시작일과 종료일을 YYYY-MM-DD 형식으로 입력하세요.")
    elif end < start:
        errors.append("종료일은 시작일보다 빠를 수 없습니다.")
    else:
        task.start_date, task.end_date = start, end
    if not 0 <= progress <= 100:
        errors.append("진행률은 0~100 사이로 입력하세요.")
    else:
        task.progress = progress

    dep_id = parse_int(form.get("depends_on_id"))
    if dep_id:
        dep = db.session.get(OnboardingTask, dep_id)
        if not dep or dep.employee_id != task.employee_id:
            errors.append("선행 업무는 같은 직원의 업무여야 합니다.")
        elif task.id and _creates_cycle(task, dep):
            errors.append("선행 업무가 서로 순환하도록 지정할 수 없습니다.")
        else:
            task.depends_on_id = dep_id
    else:
        task.depends_on_id = None
    task.sync_status_progress()
    return errors


def _render_form(task, emp, form):
    siblings = [t for t in emp.tasks if t.id != task.id]
    return render_template("tasks/form.html", task=task, emp=emp, form=form, siblings=siblings,
                           statuses=TASK_STATUSES,
                           next_url=request.values.get("next", ""))


@bp.route("/employees/<int:emp_id>/tasks/new", methods=["GET", "POST"])
def new_task(emp_id):
    emp = db.session.get(Employee, emp_id) or abort(404)
    if request.method == "POST":
        task = OnboardingTask(employee_id=emp.id)
        with db.session.no_autoflush:
            errors = _fill_task(task, request.form)
        if errors:
            for msg in errors:
                flash(msg, "danger")
            return _render_form(task, emp, request.form)
        db.session.add(task)
        db.session.commit()
        flash("업무를 등록했습니다.", "success")
        return redirect(safe_next(request.form.get("next"), url_for("employees.detail", emp_id=emp.id)))
    # 기본값: 오늘(입사 전이면 입사일)부터 1일, 현재 구간
    start = max(today(), emp.hire_date)
    day = (start - emp.hire_date).days + 1
    phase = phase_for_day(day)
    task = OnboardingTask(employee_id=emp.id, start_date=start, end_date=start + timedelta(days=0),
                          progress=0, status="대기", owner_role="입사자",
                          phase=phase if phase in PHASE_NAMES else "수습 마무리", sort_order=0)
    return _render_form(task, emp, {})


@bp.route("/tasks/<int:task_id>/edit", methods=["GET", "POST"])
def edit_task(task_id):
    task = db.session.get(OnboardingTask, task_id) or abort(404)
    emp = task.employee
    if request.method == "POST":
        with db.session.no_autoflush:
            errors = _fill_task(task, request.form)
        if errors:
            db.session.rollback()
            task = db.session.get(OnboardingTask, task_id)
            for msg in errors:
                flash(msg, "danger")
            return _render_form(task, task.employee, request.form)
        db.session.commit()
        flash("업무를 수정했습니다.", "success")
        return redirect(safe_next(request.form.get("next"), url_for("employees.detail", emp_id=emp.id)))
    return _render_form(task, emp, {})


@bp.route("/tasks/<int:task_id>/delete", methods=["POST"])
def delete_task(task_id):
    task = db.session.get(OnboardingTask, task_id) or abort(404)
    emp_id = task.employee_id
    db.session.delete(task)
    db.session.commit()
    flash("업무를 삭제했습니다.", "success")
    return redirect(safe_next(request.form.get("next"), url_for("employees.detail", emp_id=emp_id)))


@bp.route("/tasks/<int:task_id>/toggle", methods=["POST"])
def toggle_task(task_id):
    task = db.session.get(OnboardingTask, task_id) or abort(404)
    if task.status == "완료":
        task.status, task.progress = "진행중", 50
    else:
        task.status, task.progress = "완료", 100
    db.session.commit()
    return redirect(safe_next(request.form.get("next"),
                              url_for("employees.detail", emp_id=task.employee_id)))
