"""로그인 / 로그아웃."""
import hmac

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for

from utils import csrf_token, safe_next

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("logged_in"):
        return redirect(url_for("dashboard.index"))
    error = None
    if request.method == "POST":
        password = request.form.get("password", "")
        expected = current_app.config["APP_PASSWORD"]
        if hmac.compare_digest(password.encode("utf-8"), expected.encode("utf-8")):
            next_url = request.args.get("next")
            session.clear()  # 세션 고정 공격 방지
            session["logged_in"] = True
            session.permanent = True  # 8시간 후 만료
            csrf_token()
            flash("로그인되었습니다.", "success")
            return redirect(safe_next(next_url, url_for("dashboard.index")))
        error = "비밀번호가 올바르지 않습니다."
    return render_template("login.html", error=error)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("로그아웃되었습니다.", "info")
    return redirect(url_for("auth.login"))
