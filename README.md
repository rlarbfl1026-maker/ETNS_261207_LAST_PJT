# 퍼스트90 — 입사 첫 90일 온보딩 동반자

Flask + SQLite 웹앱입니다. 상세 요구사항은 `PRD_입사 첫 90일 온보딩 동반자.md`를 참고하세요.

## 처음 실행

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe seed.py          # 샘플 데이터 (기존 데이터를 지우려면 --force)
.\.venv\Scripts\python.exe app.py           # http://127.0.0.1:5000
```

- 로그인 비밀번호: **1234** (`.env.example`을 `.env`로 복사해 `APP_PASSWORD`로 변경)
- 포트 5000이 이미 쓰이고 있으면: `$env:PORT=5050; .\.venv\Scripts\python.exe app.py`

## 기능
| 메뉴 | 내용 |
|---|---|
| 대시보드 | 상태별 인원, 이번 주 마감·지연 업무, 관심 필요 직원, 곧 90일 도달 직원 |
| 조직원 | 전체 / 입사 예정 / 90일 이내 / 90일 이후 탭, 검색·부서 필터·정렬, CSV 내려받기 |
| 직원 상세 | 90일 여정 구간, 진행률, 업무 체크, 템플릿 적용(추가/교체) |
| 간트차트 | 직원별(오늘선·30/60/90일선·선행 화살표) / 전체(펼치기) — 일·주·월 보기, 끌어서 일정·기간 변경 |
| 온보딩 템플릿 | 입사일 기준 상대 일차로 업무 묶음 관리 (1 = 입사일, -7 = 입사 7일 전) |
| 부서 | 추가·이름 변경·삭제 |

## 상태 구분 규칙
- 경과일 = 오늘 − 입사일 + 1 (입사 당일 = 1일차)
- 입사 예정: 입사일 이전 / 90일 이내: 1~90일차 / 90일 이후: 91일차부터
- 관심 필요: 90일 이내이면서 진행률 ≤ (경과일 ÷ 90 × 100) − 20

## 테스트
```powershell
.\.venv\Scripts\python.exe -m unittest discover tests -v
```
임시 DB로 PRD 인수 시나리오 15개를 확인합니다(실제 DB는 건드리지 않음).

## 백업
데이터는 `instance\onboarding.db` 파일 하나입니다. 서버를 멈춘 뒤 이 파일을 복사하면 백업됩니다.
