# 정답지와 정확도 재기

- 상태: 만든 것
- owner(설계·책임): kartee-dev (기준). 도구는 `ai/`에 있어요
- 지금까지 구현: 첫 버전: kartee-dev ([#25](https://github.com/prompatch-team/prompatch-check/pull/25))

## 문제와 목표

"조건을 잘 뽑는다"를 느낌이 아니라 숫자로 말해야 해요. 그런데 실제 가이드와 글은 공개 저장소에 올릴 수 없어요. 사람이 손으로 만든 정답지와 맞춰 보되, 실제 자료는 저장소 밖에 두고 숫자만 남기는 것이 목표예요.

## 사용자 시나리오

여기서 사용자는 팀원이에요.

1. 정답지를 손으로 써요. 지어낸 예시의 정답지는 `criteria/`에, 실제 자료의 정답지는 저장소 밖에 둬요.
2. `python -m ai.eval`로 저장해 둔 AI 응답을 지금 코드로 다시 채점해요. AI를 부르지 않아요.
3. 지침이나 코드를 바꾼 뒤 같은 응답으로 다시 채점해서 전과 후를 비교해요.
4. 숫자를 [docs/metrics.md](../metrics.md)에 한 줄씩 적어요. 원문 내용은 적지 않아요.

## 설계와 이유

- 실제 자료는 각자 컴퓨터의 폴더(`PROMPATCH_PRIVATE_DATA`)에서만 읽고, 화면에는 숫자만 써요.
- 저장한 응답을 다시 채점할 수 있어서, AI가 번마다 흔들리는 것과 코드를 바꿔서 달라진 것을 나눠 볼 수 있어요.
- 실제로 AI를 부를 때는 호출 상한을 코드가 세요.
- 정답지는 사람이 써요. 정답지를 고쳐서 바뀐 숫자는 성능 개선이 아니라 "기준 변경 기록" 표에 따로 적어요.
- 전과 후를 잰 방법이 다르면 "비교 주의"를 붙여요.

## 완료 기준

- 비공개 자료가 없는 컴퓨터에서 `python -m ai.eval`을 돌리면 "비공개 자료가 없어요"라고 알려 주고 끝나요 (2026-12-03 확인).
- `python -m unittest ai.test_eval`이 통과해요 (5개).
- 지어낸 예시의 정답지(`criteria/sample-answer-key.md`)와 엔진 결과가 같은지는 `be/test_engine.py`의 `Sample1`이 봐요.

## 관련 자료

- 코드: `ai/eval.py`, `ai/compare.py`, `ai/draft_eval.py`
- 정답지: `criteria/answer-key-template.md`, `criteria/sample-answer-key.md`
- 기록: [docs/metrics.md](../metrics.md)
- 테스트: `ai/test_eval.py`
- 이슈: [#1](https://github.com/prompatch-team/prompatch-check/issues/1), [#6](https://github.com/prompatch-team/prompatch-check/issues/6), [#27](https://github.com/prompatch-team/prompatch-check/issues/27), [#30](https://github.com/prompatch-team/prompatch-check/issues/30)
- PR: [#25](https://github.com/prompatch-team/prompatch-check/pull/25), [#31](https://github.com/prompatch-team/prompatch-check/pull/31), [#53](https://github.com/prompatch-team/prompatch-check/pull/53), [#73](https://github.com/prompatch-team/prompatch-check/pull/73)
