# 팁과 조언 카드

- 상태: 만든 것
- owner(설계·책임): donghwan2928-ops (BE). 화면은 gimg72407-alt (FE)
- 지금까지 구현: 첫 버전: kartee-dev ([#22](https://github.com/prompatch-team/prompatch-check/pull/22), 조언 카드는 [#99](https://github.com/prompatch-team/prompatch-check/pull/99))

## 문제와 목표

빠진 조건을 알려 주는 것만으로는 어디를 어떻게 고칠지 막막할 때가 있어요. 판정과는 따로, 고치는 데 도움이 되는 자리와 짧은 틀을 보여 주는 것이 목표예요. 글을 대신 써 주지는 않아요.

## 사용자 시나리오

1. 키워드 횟수가 모자라면 그 조건 카드 밑에 "키워드가 어울리는 문단"과 빈칸(○○)이 있는 짧은 틀이 나와요.
2. 키워드를 띄어 써서 세지지 않은 곳이 있으면 그 자리를 알려 줘요.
3. 결과 오른쪽 "추천"의 "검색에 잘 뜨게" 묶음에 조언 카드가 두 개씩 펼쳐져 있어요. "더 많이 눌리게" 카드는 화면에서 숨겼어요 (2026-12-05 카티 결정, 클릭률 서브 엔진으로 옮길 후보). 서버 카드와 코드는 그대로이고, 제목 추천 카드만 따로 보여요.
4. "이렇게 바꿔 볼 수도 있어요" 제안은 블로거가 누를 때만 원고에 들어가요.

## 설계와 이유

- 팁과 조언은 판정을 바꾸지 않아요. 결과의 개수(`summary`)와 "고칠 것"에 넣지 않아요.
- 코드 규칙으로만 만들어요. AI를 부르지 않아요.
- 문장을 통째로 써 주지 않아요. 생성형 AI를 쓰지 말라는 가이드가 흔해서, 자리와 빈칸이 있는 고정 틀만 줘요.
- 조언 카드에는 근거 급을 달아요. A는 네이버 공식 안내, C는 업계 글이에요. 고르는 기준은 모두 "우리 기준"이라고 적어요.
- 가이드와 부딪히는 카드는 내지 않아요. 가이드가 먼저예요.
- 키워드 보기는 세기만 해요. 키워드를 추천하지 않아요.
- 제목 추천 틀은 AI 없이 만들어요. 가이드가 제목 모양을 정했으면 내지 않아요.

## 완료 기준

- 키워드가 모자란 예시 원고를 점검하면 그 조건 밑에 문단 자리와 틀이 나오고, 요약의 개수는 팁이 없을 때와 같아요.
- `python -m unittest be.test_engine`의 `Tips`, `Advice`, `TitlePick` 묶음이 통과해요.

## 관련 자료

- 코드: `be/engine.py`의 팁·조언 부분, `be/phrases.py`, `fe/results.js`
- 형식: [contracts/README.md](../../contracts/README.md)의 "도움이 될 팁", "조언 카드"
- 테스트: `be/test_engine.py`의 `Tips`, `Advice`, `TitlePick`, `fe/test_fe.py`의 `AdviceScreen`
- PR: [#88](https://github.com/prompatch-team/prompatch-check/pull/88), [#99](https://github.com/prompatch-team/prompatch-check/pull/99)
