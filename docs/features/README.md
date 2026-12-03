# 기능 목록

기능마다 파일 하나가 있고 같은 틀로 썼어요: 문제와 목표, 사용자 시나리오, 설계와 이유, 완료 기준, 관련 자료.

상태는 셋이에요 (2026-12-03, main 기준).

- 만든 것: 코드와 테스트가 main에 있어요.
- 만드는 중: 열린 이슈나 PR이 있어요.
- 계획: 문서에만 있어요.

| 기능 | 구분 | 상태 | owner(설계·책임) | 지금까지 구현 | 기능 파일 | 관련 이슈·PR |
| --- | --- | --- | --- | --- | --- | --- |
| 가이드에서 조건 뽑기 | 핵심 흐름 | 만든 것 | hoon5198 | 첫 버전: kartee-dev ([#24](https://github.com/prompatch-team/prompatch-check/pull/24)) / 이어받은 수정: hoon5198 ([#52](https://github.com/prompatch-team/prompatch-check/pull/52), [#53](https://github.com/prompatch-team/prompatch-check/pull/53), [#73](https://github.com/prompatch-team/prompatch-check/pull/73)) | [guide-extract.md](guide-extract.md) | [#4](https://github.com/prompatch-team/prompatch-check/issues/4), [#23](https://github.com/prompatch-team/prompatch-check/issues/23), [#24](https://github.com/prompatch-team/prompatch-check/pull/24), [#53](https://github.com/prompatch-team/prompatch-check/pull/53), [#73](https://github.com/prompatch-team/prompatch-check/pull/73). 열림 [#82](https://github.com/prompatch-team/prompatch-check/issues/82), [#83](https://github.com/prompatch-team/prompatch-check/issues/83), [#84](https://github.com/prompatch-team/prompatch-check/issues/84) |
| 조건 점검 엔진 (조건 14가지, 원칙 점검) | 핵심 흐름 | 만든 것 | donghwan2928-ops | 첫 버전: donghwan2928-ops ([#14](https://github.com/prompatch-team/prompatch-check/pull/14), 세기 첫 판), kartee-dev ([#22](https://github.com/prompatch-team/prompatch-check/pull/22), 엔진) | [check-engine.md](check-engine.md) | [#7](https://github.com/prompatch-team/prompatch-check/issues/7), [#8](https://github.com/prompatch-team/prompatch-check/issues/8), [#21](https://github.com/prompatch-team/prompatch-check/issues/21), [#14](https://github.com/prompatch-team/prompatch-check/pull/14), [#22](https://github.com/prompatch-team/prompatch-check/pull/22), [#87](https://github.com/prompatch-team/prompatch-check/pull/87) |
| 붙여넣기 화면과 결과 화면 | 핵심 흐름 | 만든 것 | gimg72407-alt | 첫 버전: kartee-dev ([#29](https://github.com/prompatch-team/prompatch-check/pull/29)) | [paste-and-result.md](paste-and-result.md) | [#28](https://github.com/prompatch-team/prompatch-check/issues/28), [#48](https://github.com/prompatch-team/prompatch-check/issues/48), [#29](https://github.com/prompatch-team/prompatch-check/pull/29), [#49](https://github.com/prompatch-team/prompatch-check/pull/49), [#93](https://github.com/prompatch-team/prompatch-check/pull/93), [#99](https://github.com/prompatch-team/prompatch-check/pull/99). 열림 [#10](https://github.com/prompatch-team/prompatch-check/issues/10), [#41](https://github.com/prompatch-team/prompatch-check/issues/41) |
| 셀 수 없는 조건의 AI 참고 | 더하면 좋은 것 | 만든 것 | hoon5198 | 첫 버전: kartee-dev ([#24](https://github.com/prompatch-team/prompatch-check/pull/24)) / 이어받은 수정: hoon5198 ([#52](https://github.com/prompatch-team/prompatch-check/pull/52), [#73](https://github.com/prompatch-team/prompatch-check/pull/73)) | [ai-reference.md](ai-reference.md) | [#37](https://github.com/prompatch-team/prompatch-check/pull/37), [#86](https://github.com/prompatch-team/prompatch-check/pull/86). 열림 [#85](https://github.com/prompatch-team/prompatch-check/issues/85) |
| 팁과 조언 카드 | 더하면 좋은 것 | 만든 것 | donghwan2928-ops | 첫 버전: kartee-dev ([#22](https://github.com/prompatch-team/prompatch-check/pull/22), 조언 카드는 [#99](https://github.com/prompatch-team/prompatch-check/pull/99)) | [tips-and-advice.md](tips-and-advice.md) | [#88](https://github.com/prompatch-team/prompatch-check/pull/88), [#99](https://github.com/prompatch-team/prompatch-check/pull/99) |
| 크롬 확장 (시험용) | 더하면 좋은 것 | 만든 것 | kartee-dev | 첫 버전: kartee-dev ([#51](https://github.com/prompatch-team/prompatch-check/pull/51)) | [chrome-extension.md](chrome-extension.md) | [#50](https://github.com/prompatch-team/prompatch-check/issues/50), [#51](https://github.com/prompatch-team/prompatch-check/pull/51), [#65](https://github.com/prompatch-team/prompatch-check/pull/65), [#81](https://github.com/prompatch-team/prompatch-check/pull/81) |
| 사진 확인 | 더하면 좋은 것 | 만든 것 | kartee-dev | 첫 버전: kartee-dev ([#80](https://github.com/prompatch-team/prompatch-check/pull/80)) | [photo-check.md](photo-check.md) | [#80](https://github.com/prompatch-team/prompatch-check/pull/80), [#86](https://github.com/prompatch-team/prompatch-check/pull/86) |
| 캠페인 보관함과 캘린더 | 더하면 좋은 것 | 만든 것 | gimg72407-alt | 첫 버전: kartee-dev ([#70](https://github.com/prompatch-team/prompatch-check/pull/70)) | [campaign-vault.md](campaign-vault.md) | [#70](https://github.com/prompatch-team/prompatch-check/pull/70) |
| 내 말투 카드 | 더하면 좋은 것 | 만든 것 | gimg72407-alt | 첫 버전: kartee-dev ([#92](https://github.com/prompatch-team/prompatch-check/pull/92)) | [voice-card.md](voice-card.md) | [#92](https://github.com/prompatch-team/prompatch-check/pull/92), [#95](https://github.com/prompatch-team/prompatch-check/pull/95), [#96](https://github.com/prompatch-team/prompatch-check/pull/96) |
| AI 말투 초안과 가이드 뼈대 | 더하면 좋은 것 | 만든 것 | kartee-dev | 첫 버전: kartee-dev ([#92](https://github.com/prompatch-team/prompatch-check/pull/92)) | [draft.md](draft.md) | [#92](https://github.com/prompatch-team/prompatch-check/pull/92), [#94](https://github.com/prompatch-team/prompatch-check/pull/94), [#96](https://github.com/prompatch-team/prompatch-check/pull/96), [#97](https://github.com/prompatch-team/prompatch-check/pull/97), [#99](https://github.com/prompatch-team/prompatch-check/pull/99). 보류 [#59](https://github.com/prompatch-team/prompatch-check/issues/59) |
| 초안·추천 제목의 지역 이름을 빈칸으로 | 더하면 좋은 것 | 만든 것 | kartee-dev | 첫 버전: kartee-dev ([#102](https://github.com/prompatch-team/prompatch-check/pull/102)) | [draft.md](draft.md) | [#101](https://github.com/prompatch-team/prompatch-check/issues/101), [#102](https://github.com/prompatch-team/prompatch-check/pull/102) |
| 추천 제목 | 더하면 좋은 것 | 만든 것 | kartee-dev | 첫 버전: kartee-dev ([#99](https://github.com/prompatch-team/prompatch-check/pull/99)) | [title-suggestion.md](title-suggestion.md) | [#99](https://github.com/prompatch-team/prompatch-check/pull/99) |
| 정답지와 정확도 재기 | 핵심 흐름 | 만든 것 | kartee-dev | 첫 버전: kartee-dev ([#25](https://github.com/prompatch-team/prompatch-check/pull/25)) | [answer-key-and-eval.md](answer-key-and-eval.md) | [#1](https://github.com/prompatch-team/prompatch-check/issues/1), [#27](https://github.com/prompatch-team/prompatch-check/issues/27), [#25](https://github.com/prompatch-team/prompatch-check/pull/25), [#31](https://github.com/prompatch-team/prompatch-check/pull/31) |
| 커밋 전 대조 | 더하면 좋은 것 | 만든 것 | 공용 | 첫 버전: kartee-dev ([#20](https://github.com/prompatch-team/prompatch-check/pull/20)) | [leak-check.md](leak-check.md) | [#19](https://github.com/prompatch-team/prompatch-check/issues/19), [#20](https://github.com/prompatch-team/prompatch-check/pull/20), [#26](https://github.com/prompatch-team/prompatch-check/pull/26), [#98](https://github.com/prompatch-team/prompatch-check/pull/98) |
| 로그인·계정과 서버 보완 | 더하면 좋은 것 | 계획 (보류, 이슈 [#56](https://github.com/prompatch-team/prompatch-check/issues/56)~[#58](https://github.com/prompatch-team/prompatch-check/issues/58)) | donghwan2928-ops, gimg72407-alt | 없음 (main에 코드가 없어요) | [account.md](account.md) | [#56](https://github.com/prompatch-team/prompatch-check/issues/56), [#57](https://github.com/prompatch-team/prompatch-check/issues/57), [#58](https://github.com/prompatch-team/prompatch-check/issues/58) |
| 독자 엔진 | 더하면 좋은 것 | 계획 | kartee-dev | 없음 (main에 코드가 없어요) | [reader-engine.md](reader-engine.md) | [#103](https://github.com/prompatch-team/prompatch-check/issues/103), [#104](https://github.com/prompatch-team/prompatch-check/pull/104) |

"구분"은 기능의 성격으로 나눴어요. 누가 만들었는지와는 상관없어요. 핵심 흐름은 붙여넣기 → 조건 뽑기 → 점검 → 결과 화면의 네 단계와 그 결과를 맞춰 보는 정답지이고, 나머지는 더하면 좋은 것이에요.

"지금까지 구현"은 기능 파일의 코드 경로를 고친 머지된 PR을 기준으로 골랐어요 (2026-12-03, main 0870f96). 첫 버전은 그 기능의 코드를 처음 넣은 PR이고, 이어받은 수정은 그 뒤에 다른 사람이 올린 PR이에요.

## 읽을 때 알아 둘 것

- "owner(설계·책임)"는 [README.md](../../README.md)의 영역 담당과 [contracts/README.md](../../contracts/README.md)의 연결 owner를 따랐어요.
- "만든 것"이어도 열린 이슈가 있으면 표에 "열림"으로 같이 적었어요. 알려진 빈틈이에요.
- 테스트 수는 2026-12-03에 main(0870f96)에서 직접 돌린 값이에요. 전체는 `python -m unittest` 608개 통과, 1개 건너뜀이에요.
- 정확도와 속도를 잰 숫자는 여기에 옮기지 않았어요. [docs/metrics.md](../metrics.md)에 잰 방법과 같이 있어요.
- 예시가 필요한 곳에는 지어낸 예시만 썼어요. 실제 가이드와 글은 이 저장소에 없어요.

## 기능 파일을 새로 쓸 때

기존 파일 하나를 복사해 같은 제목 다섯 개를 채워요. 상태는 위의 셋 중 하나로 적고, 만들지 않은 것은 "계획"이나 "확인 필요"로 적어요.
