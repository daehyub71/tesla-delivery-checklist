# 예시 자료

여기에는 **지어낸 자료만** 둔다. 실제 할 일 목록, 업체, 가격, 후기 주소, 내 날짜는 `private/`에 있고 저장소에 올리지 않는다.

| 파일 | 내용 |
|---|---|
| `checklist.json` | 단계별 할 일. 이유, 방법, 기한, 보일 조건, 근거와 확인 날짜 |
| `rules.json` | 바뀌는 제도 값과 확정/예고 |
| `picks.json` | 틴팅 추천 한 곳과 물건 목록 |
| `profile.json` | 계약일과 내 조건 |
| `morning.json` | 아침 작업의 마지막 결과 |

형식은 `python -m scripts.check_data`가 검사한다. 화면이 쓰는 형식은 `web/src/lib/types.ts`에 있다.
