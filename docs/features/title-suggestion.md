# 추천 제목

- 상태: 만든 것
- owner(설계·책임): kartee-dev (연결 ⑤)
- 지금까지 구현: 첫 버전: kartee-dev ([#99](https://github.com/prompatch-team/prompatch-check/pull/99))

## 문제와 목표

글은 다 썼는데 제목이 가이드의 제목 조건과 내 글 내용을 같이 담지 못할 때가 있어요. 블로거가 원할 때만, 내 글에 맞는 제목 하나를 제안하는 것이 목표예요. 글에 없는 말이나 가이드가 금지한 말이 제목에 들어가면 안 돼요.

## 사용자 시나리오

1. 점검 결과의 제목 추천 카드에는 AI 없이 만든 틀이 먼저 보여요. 빈칸(○○)은 블로거가 채워요.
2. "추천 제목 받기"를 누르면 그때 한 번, 내 글이 AI로 가고 제목 하나가 와요.
3. 틀은 복사만 할 수 있어요.
4. 코드 검사에 걸리면 제목 대신 "직접 써 주세요" 한 줄과 틀만 와요.

## 설계와 이유

- 블로거가 누를 때만 AI를 불러요. 점검할 때마다 글이 AI로 가지 않게 하려는 것이에요.
- 받은 제목은 초안 제목과 같은 규칙으로 코드가 다시 봐요: 대가를 받지 않았다는 말, 효능 단정, 같은 낱말 반복, 내 글에 없는 말, 가이드의 금지어. 걸리면 제목을 주지 않아요.
- 가이드에 생성형 AI 금지 항목이 있으면 단추를 누를 때 금지로 본 가이드 문장과 함께 먼저 경고하고, '알겠습니다'를 눌러야 만들어요. 금지로 안 잡힌 캠페인에서는 '가이드에 AI 사용 금지가 없는지 확인했어요'를 눌러야 해요. 누른 것은 저장하지 않고 캠페인마다 다시 물어요 (2026-12-04 밤). 전에는 금지 캠페인에서 단추가 없었어요.
- 가이드가 제목 모양을 정했으면 틀도 내지 않아요.
- 서버는 받은 글과 만든 제목을 저장하지 않아요. 기록에는 글자 수, 시간, 토큰, 모델과 제목을 줬는지만 남겨요.

## 완료 기준

- `python -m unittest be.test_draft_api`의 `TitleApi` 묶음이 통과해요.
- AI 키가 있을 때: 지어낸 글의 점검 결과에서 "추천 제목 받기"를 누르면 제목 하나 또는 "직접 써 주세요"가 와요. 이 확인은 AI를 불러요.

## 관련 자료

- 코드: `ai/draft.py`의 `suggest_title`, `be/server.py`의 `/api/title`, `be/engine.py`의 제목 틀
- 형식: `contracts/title-request.schema.json`, `contracts/title-result.schema.json`
- 테스트: `be/test_draft_api.py`의 `TitleApi`, `be/test_engine.py`의 `TitlePick`
- PR: [#99](https://github.com/prompatch-team/prompatch-check/pull/99), [#120](https://github.com/prompatch-team/prompatch-check/pull/120)
- 가이드와 내 글에 없는 지역 이름은 빈칸(○○)으로 바꿔서 줘요. PR [#102](https://github.com/prompatch-team/prompatch-check/pull/102)
