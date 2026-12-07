"""애플리케이션 설정."""
import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
# Vercel 서버는 /tmp 에만 쓸 수 있다 (서버가 새로 뜨면 사라지는 임시 공간).
ON_VERCEL = bool(os.environ.get("VERCEL"))
INSTANCE_DIR = Path("/tmp/instance") if ON_VERCEL else BASE_DIR / "instance"
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(BASE_DIR / ".env")


def _secret_key() -> str:
    """환경변수 SECRET_KEY가 없으면 instance/secret_key 파일에 무작위 키를 만들어 재사용한다."""
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    key_file = INSTANCE_DIR / "secret_key"
    if key_file.exists():
        return key_file.read_text(encoding="utf-8").strip()
    key = secrets.token_hex(32)
    key_file.write_text(key, encoding="utf-8")
    return key


class Config:
    SECRET_KEY = _secret_key()
    # 로그인 비밀번호: 환경변수 APP_PASSWORD, 없으면 기본값 1234
    APP_PASSWORD = os.environ.get("APP_PASSWORD", "1234")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or (
        "sqlite:///" + str(INSTANCE_DIR / "onboarding.db").replace("\\", "/")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    JSON_AS_ASCII = False
