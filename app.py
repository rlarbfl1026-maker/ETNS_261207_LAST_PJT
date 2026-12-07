"""입사 첫 90일 온보딩 동반자 「퍼스트90」 — 실행: python app.py"""
import hmac
import os

from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for

from config import Config
from models import (
    ONBOARDING_DAYS,
    OWNER_ROLES,
    PHASE_CLASS,
    PHASE_NAMES,
    STATUS_LABELS,
    db,
    today,
)
from utils import csrf_token

PUBLIC_ENDPOINTS = {"auth.login", "static"}


def create_app() -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    app.json.ensure_ascii = False
    db.init_app(app)

    from routes.auth import bp as auth_bp
    from routes.dashboard import bp as dashboard_bp
    from routes.employees import bp as employees_bp
    from routes.gantt import bp as gantt_bp
    from routes.tasks import bp as tasks_bp
    from routes.templates_mgmt import bp as templates_bp

    for bp in (auth_bp, dashboard_bp, employees_bp, tasks_bp, gantt_bp, templates_bp):
        app.register_blueprint(bp)

    @app.before_request
    def require_login():
        if request.endpoint in PUBLIC_ENDPOINTS or request.endpoint is None:
            return None
        if not session.get("logged_in"):
            if request.path.startswith("/api/"):
                return jsonify(error="로그인이 필요합니다."), 401
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return None

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            expected = session.get("_csrf")
            sent = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
            if not expected or not sent or not hmac.compare_digest(expected, sent):
                if request.path.startswith("/api/"):
                    return jsonify(error="보안 토큰이 올바르지 않습니다. 새로고침 후 다시 시도하세요."), 400
                abort(400, "보안 토큰이 올바르지 않습니다. 페이지를 새로고침한 뒤 다시 시도하세요.")
        return None

    # 상수는 Jinja 전역으로 등록 (import 한 매크로에서도 사용 가능)
    app.jinja_env.globals.update(
        csrf_token=csrf_token,
        PHASE_NAMES=PHASE_NAMES,
        PHASE_CLASS=PHASE_CLASS,
        OWNER_ROLES=OWNER_ROLES,
        STATUS_LABELS=STATUS_LABELS,
        ONBOARDING_DAYS=ONBOARDING_DAYS,
    )

    @app.context_processor
    def inject_today():
        return {"today": today()}

    @app.template_filter("ymd")
    def ymd(value):
        return value.strftime("%Y-%m-%d") if value else ""

    @app.errorhandler(400)
    def bad_request(err):
        return render_template("error.html", code=400, message=err.description), 400

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("error.html", code=404, message="요청한 페이지를 찾을 수 없습니다."), 404

    with app.app_context():
        db.create_all()

    return app


def seed_demo_data(flask_app: Flask) -> None:
    """Vercel 배포용 데모 모드: 임시 DB가 비어 있으면 샘플 데이터를 채운다."""
    with flask_app.app_context():
        from models import Employee

        if Employee.query.first() is None:
            from seed import populate

            populate()


# Vercel 은 모듈 수준의 `app` 객체를 진입점으로 쓴다.
app = create_app()
# 외부 DB(Supabase)가 없을 때만 Vercel 임시 DB 에 샘플 데이터를 채운다.
if os.environ.get("VERCEL") and not os.environ.get("DATABASE_URL"):
    seed_demo_data(app)


if __name__ == "__main__":
    # 포트가 이미 쓰이고 있으면 환경변수 PORT 로 바꿔 실행 (예: $env:PORT=5050)
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=True)
