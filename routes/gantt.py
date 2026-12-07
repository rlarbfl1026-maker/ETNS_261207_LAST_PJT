"""간트차트 화면과 JSON API."""
from flask import Blueprint, abort, jsonify, render_template, request, url_for
from sqlalchemy.orm import joinedload, selectinload

from models import (
    STATUS_WITHIN,
    Department,
    Employee,
    OnboardingTask,
    db,
    status_filter,
    today,
)
from utils import parse_date, parse_int

bp = Blueprint("gantt", __name__)


def task_json(t: OnboardingTask) -> dict:
    return {
        "id": t.id,
        "name": t.title,
        "start": t.start_date.isoformat(),
        "end": t.end_date.isoformat(),
        "progress": t.progress,
        "phase": t.phase,
        "phase_class": t.phase_class,
        "owner": t.owner_role,
        "status": t.display_status,
        "delayed": t.is_delayed,
        "dependencies": [t.depends_on_id] if t.depends_on_id else [],
        "edit_url": url_for("tasks.edit_task", task_id=t.id),
    }


def employee_json(e: Employee, with_tasks: bool = True) -> dict:
    data = {
        "id": e.id,
        "name": e.name,
        "emp_no": e.emp_no,
        "dept": e.department.name if e.department else "",
        "position": e.position or "",
        "hire_date": e.hire_date.isoformat(),
        "d90": e.d90_date.isoformat(),
        "day": e.days_since_hire,
        "day_label": e.day_label,
        "status": e.onboarding_status,
        "phase": e.current_phase,
        "progress": e.progress,
        "expected": e.expected_progress,
        "attention": e.needs_attention,
        "detail_url": url_for("employees.detail", emp_id=e.id),
        "gantt_url": url_for("gantt.employee_gantt", emp_id=e.id),
    }
    if with_tasks:
        data["tasks"] = [task_json(t) for t in e.tasks]
    return data


# ----- 화면 -----
@bp.route("/gantt")
def all_gantt():
    return render_template(
        "gantt/index.html",
        mode="all",
        emp=None,
        dept_id=parse_int(request.args.get("dept")),
        departments=Department.query.order_by(Department.name).all(),
    )


@bp.route("/gantt/employee/<int:emp_id>")
def employee_gantt(emp_id):
    emp = db.session.get(Employee, emp_id) or abort(404)
    return render_template("gantt/index.html", mode="employee", emp=emp, dept_id=None, departments=[])


# ----- API -----
@bp.route("/api/gantt/employee/<int:emp_id>")
def api_employee(emp_id):
    emp = db.session.get(Employee, emp_id)
    if not emp:
        return jsonify(error="직원을 찾을 수 없습니다."), 404
    return jsonify(
        today=today().isoformat(),
        employee=employee_json(emp, with_tasks=False),
        milestones={
            "d30": emp.milestone(30).isoformat(),
            "d60": emp.milestone(60).isoformat(),
            "d90": emp.milestone(90).isoformat(),
        },
        tasks=[task_json(t) for t in emp.tasks],
    )


@bp.route("/api/gantt/all")
def api_all():
    query = status_filter(Employee.query, STATUS_WITHIN).options(
        selectinload(Employee.tasks), joinedload(Employee.department)
    )
    dept_id = parse_int(request.args.get("dept"))
    if dept_id:
        query = query.filter(Employee.department_id == dept_id)
    employees = query.order_by(Employee.hire_date, Employee.id).all()
    return jsonify(today=today().isoformat(), employees=[employee_json(e) for e in employees])


@bp.route("/api/tasks/<int:task_id>", methods=["PATCH"])
def api_update_task(task_id):
    task = db.session.get(OnboardingTask, task_id)
    if not task:
        return jsonify(error="업무를 찾을 수 없습니다."), 404
    data = request.get_json(silent=True) or {}
    start = parse_date(data["start"]) if "start" in data else task.start_date
    end = parse_date(data["end"]) if "end" in data else task.end_date
    if start is None or end is None:
        return jsonify(error="날짜는 YYYY-MM-DD 형식이어야 합니다."), 400
    if end < start:
        return jsonify(error="종료일은 시작일보다 빠를 수 없습니다."), 400
    if "progress" in data:
        progress = parse_int(data["progress"])
        if progress is None or not 0 <= progress <= 100:
            return jsonify(error="진행률은 0~100 사이여야 합니다."), 400
        task.progress = progress
        if progress < 100 and task.status == "완료":
            task.status = "진행중"
    task.start_date, task.end_date = start, end
    task.sync_status_progress()
    db.session.commit()
    return jsonify(task=task_json(task), employee_progress=task.employee.progress)
