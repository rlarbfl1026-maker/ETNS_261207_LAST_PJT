"""초기 데이터 생성: python seed.py  (기존 데이터를 지우고 다시 만들려면 --force)"""
import sys
from datetime import timedelta

from app import create_app
from models import (
    Department,
    Employee,
    OnboardingTemplate,
    TemplateItem,
    apply_template,
    db,
    today,
)

DEPARTMENTS = ["경영지원팀", "인사팀", "개발팀", "마케팅팀", "영업팀"]

# (구간, 업무, 담당, 시작 오프셋, 기간)
DEFAULT_TEMPLATE = [
    ("프리보딩", "환영 메시지·첫날 안내 발송", "인사팀", -7, 1),
    ("프리보딩", "입사 서류 제출(계좌·4대보험)", "입사자", -7, 5),
    ("프리보딩", "장비·계정 사전 요청", "인사팀", -5, 3),
    ("첫 주", "오리엔테이션·시스템 사용 안내", "인사팀", 1, 1),
    ("첫 주", "버디 첫 만남", "버디", 1, 1),
    ("첫 주", "팀장 환영 면담", "팀장", 2, 1),
    ("첫 주", "법정 의무교육 이수", "입사자", 2, 5),
    ("첫 주", "첫 주 마무리 회고", "입사자", 7, 1),
    ("첫 달", "역할·기대 결과 합의 1:1", "팀장", 8, 3),
    ("첫 달", "핵심 업무 학습", "입사자", 11, 17),
    ("첫 달", "30일 회고 면담", "팀장", 28, 3),
    ("정착기", "첫 성과 목표 설정·수행", "입사자", 31, 25),
    ("정착기", "타 부서 이해 세션", "인사팀", 35, 10),
    ("정착기", "중간 피드백 면담(60일)", "팀장", 56, 5),
    ("수습 마무리", "수습 평가 기준 공유", "팀장", 61, 3),
    ("수습 마무리", "자기 회고 작성", "입사자", 75, 7),
    ("수습 마무리", "수습 평가·90일 면담", "팀장", 85, 5),
    ("수습 마무리", "90일 만족도 설문", "인사팀", 88, 3),
]

CAREER_TEMPLATE = [
    ("프리보딩", "환영 메시지·첫날 안내 발송", "인사팀", -5, 1),
    ("프리보딩", "입사 서류 제출", "입사자", -5, 4),
    ("첫 주", "오리엔테이션", "인사팀", 1, 1),
    ("첫 주", "팀장과 기대 역할 합의", "팀장", 1, 2),
    ("첫 주", "주요 이해관계자 인사", "입사자", 2, 5),
    ("첫 달", "현황 파악·개선 제안 정리", "입사자", 8, 20),
    ("첫 달", "30일 면담", "팀장", 28, 3),
    ("정착기", "첫 과제 수행", "입사자", 31, 30),
    ("수습 마무리", "90일 성과 리뷰", "팀장", 85, 5),
]

# (사번, 이름, 부서, 직급, 직무, 유형, 입사일 오프셋(오늘 기준 일수), 진행 상황)
# 진행 상황: good = 지난 업무 대부분 완료, slow = 지난 업무 다수 미완료(관심 필요)
EMPLOYEES = [
    ("E2019001", "김지현", "인사팀", "팀장", "HRBP", "경력", -2100, None),
    ("E2020002", "이도윤", "개발팀", "팀장", "백엔드 개발", "경력", -1800, None),
    ("E2021003", "최서연", "마케팅팀", "팀장", "브랜드 마케팅", "경력", -1500, None),
    ("E2024004", "정하준", "개발팀", "선임", "프론트엔드 개발", "신입", -400, None),
    ("E2025005", "한유나", "마케팅팀", "사원", "콘텐츠 마케팅", "신입", -150, None),
    ("E2026006", "박민준", "마케팅팀", "사원", "퍼포먼스 마케팅", "신입", -21, "good"),
    ("E2026007", "윤서아", "개발팀", "사원", "백엔드 개발", "신입", -4, "good"),
    ("E2026008", "강태오", "영업팀", "사원", "B2B 영업", "신입", -45, "slow"),
    ("E2026009", "조은비", "경영지원팀", "대리", "재무회계", "경력", -70, "good"),
    ("E2026010", "임시우", "개발팀", "사원", "데이터 엔지니어", "신입", -86, "good"),
    ("E2026011", "송다인", "인사팀", "사원", "채용 담당", "신입", 5, None),
    ("E2026012", "오지훈", "영업팀", "과장", "영업 관리", "경력", 12, None),
]


def mark_progress(employee: Employee, mode: str):
    t = today()
    for i, task in enumerate(employee.tasks):
        if task.end_date < t:
            # 지난 업무: good 은 대부분 완료, slow 는 절반 이상 미완료
            if mode == "good" and i % 7 != 3:
                task.status, task.progress = "완료", 100
            elif mode == "slow" and task.phase != "프리보딩":
                task.status, task.progress = "진행중", 10
            else:
                task.status, task.progress = "완료", 100
        elif task.start_date <= t:
            span = (task.end_date - task.start_date).days + 1
            done = (t - task.start_date).days + 1
            pct = round(done / span * 100 * (0.9 if mode == "good" else 0.1))
            task.progress = max(5, min(95, pct))
            task.status = "진행중"


def seed(force: bool = False):
    app = create_app()
    with app.app_context():
        if Employee.query.first() and not force:
            answer = input("기존 데이터가 있습니다. 모두 지우고 다시 만들까요? (y/N): ")
            if answer.strip().lower() != "y":
                print("취소했습니다.")
                return
        db.drop_all()
        db.create_all()

        depts = {name: Department(name=name) for name in DEPARTMENTS}
        db.session.add_all(depts.values())

        tpl = OnboardingTemplate(name="신입 기본 90일", target_type="신입")
        for i, (phase, title, owner, offset, dur) in enumerate(DEFAULT_TEMPLATE):
            tpl.items.append(TemplateItem(phase=phase, title=title, owner_role=owner,
                                          start_offset=offset, duration_days=dur, sort_order=i))
        career = OnboardingTemplate(name="경력 기본 90일", target_type="경력")
        for i, (phase, title, owner, offset, dur) in enumerate(CAREER_TEMPLATE):
            career.items.append(TemplateItem(phase=phase, title=title, owner_role=owner,
                                             start_offset=offset, duration_days=dur, sort_order=i))
        db.session.add_all([tpl, career])
        db.session.flush()

        t = today()
        people = {}
        for emp_no, name, dept, pos, job, htype, offset, _mode in EMPLOYEES:
            e = Employee(emp_no=emp_no, name=name, department=depts[dept], position=pos,
                         job_title=job, hire_type=htype, hire_date=t + timedelta(days=offset),
                         email=f"{emp_no.lower()}@example.com", phone="010-0000-0000")
            db.session.add(e)
            people[name] = e
        db.session.flush()

        leaders = {"인사팀": "김지현", "개발팀": "이도윤", "마케팅팀": "최서연",
                   "영업팀": "김지현", "경영지원팀": "김지현"}
        buddies = {"개발팀": "정하준", "마케팅팀": "한유나"}
        for emp_no, name, dept, pos, job, htype, offset, mode in EMPLOYEES:
            e = people[name]
            if pos != "팀장":
                e.manager = people[leaders[dept]]
                if dept in buddies and buddies[dept] != name:
                    e.buddy = people[buddies[dept]]
            if offset > -91:  # 90일 이내 + 입사 예정 직원에게 템플릿 적용
                apply_template(e, career if htype == "경력" else tpl)
        db.session.flush()

        for emp_no, name, *_rest, mode in EMPLOYEES:
            if mode:
                mark_progress(people[name], mode)

        # 선행 관계 예시: '핵심 업무 학습' 은 '역할·기대 결과 합의 1:1' 이후
        for e in people.values():
            by_title = {task.title: task for task in e.tasks}
            if "핵심 업무 학습" in by_title and "역할·기대 결과 합의 1:1" in by_title:
                by_title["핵심 업무 학습"].depends_on = by_title["역할·기대 결과 합의 1:1"]
            if "수습 평가·90일 면담" in by_title and "자기 회고 작성" in by_title:
                by_title["수습 평가·90일 면담"].depends_on = by_title["자기 회고 작성"]

        db.session.commit()
        print(f"초기 데이터 생성 완료: 부서 {len(depts)}개, 템플릿 2개, 직원 {len(people)}명")


if __name__ == "__main__":
    seed(force="--force" in sys.argv)
