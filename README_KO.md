# 테슬라 인도 체크리스트

[English](README.md)

모델 Y 신차를 계약한 날부터 인도 뒤 1년까지 챙길 일을 정리하는 개인용 체크리스트입니다.

> **상태: 아침 작업이 돌고 있고, 화면은 로그인한 본인만 여는 주소로 배포했습니다.** 아래 화면은 지어낸 예시 자료로 찍었습니다.
>
> 비공식 개인 프로젝트이며 테슬라와 관계가 없습니다.

![홈과 추천](docs/images/app-mac.png)

![휴대폰 화면](docs/images/app-phones.png)

```bash
cd web && npm install && npm run dev   # 예시 자료, http://localhost:3000
```

## 왜 만드나

공식 절차는 찾기 쉽습니다. 어려운 것은 틴팅 업체와 매트 고르기입니다. 후기는 흩어져 있고 광고가 많이 섞여 있습니다. 그래서 매일 아침 후기를 읽어 추천 한 곳과 달라진 점만 알려 주려고 합니다.

## 기능

- 8단계 할 일과, 계약일·인도일로 계산한 기한
- 틴팅 업체 추천 한 곳과 대안 한 곳. 등록하지 않은 업체도 차주 3명 이상이 추천하면 알림
- 살 것 목록, 전기차 보조금과 세금이 바뀐다는 소식
- 고를 수 있는 짧은 물건 목록과 최저가 표시
- 달라진 점이나 기한이 온 할 일이 있는 날에만 오는 07:00 메일
- 인도 당일 확인은 인터넷 없이도 되고, 이상 있는 곳에 메모를 남길 수 있음
- 07:30에 아침 작업을 확인해, 다시 돌려도 고장이면 그날 메일로 알림
- 브라우저에 먼저 저장하고, 로그인해야 열리는 Cloudflare Worker로 기기끼리 맞추는 기록 (나중에 누른 것을 따름)
- 인터넷이 끊겨도 되는 인도 당일 확인

## 소스는 공개, 데이터는 비공개

![공개와 비공개](docs/images/plan-public-private.png)

저장소에는 코드, 문서, 지어낸 예시 자료만 있습니다. 실제 체크리스트와 업체, 가격, 개인 기록은 넣지 않습니다. 올릴 때마다 이력 전체를 검사합니다.

## 작동 방식 (계획)

![구조](docs/images/plan-architecture.png)

- **아침 작업:** Python 표준 라이브러리, 맥에서 예약 실행
- **웹사이트:** Next.js 정적 화면과 TypeScript, Cloudflare Workers와 D1, 로그인해야 열림

## 개발

```bash
python3.13 -m venv venv
venv/bin/pip install -r requirements-dev.txt
git config core.hooksPath scripts/hooks
venv/bin/pytest
```

`scripts/verify.sh`는 린트, 타입, 시험, 개인 자료를 검사합니다. 개인 자료 검사에는 직접 만든 `private/blocklist.txt`가 필요합니다. 사는 지역이나 업체 이름처럼 올리면 안 되는 낱말을 한 줄에 하나씩 적습니다.

아침 작업은 `~/.cache/tesla-delivery-checklist/morning/`의 `config.json`(검색어, 업체, 물건, 새 업체를 찾을 지역, 제도 소식 주제)과 `mail.env`(지메일 앱 비밀번호)를 읽습니다. [ego lite](https://lite.ego.app) 브라우저가 필요합니다.

```bash
venv/bin/python -m morning.run --dry-run   # 저장하거나 보내지 않고 확인
venv/bin/python -m morning.mark 틴팅 완료    # 예약했으면 그만 찾기
venv/bin/python -m morning.mark 인도 완료    # 차를 받았으면 제도 소식 그만 찾기
scripts/install_launchd.sh --load          # 07:00 실행과 07:30 확인 예약
```

## 문서

[SPEC](docs/SPEC.md) · [PLAN](docs/PLAN.md) · [DESIGN](docs/DESIGN.md) · [TASKS](docs/TASKS.md) · [MEASURE](docs/MEASURE.md)
