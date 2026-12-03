# 셀 수 없는 조건의 AI 참고

- 상태: 만든 것
- owner(설계·책임): hoon5198 (AI)
- 지금까지 구현: 첫 버전: kartee-dev ([#24](https://github.com/prompatch-team/prompatch-check/pull/24)) / 이어받은 수정: hoon5198 ([#52](https://github.com/prompatch-team/prompatch-check/pull/52), [#73](https://github.com/prompatch-team/prompatch-check/pull/73))

## 문제와 목표

"다른 브랜드와 비교하지 않기" 같은 조건은 코드로 셀 수 없어요. 이런 조건은 기본으로 "직접 확인해 주세요"로 남기고, 블로거가 원하면 AI가 어떻게 봤는지를 참고로 붙여 주는 것이 목표예요.

## 사용자 시나리오

1. "점검하기" 옆의 "AI로 확인하기"는 기본으로 꺼져 있어요. 켜면 내 글이 AI 서비스로 간다는 안내가 보여요.
2. 켜고 점검하면 셀 수 없는 조건이 "직접 볼 것"에 나오고, 설명이 "AI 참고: 지킨 것 같아요" 또는 "AI 참고: 빠진 것 같아요"로 시작해요.
3. 근거가 된 문장의 자리가 원고 위에 표시돼요. 블로거가 보고 판단해요.

## 설계와 이유

- AI의 답만으로 지킴이나 빠짐을 만들지 않아요. 상태는 늘 판단 보류(`hold`)이고 "고칠 것" 개수에 넣지 않아요. 처음에는 AI 답으로 상태를 정했는데, 틀린 단정이 그대로 결과가 되는 것이 문제라서 바꿨어요.
- AI가 댄 근거 문장이 원고에 실제로 있는지 코드가 확인해요. 못 찾으면 AI가 본 쪽을 붙이지 않고 "직접 확인해 주세요"로 둬요.
- 사진을 봐야 아는 조건은 글 AI에 묻지 않아요. [사진 확인](photo-check.md)에서만 봐요.
- 서버 기록에는 AI가 어느 쪽으로 봤는지 숫자만 남겨요. 글은 남기지 않아요.

## 완료 기준

- AI 확인을 끄고 점검하면 셀 수 없는 조건이 "이 조건은 직접 확인해 주세요"로 나와요.
- 켜고 점검하면 같은 조건의 설명이 "AI 참고:"로 시작하고 상태는 그대로 직접 볼 것이에요.
- `python -m unittest ai.test_judge`가 통과해요 (2026-12-03: 12개).

## 관련 자료

- 코드: `ai/judge.py`, `be/server.py`의 `/api/judge`
- 테스트: `ai/test_judge.py`, `be/test_server.py`, `fe/test_fe.py`의 `AiReference`
- PR: [#37](https://github.com/prompatch-team/prompatch-check/pull/37), [#79](https://github.com/prompatch-team/prompatch-check/pull/79), [#86](https://github.com/prompatch-team/prompatch-check/pull/86)
- 열린 이슈: 이유 문장이 반말로 나옴 [#85](https://github.com/prompatch-team/prompatch-check/issues/85)
