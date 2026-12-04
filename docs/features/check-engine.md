# 조건 점검 엔진

- 상태: 만든 것
- owner(설계·책임): donghwan2928-ops (BE)
- 지금까지 구현: 첫 버전: donghwan2928-ops ([#14](https://github.com/prompatch-team/prompatch-check/pull/14), 세기 첫 판), kartee-dev ([#22](https://github.com/prompatch-team/prompatch-check/pull/22), 엔진)

## 문제와 목표

블로거는 키워드 횟수, 글자 수, 사진 장수를 손으로 세요. 조건 목록과 원고를 받아 조건마다 지킴(`kept`), 빠짐(`missing`), 판단 보류(`hold`)를 정하고, 숫자와 원고 안 위치를 돌려주는 것이 목표예요.

## 사용자 시나리오

1. 블로거가 가이드와 원고를 붙여 넣고 "점검하기"를 눌러요.
2. 조건마다 "지금 N · 가이드 M 이상" 같은 숫자와, 원고에서 해당하는 자리가 나와요.
3. 원고를 고치고 다시 점검해요. 가이드가 그대로면 조건을 다시 뽑지 않아요.

## 설계와 이유

- 조건 14가지를 코드로 판정해요. 종류와 `params`는 [contracts/README.md](../../contracts/README.md)의 표에 있어요.
- 점검(`/api/check`)은 AI를 부르지 않아요. 같은 글이면 늘 같은 결과가 나와요.
- 글자 수는 글쓰기 화면, 보기 화면, 글만 붙여넣기 어디서 복사해도 같은 값이 나오게 세요. 줄바꿈과 편집 화면에서 딸려 온 줄은 빼요.
- 기준 숫자가 없으면 지어내지 않고 판단 보류예요. 제목이나 사진 수를 모를 때도 같아요.
- 원칙 점검(p1~p11)은 가이드와 따로, 네이버와 공정위가 불리하다고 밝힌 패턴을 봐요. 협찬 표시 자리, 모호한 대가성 표현 같은 것이에요.
- 숫자를 우리가 정한 원칙 점검은 기준을 넘어도 "빠짐"이 아니라 "직접 볼 것"이에요. 처음에는 빠짐으로 냈어요. 바깥 링크 기준에 검수를 통과한 글이 걸린 뒤 직접 볼 것으로 바꿨고, 나머지 우리 기준도 같은 원칙으로 맞췄어요. 설명에는 "우리 기준"이라고 적어요.
- 사고 나서 돌려받는 캠페인의 글에 직접 샀다는 말이 있으면 "직접 볼 것"으로 알려요. 공정위는 돌려받는 글도 협찬 표시를 하라고 안내해요. 직접 샀다는 말을 짚는 것은 우리 기준이에요 (2026-12-04).
- 문구 목록(대가성 표현, 모호한 표현 등)은 `be/phrases.py` 한 곳에 모았어요.

## 완료 기준

- `python -m be contracts/conditions.example.json contracts/check-request.example.json`을 돌리면 지킴 1, 빠짐 4, 판단 보류 3인 결과가 나와요 (2026-12-03 확인).
- `python -m unittest be.test_engine be.test_server`가 통과해요 (161개, 33개).

## 관련 자료

- 코드: `be/engine.py`, `be/phrases.py`, `be/server.py`의 `/api/check`, `be/events.py`
- 처음 판: `be/counter.py`, `be/run_check.py`, `be/tests/` ([#14](https://github.com/prompatch-team/prompatch-check/pull/14). 지금도 따로 돌아요: `python -m unittest discover -s be/tests`, 9개)
- 형식: `contracts/check-request.schema.json`, `contracts/check-result.schema.json`
- 테스트: `be/test_engine.py`, `be/test_server.py`, `be/test_security.py`
- 이슈: [#7](https://github.com/prompatch-team/prompatch-check/issues/7), [#8](https://github.com/prompatch-team/prompatch-check/issues/8), [#12](https://github.com/prompatch-team/prompatch-check/issues/12), [#13](https://github.com/prompatch-team/prompatch-check/issues/13), [#21](https://github.com/prompatch-team/prompatch-check/issues/21), [#45](https://github.com/prompatch-team/prompatch-check/issues/45), [#46](https://github.com/prompatch-team/prompatch-check/issues/46), [#124](https://github.com/prompatch-team/prompatch-check/issues/124)
- PR: [#14](https://github.com/prompatch-team/prompatch-check/pull/14), [#22](https://github.com/prompatch-team/prompatch-check/pull/22), [#33](https://github.com/prompatch-team/prompatch-check/pull/33), [#34](https://github.com/prompatch-team/prompatch-check/pull/34), [#47](https://github.com/prompatch-team/prompatch-check/pull/47), [#74](https://github.com/prompatch-team/prompatch-check/pull/74), [#77](https://github.com/prompatch-team/prompatch-check/pull/77), [#87](https://github.com/prompatch-team/prompatch-check/pull/87), [#89](https://github.com/prompatch-team/prompatch-check/pull/89), [#90](https://github.com/prompatch-team/prompatch-check/pull/90), [#91](https://github.com/prompatch-team/prompatch-check/pull/91), [#122](https://github.com/prompatch-team/prompatch-check/pull/122), [#144](https://github.com/prompatch-team/prompatch-check/pull/144)
