# 로그인·계정과 서버 보완

- 상태: 계획 (보류, 이슈 [#56](https://github.com/prompatch-team/prompatch-check/issues/56)~[#58](https://github.com/prompatch-team/prompatch-check/issues/58)). main에는 코드가 없어요
- owner(설계·책임): donghwan2928-ops (서버·배포), gimg72407-alt (화면)
- 지금까지 구현: 없음 (main에 코드가 없어요)

## 문제와 목표

지금은 로그인이 없어요. AI를 부르는 기능의 사용량은 IP 한도로만 막고, 가이드는 블로거 기기 안에만 있어요. 사용 횟수를 기기가 아니라 계정으로 세고, 이름과 이메일은 받지 않는 로그인을 넣는 것이 목표예요 ([#63](https://github.com/prompatch-team/prompatch-check/pull/63)의 설명).

## 사용자 시나리오

계획이에요. main에는 없어요.

1. 블로거가 로그인해요.
2. 서버가 그 계정의 사용량을 세요.

## 설계와 이유

- 로그인·사용량([#63](https://github.com/prompatch-team/prompatch-check/pull/63)), 결제(테스트 모드, [#64](https://github.com/prompatch-team/prompatch-check/pull/64)), 서비스 공지([#67](https://github.com/prompatch-team/prompatch-check/pull/67)), 약관 초안 표시([#69](https://github.com/prompatch-team/prompatch-check/pull/69))는 PR로 올렸다가 합치지 않고 닫았어요. 같은 묶음에 있던 보관함·캘린더와 초안·말투 카드는 따로 다시 올려 합쳤어요([#70](https://github.com/prompatch-team/prompatch-check/pull/70), [#92](https://github.com/prompatch-team/prompatch-check/pull/92)).
- 서버 쪽 남은 일은 이슈에 있어요: 계정 DB와 매일 정리를 배포에 올리기, 요청 한도를 서버 메모리 대신 DB로 옮기기.
- 보류한 이유와 다시 시작할 때는 이 저장소에 적혀 있지 않아요 (확인 필요).

## 완료 기준

[#56](https://github.com/prompatch-team/prompatch-check/issues/56)의 "다 된 기준"을 따라요: 배포한 곳에서 테스트 로그인 뒤 로그인 상태가 확인되고, 매일 정리가 하루 한 번 돌아 숫자만 남겨요.

## 관련 자료

- 코드: main에 없어요
- 열린 이슈 (보류 라벨): [#56](https://github.com/prompatch-team/prompatch-check/issues/56), [#57](https://github.com/prompatch-team/prompatch-check/issues/57), [#58](https://github.com/prompatch-team/prompatch-check/issues/58)
- 합치지 않고 닫은 PR: [#63](https://github.com/prompatch-team/prompatch-check/pull/63), [#64](https://github.com/prompatch-team/prompatch-check/pull/64), [#67](https://github.com/prompatch-team/prompatch-check/pull/67), [#69](https://github.com/prompatch-team/prompatch-check/pull/69)
