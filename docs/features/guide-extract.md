# 가이드에서 조건 뽑기

- 상태: 만든 것
- owner(설계·책임): hoon5198 (AI, 연결 ①)
- 지금까지 구현: 첫 버전: kartee-dev ([#24](https://github.com/prompatch-team/prompatch-check/pull/24)) / 이어받은 수정: hoon5198 ([#52](https://github.com/prompatch-team/prompatch-check/pull/52), [#53](https://github.com/prompatch-team/prompatch-check/pull/53), [#73](https://github.com/prompatch-team/prompatch-check/pull/73))

## 문제와 목표

체험단 가이드는 플랫폼마다 모양이 다르고, 조건이 정해진 칸과 자유롭게 쓴 문장에 섞여 있어요. 블로거가 붙여 넣은 가이드 원문에서 조건을 뽑아 조건 목록(연결 ①)으로 내보내는 것이 목표예요. 가이드에 없는 조건은 만들지 않아요.

## 사용자 시나리오

1. 블로거가 가이드를 붙여 넣고 "점검하기"를 눌러요.
2. 코드가 가이드의 고정 칸에서 읽은 조건으로 먼저 결과가 나와요.
3. 나머지 문장에서 AI가 뽑은 조건이 도착하면 결과에 이어 붙어요.
4. 코드가 확인하지 못한 조건은 "가이드의 이 부분을 직접 봐 주세요" 안내로 남아요.

## 설계와 이유

- 플랫폼별 고정 칸은 코드가 먼저 읽어요 (`source: "rule"`). 모양이 정해진 칸은 코드가 더 정확하고, AI 키가 없어도 여기까지는 돼요.
- AI에는 고정 칸을 가린 사본만 보내요. 처음에는 가이드 전체를 보냈고, 가린 뒤 AI 입력이 줄었어요. 숫자는 [docs/metrics.md](../metrics.md)에 있어요.
- AI 결과를 그대로 믿지 않아요. 조건마다 인용(`guide_quote`)이 가이드 원문에 그대로 있어야 하고, 키워드·금지어·문구·주소도 원문에 있어야 해요. 없으면 버리고 버린 이유를 목록으로 돌려줘요.
- 기준 숫자를 인용에서 확인하지 못하면 `needs_review`를 붙여 블로거가 확인하게 해요. 숫자가 없으면 1 같은 값을 지어내지 않아요.
- AI가 놓친 조건은 코드가 가이드 원문에서 메워요: 협찬 표시(협찬 사실을 밝혀 달라는 줄도), 생성형 AI 금지, 꼭 지킬 글자 수, 사고 나서 돌려받는 캠페인. "쯤", "정도", "좋아요" 같은 말이 붙은 권장 글자 수는 꼭 지킬 숫자로 넣지 않아요 (2026-12-04).
- AI는 기준값만 뽑아요. 세는 일은 BE가 해요.
- 가이드 글은 자료로만 다뤄요. 가이드 속 문장이 AI의 답을 바꿔 놓아도 조건 형식 밖의 결과가 나가지 않는지 따로 시험해요.

## 완료 기준

- `samples/guide-sample.md`를 붙여 넣으면 조건표가 나오고, 조건마다 가이드 원문 인용이 붙어 있어요.
- AI 키 없이 `python -m unittest ai.test_extract ai.test_security`가 통과해요 (2026-12-03: 114개 중 1개 건너뜀, 7개).
- 실제 AI로 한 번 보는 명령은 [ai/README.md](../../ai/README.md)의 "실행" 2번이에요. AI를 한 번 불러요.

## 관련 자료

- 코드: `ai/extract.py`, `ai/prompt.py`, `ai/client.py`, `be/server.py`의 `/api/extract`, `be/recorded.py`
- 형식: `contracts/conditions.schema.json`, `contracts/conditions.example.json`
- 테스트: `ai/test_extract.py`, `ai/test_security.py`
- 이슈: [#3](https://github.com/prompatch-team/prompatch-check/issues/3), [#4](https://github.com/prompatch-team/prompatch-check/issues/4), [#5](https://github.com/prompatch-team/prompatch-check/issues/5), [#6](https://github.com/prompatch-team/prompatch-check/issues/6), [#23](https://github.com/prompatch-team/prompatch-check/issues/23), [#27](https://github.com/prompatch-team/prompatch-check/issues/27), [#117](https://github.com/prompatch-team/prompatch-check/issues/117), [#118](https://github.com/prompatch-team/prompatch-check/issues/118), [#119](https://github.com/prompatch-team/prompatch-check/issues/119)
- PR: [#24](https://github.com/prompatch-team/prompatch-check/pull/24), [#52](https://github.com/prompatch-team/prompatch-check/pull/52), [#53](https://github.com/prompatch-team/prompatch-check/pull/53), [#73](https://github.com/prompatch-team/prompatch-check/pull/73), [#120](https://github.com/prompatch-team/prompatch-check/pull/120), [#121](https://github.com/prompatch-team/prompatch-check/pull/121), [#122](https://github.com/prompatch-team/prompatch-check/pull/122), [#144](https://github.com/prompatch-team/prompatch-check/pull/144)
- 알려진 빈틈 (열린 이슈): 자리가 적힌 협찬 문구 [#82](https://github.com/prompatch-team/prompatch-check/issues/82), "해시태그 N개 이상"의 개수 [#83](https://github.com/prompatch-team/prompatch-check/issues/83), 띄어쓰기가 든 키워드 칸 [#84](https://github.com/prompatch-team/prompatch-check/issues/84)
