"""온보딩 템플릿 관리."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from models import (
    OWNER_ROLES,
    PHASE_NAMES,
    TEMPLATE_TARGETS,
    OnboardingTemplate,
    TemplateItem,
    db,
)
from utils import parse_int

bp = Blueprint("templates_mgmt", __name__)


@bp.route("/templates")
def list_templates():
    templates = OnboardingTemplate.query.order_by(OnboardingTemplate.name).all()
    return render_template("onboarding_templates/list.html", templates=templates)


def _read_items(form) -> tuple[list[dict], list[str]]:
    titles = form.getlist("item_title")
    phases = form.getlist("item_phase")
    owners = form.getlist("item_owner")
    offsets = form.getlist("item_offset")
    durations = form.getlist("item_duration")
    descs = form.getlist("item_desc")
    items, errors = [], []
    for i, title in enumerate(titles):
        title = title.strip()
        if not title:
            continue  # 빈 행은 무시
        row = i + 1
        offset = parse_int(offsets[i] if i < len(offsets) else None)
        duration = parse_int(durations[i] if i < len(durations) else None)
        phase = phases[i] if i < len(phases) else ""
        owner = owners[i] if i < len(owners) else ""
        if offset is None or offset == 0:
            errors.append(f"{row}행 '{title}': 시작 일차는 0이 아닌 정수여야 합니다(1=입사일, -1=입사 전날).")
        if duration is None or duration < 1:
            errors.append(f"{row}행 '{title}': 기간은 1일 이상이어야 합니다.")
        items.append({
            "title": title,
            "phase": phase if phase in PHASE_NAMES else "첫 주",
            "owner_role": owner if owner in OWNER_ROLES else "입사자",
            "start_offset": offset or 1,
            "duration_days": duration or 1,
            "description": (descs[i].strip() if i < len(descs) else "") or None,
        })
    return items, errors


def _save(tpl: OnboardingTemplate | None):
    form = request.form
    name = (form.get("name") or "").strip()
    target = form.get("target_type") if form.get("target_type") in TEMPLATE_TARGETS else "공통"
    items, errors = _read_items(form)
    if not name:
        errors.insert(0, "템플릿명을 입력하세요.")
    if not items:
        errors.append("업무 항목을 1개 이상 입력하세요.")
    if errors:
        for msg in errors:
            flash(msg, "danger")
        return render_template("onboarding_templates/form.html", tpl=tpl, name=name,
                               target_type=target, items=items, targets=TEMPLATE_TARGETS)
    if tpl is None:
        tpl = OnboardingTemplate()
        db.session.add(tpl)
    tpl.name, tpl.target_type = name, target
    tpl.items.clear()
    for i, it in enumerate(items):
        tpl.items.append(TemplateItem(sort_order=i, **it))
    db.session.commit()
    flash(f"'{name}' 템플릿을 저장했습니다.", "success")
    return redirect(url_for("templates_mgmt.list_templates"))


@bp.route("/templates/new", methods=["GET", "POST"])
def new_template():
    if request.method == "POST":
        return _save(None)
    return render_template("onboarding_templates/form.html", tpl=None, name="", target_type="신입",
                           items=[], targets=TEMPLATE_TARGETS)


@bp.route("/templates/<int:tpl_id>/edit", methods=["GET", "POST"])
def edit_template(tpl_id):
    tpl = db.session.get(OnboardingTemplate, tpl_id) or abort(404)
    if request.method == "POST":
        return _save(tpl)
    items = [{
        "title": it.title, "phase": it.phase, "owner_role": it.owner_role,
        "start_offset": it.start_offset, "duration_days": it.duration_days,
        "description": it.description,
    } for it in tpl.items]
    return render_template("onboarding_templates/form.html", tpl=tpl, name=tpl.name,
                           target_type=tpl.target_type, items=items, targets=TEMPLATE_TARGETS)


@bp.route("/templates/<int:tpl_id>/delete", methods=["POST"])
def delete_template(tpl_id):
    tpl = db.session.get(OnboardingTemplate, tpl_id) or abort(404)
    db.session.delete(tpl)
    db.session.commit()
    flash("템플릿을 삭제했습니다. 이미 생성된 직원 업무는 그대로 남습니다.", "success")
    return redirect(url_for("templates_mgmt.list_templates"))
