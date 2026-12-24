# CLAUDE.md — 테슬라 인도 체크리스트

모델 Y 계약부터 인도 뒤 1년까지 챙기는 개인용 체크리스트. 작업 전에 `docs/SPEC.md` → `PLAN.md` → `DESIGN.md` → `TASKS.md` 순으로 읽는다.

## 이 저장소는 공개다

- **소스는 공개, 데이터는 비공개** (SPEC N7·D25). 체크리스트 자료, 업체, 가격, 후기 주소, 내 기록, 인도 장소와 생활 지역, 키를 코드·문서·시험·그림·커밋 메시지에 쓰지 않는다.
- 실제 자료는 `private/`(커밋 금지)와 `~/.cache/tesla-delivery-checklist/`에 둔다. 저장소에는 `data/sample/`의 지어낸 자료만 둔다.
- 새 업체나 장소를 알게 되면 `private/blocklist.txt`에 먼저 넣는다.
- 클론한 뒤 한 번: `git config core.hooksPath scripts/hooks`. 올리기 직전에 이력 전체를 검사한다. `--no-verify`로 건너뛰지 않는다.
- 그림 속 글자는 검사하지 못한다. 넣기 전에 직접 열어 본다.

## 명령

```bash
python3.13 -m venv venv && venv/bin/pip install -r requirements-dev.txt
scripts/verify.sh                                  # 린트·타입·시험·개인 자료
venv/bin/python -m scripts.check_private --history # 이력까지 검사
venv/bin/python -m scripts.check_data              # 자료 형식·근거 (예시 + private/data)
cd web && npm run dev                              # 예시 자료 화면
cd web && npm run dev:mine                         # 실제 자료 화면 (out/ 은 커밋 금지)
cd web && npm run local                            # 실제 자료 + 기록 서버 (127.0.0.1:8792, 로그인 없이)
scripts/deploy.sh                                  # 실제 자료로 배포 (잠겨 있지 않으면 멈춤)
```

## 규칙

- `morning/`은 실행할 때 표준 라이브러리만 쓴다.
- 문서에는 이해를 돕는 그림을 넣는다: `docs/images/prompts/<이름>.txt`를 쓰고 `docs/images/gen.sh <이름>` (먼저 `docs/images/logs/`를 만든다).
- 메일은 달라진 것이나 기한이 온 할 일이 있을 때만 보낸다. 추천은 스스로 바꾸지 않고 묻는다.
- 네이버 카페와 쿠팡은 예약 수집에 넣지 않는다. 다나와는 요청 사이를 10초 이상 띄운다.
- 배포는 맥에서 직접 한다. 깃허브 연동은 실제 자료를 읽을 수 없다.
