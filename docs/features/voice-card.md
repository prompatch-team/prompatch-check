# 내 말투 카드

- 상태: 만든 것 (웹에 붙여 넣어 만들기). 확장에서 발행된 내 글을 읽어 만드는 것은 확인 필요
- owner(설계·책임): gimg72407-alt (FE). 초안에서 쓰는 쪽은 kartee-dev (연결 ④)
- 지금까지 구현: 첫 버전: kartee-dev ([#92](https://github.com/prompatch-team/prompatch-check/pull/92))

## 문제와 목표

AI가 쓴 초안은 블로거의 말투가 아니에요. 블로거가 쓴 글에서 말투만 뽑아 카드로 만들어 두고 초안에 쓰는 것이 목표예요. 글 원문은 기기 밖으로 나가지 않아야 해요.

## 사용자 시나리오

1. "내 말투" 탭에 내가 쓴 글 몇 편을 붙여 넣어요.
2. "내가 쓴 글만 넣었어요"에 표시하고 "말투 카드 만들기"를 눌러요.
3. 카드에 끝맺음, 자주 쓰는 인사와 마무리, 이모지 습관, 문장 길이, 자주 쓰는 표현이 보여요.
4. 카드는 고치거나 지울 수 있어요. 초안을 만들 때 이 카드가 같이 쓰여요.

## 설계와 이유

- 말투는 셀 수 있어요. 어미, 문장 길이, 이모지 수 같은 것이라 AI 없이 기기 안의 코드로 만들어요.
- 붙여 넣은 글 원문은 서버와 AI로 보내지 않고, 카드를 만든 뒤 버려요.
- 카드에는 숫자와 짧은 조각만 들어가요. 제목 습관과 태그 습관은 숫자와 종류만 모으고 글자는 남기지 않아요.
- "내가 쓴 글만 넣었어요"에 표시해야 받아요. 남의 글로 말투를 만들지 않게 하려는 것이에요.
- 카드는 보관함과 같은 곳(`fe/store.js`)에 두고, 내보내기와 모두 지우기에 같이 들어가요 (사이트에서는 둘 다 가려서 카드의 "지우기"로 지워요. 2026-12-04).

## 완료 기준

- `samples/voice/`의 지어낸 글 세 편을 붙여 넣으면 그 묶음의 말투(끝맺음, 이모지 습관 등)가 카드에 나와요.
- 표시를 하지 않으면 카드를 만들지 않아요.
- `python -m unittest fe.test_fe`의 `Voice`, `TitleHabitCard`, `TagHabitCard` 묶음이 통과해요.

## 관련 자료

- 코드: `fe/style.js`, `fe/voice.js`
- 예시: `samples/voice/` (전부 지어낸 글)
- 테스트: `fe/test_fe.py`의 `Voice`, `TitleHabitCard`, `TagHabitCard`, `VoiceAndDraftOnTheScreen`
- PR: [#92](https://github.com/prompatch-team/prompatch-check/pull/92), [#95](https://github.com/prompatch-team/prompatch-check/pull/95), [#96](https://github.com/prompatch-team/prompatch-check/pull/96)
- 확인 필요: 확장에서 본인 블로그의 글 화면을 읽어 카드를 만드는 길은 코드에 있지만, extension/README.md에 "진짜 화면에서 눌러 봐야 해요"라고 적혀 있어요.
