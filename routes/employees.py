"""조직원 관리 + 부서 관리."""
import csv
import io

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from sqlalchemy import or_
from sqlalchemy.orm import joinedload, selectinload

from models import (
    HIRE_TYPES,
    STATUS_AFTER,
    STATUS_LABELS,
    STATUS_UPCOMING,
    STATUS_WITHIN,
    Department,
    Employee,
    OnboardingTemplate,
    apply_template,
    db,
    status_filter,
)
from utils import parse_date, parse_int

bp = Blueprint("employees", __name__)

STATUS_TABS = [("all", "전체"), (STATUS_UPCOMING, "입사 예정"),
               (STATUS_WITHIN, "90일 이내"), (STATUS_AFTER, "90일 이후")]
SORTS = {
    "hire_desc": ("입사일 최신순", Employee.hire_date.desc()),
    "hire_asc": ("입사일 오래된순", Employee.hire_date.asc()),
    "name": ("이름순", Employee.name.asc()),
}


def filtered_query(status: str, dept_id, q: str):
    query = Employee.query
    if dept_id:
        query = query.filter(Employee.department_id == dept_id)
    if q:
        like = f"%{q}%"
        # ilike: SQLite·Postgres 모두 대소문자 구분 없이 검색
        query = query.filter(or_(Employee.name.ilike(like), Employee.emp_no.ilike(like)))
    if status in STATUS_LABELS:
        query = status_filter(query, status)
    return query


def list_args():
    status = request.args.get("status", "all")
    if status not in dict(STATUS_TABS):
        status = "all"
    dept_id = parse_int(request.args.get("dept"))
    q = (request.args.get("q") or "").strip()
    sort = request.args.get("sort", "hire_desc")
    if sort not in SORTS:
        sort = "hire_desc"
    return status, dept_id, q, sort


@bp.route("/employees")
def list_employees():
    status, dept_id, q, sort = list_args()
    employees = (
        filtered_query(status, dept_id, q)
        .options(selectinload(Employee.tasks), joinedload(Employee.department))
        .order_by(SORTS[sort][1], Employee.id)
        .all()
    )
    tab_counts = {key: filtered_query(key, dept_id, q).count() for key, _ in STATUS_TABS}
    return render_template(
        "employees/list.html",
        employees=employees,
        tabs=STATUS_TABS,
        tab_counts=tab_counts,
        status=status,
        dept_id=dept_id,
        q=q,
        sort=sort,
        sorts={k: v[0] for k, v in SORTS.items()},
        departments=Department.query.order_by(Department.name).all(),
    )


def _csv_cell(value) -> str:
    """CSV 수식 주입 방지."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


@bp.route("/employees/export.csv")
def export_csv():
    status, dept_id, q, sort = list_args()
    employees = (
        filtered_query(status, dept_id, q)
        .options(selectinload(Employee.tasks), joinedload(Employee.department))
        .order_by(SORTS[sort][1], Employee.id)
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["사번", "이름", "부서", "직급", "직무", "입사유형", "입사일", "경과일",
                     "온보딩상태", "현재구간", "진행률(%)", "남은일수", "관심필요", "이메일", "연락처"])
    for e in employees:
        writer.writerow([_csv_cell(v) for v in [
            e.emp_no, e.name, e.department.name if e.department else "", e.position, e.job_title,
            e.hire_type, e.hire_date.isoformat(), e.day_label, e.onboarding_status,
            e.current_phase, e.progress, "" if e.days_remaining is None else e.days_remaining,
            "Y" if e.needs_attention else "", e.email, e.phone,
        ]])
    data = "﻿" + buf.getvalue()  # UTF-8 BOM: 엑셀 한글 깨짐 방지
    return Response(
        data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename*=UTF-8''employees.csv"},
    )


def _form_choices(exclude_id=None):
    people = Employee.query.order_by(Employee.name)
    if exclude_id:
        people = people.filter(Employee.id != exclude_id)
    return {
        "departments": Department.query.order_by(Department.name).all(),
        "people": people.all(),
        "templates": OnboardingTemplate.query.order_by(OnboardingTemplate.name).all(),
        "hire_types": HIRE_TYPES,
    }


def _fill_from_form(emp: Employee, form) -> list[str]:
    errors = []
    emp.emp_no = (form.get("emp_no") or "").strip()
    emp.name = (form.get("name") or "").strip()
    emp.department_id = parse_int(form.get("department_id"))
    emp.position = (form.get("position") or "").strip() or None
    emp.job_title = (form.get("job_title") or "").strip() or None
    emp.hire_type = form.get("hire_type") if form.get("hire_type") in HIRE_TYPES else "신입"
    hire_date = parse_date(form.get("hire_date"))
    emp.email = (form.get("email") or "").strip() or None
    emp.phone = (form.get("phone") or "").strip() or None
    emp.manager_id = parse_int(form.get("manager_id"))
    emp.buddy_id = parse_int(form.get("buddy_id"))
    emp.memo = (form.get("memo") or "").strip() or None

    if not emp.emp_no:
        errors.append("사번을 입력하세요.")
    if not emp.name:
        errors.append("이름을 입력하세요.")
    if not emp.department_id:
        errors.append("부서를 선택하세요.")
    elif not db.session.get(Department, emp.department_id):
        errors.append("존재하지 않는 부서입니다.")
    if not hire_date:
        errors.append("입사일을 YYYY-MM-DD 형식으로 입력하세요.")
    else:
        emp.hire_date = hire_date
    if emp.id and (emp.manager_id == emp.id or emp.buddy_id == emp.id):
        errors.append("본인을 팀장이나 버디로 지정할 수 없습니다.")
    for fk in (emp.manager_id, emp.buddy_id):
        if fk and not db.session.get(Employee, fk):
            errors.append("존재하지 않는 팀장/버디입니다.")
    if emp.emp_no:
        dup = Employee.query.filter(Employee.emp_no == emp.emp_no)
        if emp.id:
            dup = dup.filter(Employee.id != emp.id)
        if dup.first():
            errors.append("이미 존재하는 사번입니다.")
    return errors


@bp.route("/employees/new", methods=["GET", "POST"])
def new_employee():
    emp = Employee(hire_type="신입")
    if request.method == "POST":
        with db.session.no_autoflush:
            errors = _fill_from_form(emp, request.form)
        if errors:
            for msg in errors:
                flash(msg, "danger")
            return render_template("employees/form.html", emp=emp, form=request.form,
                                   **_form_choices())
        db.session.add(emp)
        db.session.flush()
        tpl_id = parse_int(request.form.get("template_id"))
        created = 0
        if tpl_id:
            tpl = db.session.get(OnboardingTemplate, tpl_id)
            if tpl:
                created = apply_template(emp, tpl)
        db.session.commit()
        msg = f"{emp.name} 님을 등록했습니다."
        if created:
            msg += f" 온보딩 업무 {created}건이 생성되었습니다."
        flash(msg, "success")
        return redirect(url_for("employees.detail", emp_id=emp.id))
    return render_template("employees/form.html", emp=emp, form={}, **_form_choices())


@bp.route("/employees/<int:emp_id>")
def detail(emp_id):
    emp = db.session.get(Employee, emp_id) or abort(404)
    return render_template(
        "employees/detail.html",
        emp=emp,
        templates=OnboardingTemplate.query.order_by(OnboardingTemplate.name).all(),
    )


@bp.route("/employees/<int:emp_id>/edit", methods=["GET", "POST"])
def edit_employee(emp_id):
    emp = db.session.get(Employee, emp_id) or abort(404)
    if request.method == "POST":
        with db.session.no_autoflush:
            errors = _fill_from_form(emp, request.form)
        if errors:
            db.session.rollback()
            emp = db.session.get(Employee, emp_id)
            for msg in errors:
                flash(msg, "danger")
            return render_template("employees/form.html", emp=emp, form=request.form,
                                   **_form_choices(emp_id))
        db.session.commit()
        flash("직원 정보를 수정했습니다.", "success")
        return redirect(url_for("employees.detail", emp_id=emp.id))
    return render_template("employees/form.html", emp=emp, form={}, **_form_choices(emp_id))


@bp.route("/employees/<int:emp_id>/delete", methods=["POST"])
def delete_employee(emp_id):
    emp = db.session.get(Employee, emp_id) or abort(404)
    name = emp.name
    db.session.delete(emp)
    db.session.commit()
    flash(f"{name} 님과 온보딩 업무를 삭제했습니다.", "success")
    return redirect(url_for("employees.list_employees"))


@bp.route("/employees/<int:emp_id>/apply-template", methods=["POST"])
def apply_template_route(emp_id):
    emp = db.session.get(Employee, emp_id) or abort(404)
    tpl = db.session.get(OnboardingTemplate, parse_int(request.form.get("template_id"), 0))
    if not tpl:
        flash("템플릿을 선택하세요.", "danger")
        return redirect(url_for("employees.detail", emp_id=emp_id))
    replace = request.form.get("mode") == "replace"
    created = apply_template(emp, tpl, replace=replace)
    db.session.commit()
    flash(f"'{tpl.name}' 템플릿으로 업무 {created}건을 {'교체' if replace else '추가'}했습니다.", "success")
    return redirect(url_for("employees.detail", emp_id=emp_id))


# ----- 부서 관리 -----
@bp.route("/departments", methods=["GET", "POST"])
def departments():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        dept_id = parse_int(request.form.get("dept_id"))
        if not name:
            flash("부서명을 입력하세요.", "danger")
        elif Department.query.filter(Department.name == name, Department.id != (dept_id or 0)).first():
            flash("이미 있는 부서명입니다.", "danger")
        elif dept_id:
            dept = db.session.get(Department, dept_id) or abort(404)
            dept.name = name
            db.session.commit()
            flash("부서명을 수정했습니다.", "success")
        else:
            db.session.add(Department(name=name))
            db.session.commit()
            flash(f"'{name}' 부서를 추가했습니다.", "success")
        return redirect(url_for("employees.departments"))
    depts = Department.query.order_by(Department.name).all()
    return render_template("departments.html", departments=depts)


@bp.route("/departments/<int:dept_id>/delete", methods=["POST"])
def delete_department(dept_id):
    dept = db.session.get(Department, dept_id) or abort(404)
    if dept.employees:
        flash("소속 직원이 있는 부서는 삭제할 수 없습니다.", "danger")
    else:
        db.session.delete(dept)
        db.session.commit()
        flash("부서를 삭제했습니다.", "success")
    return redirect(url_for("employees.departments"))
