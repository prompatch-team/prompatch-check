# 캠페인 보관함과 캘린더

- 상태: 만든 것
- owner(설계·책임): gimg72407-alt (FE)
- 지금까지 구현: 첫 버전: kartee-dev ([#70](https://github.com/prompatch-team/prompatch-check/pull/70))

## 문제와 목표

블로거는 캠페인 여러 개를 같이 진행하고, 캠페인마다 마감일이 달라요. 글을 고칠 때마다 가이드를 다시 찾아 붙여 넣어야 해요. 가이드를 캠페인별로 넣어 두고 마감일을 챙기게 하되, 서버에는 아무것도 저장하지 않는 것이 목표예요.

## 사용자 시나리오

1. 점검한 가이드를 보관함에 넣어요. 캠페인 이름과 마감일이 같이 들어가요.
2. 마감일을 캘린더로 보내요. `.ics` 파일로 받거나 구글 캘린더 추가 링크를 써요.
3. 나중에 보관함에서 캠페인을 열어 가이드를 다시 붙여 넣지 않고 점검해요.
4. 다 끝난 캠페인은 지우기 단추로 지워요. 다른 기기로 옮길 때는 파일로 내보내고 가져와요.

## 설계와 이유

- 가이드는 블로거 기기 안에만 둬요. 웹은 그 브라우저의 저장소, 확장은 확장 저장소예요. 서버에 계정이 없어도 쓸 수 있어요.
- 저장은 `fe/store.js` 한 곳에서만 해요. 어디에 무엇을 두는지 한 파일만 보면 알 수 있게 하려는 것이에요.
- 캠페인은 마감 14일 뒤에 스스로 지워요. 수정 요청이 낸 뒤에 오기 때문에 마감 뒤에도 잠깐 둬요 (14일은 우리 기준).
- 내 글(원고)은 보관함에 넣지 않아요. 지난 결과는 항목별 상태만 둬요.
- 마감일은 가이드의 등록 기간 줄에서 코드가 읽어요. AI를 부르지 않아요.
- 사이트에서는 파일로 내보내기·가져오기와 "이 브라우저에서 모두 지우기"를 가려요 (2026-12-04). 코드는 그대로 두고, 캠페인은 하나씩 지울 수 있어요.

## 완료 기준

- 웹에서 가이드를 보관함에 넣고 새로 고쳐도 남아 있고, 캠페인의 "지우기"를 누르면 사라져요.
- 마감일이 있는 캠페인에서 `.ics` 파일을 내려받을 수 있어요.
- `python -m unittest fe.test_fe`의 `DeviceStorage`, `Deadline` 묶음이 통과해요.

## 관련 자료

- 코드: `fe/store.js`, `fe/vault.js`, `fe/calendar.js`
- 테스트: `fe/test_fe.py`의 `DeviceStorage`, `Deadline`, `WebShell`
- PR: [#70](https://github.com/prompatch-team/prompatch-check/pull/70), [#93](https://github.com/prompatch-team/prompatch-check/pull/93), [#95](https://github.com/prompatch-team/prompatch-check/pull/95)
- 참고: 처음 판([#60](https://github.com/prompatch-team/prompatch-check/pull/60))은 합치지 않고 닫았고, 보관함·캘린더만 다시 묶어 [#70](https://github.com/prompatch-team/prompatch-check/pull/70)으로 합쳤어요.
