# AI 말투 초안

- 상태: 만든 것
- owner(설계·책임): kartee-dev (연결 ④). AI 지침은 hoon5198
- 지금까지 구현: 첫 버전: kartee-dev ([#92](https://github.com/prompatch-team/prompatch-check/pull/92))

## 문제와 목표

가이드 조건이 많으면 빈 화면에서 시작하기 어려워요. 가이드에 맞춘 초안을 블로거 말투로 만들어 주되, 겪지 않은 일을 겪은 것처럼 쓴 글이 그대로 올라가지 않게 하는 것이 목표예요. 생성형 AI를 쓰지 말라는 가이드에서는 AI를 쓰지 않아야 해요.

## 사용자 시나리오

1. 가이드를 넣고 "점검하기"를 눌러 "초안 만들기"를 골라요. 경험 메모 칸은 접혀 있고 적어도 되고 안 적어도 돼요.
2. 초안을 만들면 제목과 본문이 나와요. 경험·느낌·평가 문장은 노란색 `[예시]`로 표시돼 있어요.
3. `[예시]` 문장을 내 경험으로 바꿔 써요. 복사한 글에도 "[예시]" 글자가 남아요.
4. 복사해서 네이버 글쓰기 화면에 직접 붙여 넣어요.
5. 점검하면 남은 `[예시]`가 "고칠 것"으로 나와요. 초안 결과 화면에서는 "바꿀 곳"으로 따로 보여 주고 문단으로 세요 (2026-12-06).

가이드에 생성형 AI 금지 항목이 있으면 단추를 누를 때 금지로 본 가이드 문장과 함께 먼저 경고하고, '알겠습니다'를 눌러야 만들어요. 금지로 안 잡힌 캠페인에서는 '가이드에 AI 사용 금지가 없는지 확인했어요'를 눌러야 해요. 누른 것은 저장하지 않고 캠페인마다 다시 물어요. 이 확인은 "초안 만들기"를 고른 뒤 가운데 창으로 하나씩 떠요 (2026-12-04 밤, 창은 2026-12-05).

## 설계와 이유

- `[예시]` 표시는 AI의 말을 믿지 않고 코드가 붙여요. 가이드 안내 문장, 말투 카드의 인사와 마무리, 메모와 맞는 문장만 빼고 모두 `[예시]`예요. 메모와 맞는지도 코드가 대조해요.
- 처음에는 "메모에 없는 경험·평가는 만들지 않는다"였어요. 2026-12-02에 메모가 없어도 만들되 경험 문장은 모두 `[예시]`로 표시하는 쪽으로 바꿨어요 (연결 ④ 0.5 → 0.6).
- 대가를 받지 않았다는 말과, 화장품·건강 제품의 효능을 단정하는 말은 초안에 쓰지 않아요. 지시문과 코드 검사 둘 다로 막아요.
- 글자 수, 태그 줄, 협찬 문구, 모자란 키워드 자리는 코드가 맞춰요. AI에 세게 하지 않아요.
- 금지 캠페인에서 AI 없이 만들던 가이드 뼈대는 없앴어요 (2026-12-04 밤). 서버는 금지 캠페인의 초안 요청을 블로거가 경고를 보고 "알겠습니다"를 눌렀을 때만 받아요.
- 초안을 네이버 화면에 자동으로 넣지 않아요. 블로거가 복사해서 붙여 넣어요.
- "가이드 점검 통과" 같은 표시는 쓰지 않아요. 초안 위에 남은 일을 칸으로 보여 줘요: 고칠 것, 예시 문장, 사진 자리, 직접 볼 것 (2026-12-06. 전에는 "가이드 항목 N개 중 M개 반영"과 남은 일 한 줄).
- 메모, 말투 카드, 초안은 서버에 저장하지 않아요. 로그인이 없고 사용량은 IP 한도로 막아요.

## 완료 기준

- AI 키 없이 `python -m unittest ai.test_draft be.test_draft_api`가 통과해요 (2026-12-03: 69개, 13개).
- AI 키가 있을 때: 지어낸 가이드로 초안을 만들면 경험 문장이 모두 `[예시]`로 시작하고, 그 초안을 그대로 점검하면 "예시 문장이 N곳 남아 있어요"가 고칠 것으로 나와요. 이 확인은 AI를 불러요.
- AI 금지 항목이 있는 지어낸 가이드에서는 단추를 누르면 경고가 먼저 뜨고, "알겠습니다"를 누르기 전에는 AI를 부르지 않아요.

## 관련 자료

- 코드: `ai/draft.py`, `ai/draft_eval.py`, `be/server.py`의 `/api/draft`, `fe/draft.js`
- 형식: `contracts/draft-request.schema.json`, `contracts/draft-result.schema.json`
- 테스트: `ai/test_draft.py`, `be/test_draft_api.py`, `fe/test_fe.py`의 `VoiceAndDraftOnTheScreen`
- PR: [#92](https://github.com/prompatch-team/prompatch-check/pull/92), [#94](https://github.com/prompatch-team/prompatch-check/pull/94), [#96](https://github.com/prompatch-team/prompatch-check/pull/96), [#97](https://github.com/prompatch-team/prompatch-check/pull/97), [#99](https://github.com/prompatch-team/prompatch-check/pull/99), [#102](https://github.com/prompatch-team/prompatch-check/pull/102). 처음 판 [#61](https://github.com/prompatch-team/prompatch-check/pull/61)은 합치지 않고 닫았어요
- 가이드와 메모에 없는 지역 이름은 코드가 빈칸(○○)으로 바꿔요. 이슈 [#101](https://github.com/prompatch-team/prompatch-check/issues/101), PR [#102](https://github.com/prompatch-team/prompatch-check/pull/102)
- 닫힘: 지침에서 메모에 없는 평가·권유 문장 줄이기 [#59](https://github.com/prompatch-team/prompatch-check/issues/59) (12/2에 초안 규칙이 바뀌어 경험 문장은 코드가 [예시]로 표시해요)
- 금지 캠페인 경고와 가이드 확인 칸: PR [#120](https://github.com/prompatch-team/prompatch-check/pull/120)
