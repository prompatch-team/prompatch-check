# PromPatch 점검: 한눈에 보기

체험단 블로거가 원고를 내기 전에, 광고주 가이드의 조건을 지켰는지 조건별 숫자와 원문 위치로 보여 주는 웹서비스예요. 이 문서는 처음 보는 사람이 3분 안에 무엇을 왜 이렇게 만들었는지 알 수 있게 쓴 한 장이에요.

- 기능마다 자세한 내용: [기능 목록](features/README.md)
- 같이 개발할 사람: [동료용 안내](team-guide.md)

## 어떤 문제를 누구를 위해 푸나

체험단 가이드는 길고, 조건이 여러 칸에 흩어져 있어요. 키워드 횟수, 글자 수, 사진 장수, 꼭 넣을 문구와 그 자리, 쓰면 안 되는 말 같은 것들이에요. 블로거는 글을 다 쓴 뒤 이걸 손으로 세고, 하나라도 빠지면 수정 요청을 받아요.

PromPatch는 그 확인을 대신해요. 가이드와 원고를 붙여 넣으면 빠진 조건과 그 자리를 알려 줘요. 글을 대신 고쳐 주지는 않아요. 고치는 일은 블로거가 해요.

## 핵심 기능과 사용 흐름

1. 붙여넣기: 가이드와 원고를 두 칸에 붙여 넣어요. 원고를 서식째 붙여 넣으면 사진·동영상·지도 수도 읽어요.
2. 점검: 코드가 가이드의 고정 칸에서 읽은 조건으로 먼저 결과를 보여 주고, 나머지 문장에서 AI가 뽑은 조건이 도착하면 이어 붙여요.
3. 고치기: 결과는 고칠 것, 직접 볼 것, 잘 지킨 것으로 나뉘어요. 고칠 곳은 원고 위에 표시돼요. 고친 뒤 다시 점검해요.

[예시] 가이드에 "키워드 ○○ 5회 이상"이 있고 원고에 3번 나오면, 결과에 "○○를 2번 더 넣어 주세요 (지금 3번 · 가이드 5번 이상)"와 키워드가 나온 자리 3곳이 보여요.

같은 점검을 네이버 글쓰기 화면 옆에서 하는 크롬 확장(시험용)과, 가이드에 맞춘 초안을 만들어 주는 기능도 main에 있어요. 초안의 경험 문장은 블로거가 고쳐 쓸 `[예시]`로만 나와요.

## 구조

```mermaid
flowchart LR
  U["블로거"] -->|"가이드, 원고 붙여넣기"| FE["화면: fe/, extension/"]
  FE -->|"가이드"| BE["서버: be/"]
  BE -->|"가이드 원문"| AI["조건 뽑기: ai/"]
  AI -->|"연결 1: 조건 목록"| BE
  AI -->|"고정 칸을 가린 사본"| LLM["AI API"]
  FE -->|"연결 2: 점검 요청"| BE
  BE -->|"연결 2: 점검 결과"| FE
  BE --- ENG["규칙 엔진: 세기와 판정은 코드"]
```

- 영역 사이에는 `contracts/`의 JSON 형식으로만 주고받아요. 스키마와 예시 파일이 있고 `python contracts/validate.py`로 확인해요.
- 연결은 다섯이에요: 조건 목록, 점검 요청·결과, 사진 확인, 초안, 추천 제목. 표는 [contracts/README.md](../contracts/README.md)에 있어요.
- 화면은 프레임워크 없이 HTML·CSS·자바스크립트, 서버는 파이썬(FastAPI)이에요.

## 중요한 결정과 이유

| 결정 | 이유 |
| --- | --- |
| AI는 가이드에서 조건만 뽑고, 셀 수 있는 조건은 코드가 판정해요 | 횟수와 글자 수는 맞고 틀림이 분명해요. 같은 글이면 늘 같은 결과가 나와야 하고, AI 키 없이도 테스트할 수 있어야 해요 |
| AI가 낸 것은 코드가 검사하고, 통과한 것만 보여 줘요. AI의 판단만으로는 "지킴"이나 "빠짐"을 만들지 않아요 | AI는 가이드에 없는 조건을 만들 수 있어요. 조건마다 인용 문장이 가이드 원문에 그대로 있는지 코드가 확인하고, 없으면 버려요. 셀 수 없는 조건과 사진 확인은 늘 판단 보류(`hold`)로 두고 "AI 참고"로만 보여 줘요. 틀린 단정이 빠진 안내보다 해로워요 |
| 글은 붙여 넣은 것, 또는 확장에서 블로거가 단추를 누른 그때 편집 중인 본인 글만 받아요 | 서버는 네이버와 체험단 사이트에 접속하지 않아요. 주소 입력칸이 없고, 붙여 넣은 서식 속 사진도 불러오지 않아요 |
| 가이드는 블로거 기기 안에만 두고, 서버는 받은 글을 저장하지 않아요 | 원고와 가이드는 블로거와 광고주의 것이에요. 서버 기록에는 숫자와 정해진 코드만 남겨요 |
| 초안의 경험 문장은 코드가 `[예시]`로 표시해요 | 겪지 않은 일을 겪은 것처럼 쓴 글이 그대로 올라가면 안 돼요. `[예시]`가 남아 있으면 점검에서 "고칠 것"으로 알려요 |

결정이 하나 더 있어요. AI 초안이 가이드와 메모에 없는 지역 이름을 지어내면 코드가 빈칸(○○)으로 바꾸는 것이에요. 틀린 지역 이름은 바로 거짓 정보가 되기 때문이에요. 코드는 PR [#102](https://github.com/prompatch-team/prompatch-check/pull/102)로 main에 들어갔어요.

## 팀 역할

- kartee-dev (팀장): 기획 전체와 핵심 흐름 구현, 결정과 리뷰. 맡은 영역은 기준(정답지 `criteria/`), 크롬 확장, 연결 ③④⑤예요.
- hoon5198 (AI `ai/`, 연결 ① owner): 조건 뽑기를 고쳤어요. 가이드에서 인용을 찾는 시간을 줄이고([#52](https://github.com/prompatch-team/prompatch-check/pull/52)), AI 지침을 고치고([#53](https://github.com/prompatch-team/prompatch-check/pull/53)), AI 결과를 거르는 규칙 5개를 넣어([#73](https://github.com/prompatch-team/prompatch-check/pull/73)) 정답지에 없는 조건을 줄였어요.
- donghwan2928-ops (BE·배포 `be/`): 글자 수·키워드·사진 수 세기의 첫 판과 정답지 테스트를 만들고([#14](https://github.com/prompatch-team/prompatch-check/pull/14)), 서버를 배포했어요([#74](https://github.com/prompatch-team/prompatch-check/pull/74)).
- gimg72407-alt (FE `fe/`, 연결 ② owner): 붙여넣기 화면과 결과 화면의 owner예요. 실제 체험단 블로거로서 사용자 쪽 의견과 화면 흐름(질문 흐름, 결과 화면, 용어 풀이 표시)을 맡고, 화면 디자인 이어받기 이슈([#10](https://github.com/prompatch-team/prompatch-check/issues/10))를 맡고 있어요.

**진행 방식.** 짧은 기간 안에 핵심 흐름(붙여넣기 → 조건 뽑기 → 점검 → 결과 화면)을 먼저 완성하라는 멘토링 조언을 따랐어요. 그래서 핵심 흐름은 팀장이 직접 맡아 첫 버전의 대부분을 만들었어요([#22](https://github.com/prompatch-team/prompatch-check/pull/22), [#24](https://github.com/prompatch-team/prompatch-check/pull/24), [#29](https://github.com/prompatch-team/prompatch-check/pull/29). 세기 첫 판은 donghwan2928-ops의 [#14](https://github.com/prompatch-team/prompatch-check/pull/14)). 팀원 작업은 각 영역의 수정과 더하면 좋은 기능으로 받아 붙이기로 했고, 지금까지 합친 팀원 PR은 위에 적은 핵심 흐름의 수정과 배포예요. 기능마다 구분과 첫 버전 PR은 [기능 목록](features/README.md)에 있어요.

**소통 방식.** 결정은 CLAUDE.md의 규칙과 형식 변경 기록에 날짜와 함께 적어 공유했어요. 영역 폴더와 연결 형식마다 owner가 있고, 일은 "다 된 기준"이 적힌 이슈 하나로 시작해요. PR 본문에는 `Closes #이슈번호`를 써요. 팀원이 올린 PR은 kartee-dev가 PR 댓글로 확인하고, 고칠 곳을 주고받은 뒤 합쳤어요 ([#14](https://github.com/prompatch-team/prompatch-check/pull/14), [#52](https://github.com/prompatch-team/prompatch-check/pull/52), [#53](https://github.com/prompatch-team/prompatch-check/pull/53), [#73](https://github.com/prompatch-team/prompatch-check/pull/73)). 이제부터 코드 PR은 영역 owner를 리뷰어로 넣고 승인을 받은 뒤 합쳐요.

기획 문서와 결정 기록: [CLAUDE.md](../CLAUDE.md)(규칙과 결정 날짜), [contracts/CHANGELOG.md](../contracts/CHANGELOG.md)(형식을 바꾼 기록), [docs/metrics.md](metrics.md)의 "기준 변경 기록", 제품 이슈는 [prompatch-check의 Issues](https://github.com/prompatch-team/prompatch-check/issues).

## 지금 상태 (2026-12-03, main 기준)

만든 것 (코드와 테스트가 main에 있어요):

- 가이드에서 조건 뽑기, 조건 14가지와 원칙 점검을 코드로 판정하는 엔진, 붙여넣기 화면과 결과 화면
- 셀 수 없는 조건의 AI 참고, 팁과 조언 카드
- 크롬 확장(시험용)과 사진 확인
- 캠페인 보관함·캘린더, 내 말투 카드, AI 말투 초안(없는 지역 이름은 빈칸으로), 추천 제목
- 정답지와 정확도 재기, 커밋 전 대조 도구
- 테스트: `python -m unittest` 670개 통과, 1개 건너뜀 (2026-12-04에 직접 돌린 값)

만드는 중 (열린 이슈나 PR이 있어요. 2026-12-04 기준):

- 초안을 만들기 전에 제품 이름 확인받기: [#142](https://github.com/prompatch-team/prompatch-check/issues/142)
- 동영상 또는 움짤 조건을 움짤 수로 판정하기: [#124](https://github.com/prompatch-team/prompatch-check/issues/124)
- 12/10 실사용자 시험 준비: [#111](https://github.com/prompatch-team/prompatch-check/issues/111), [#112](https://github.com/prompatch-team/prompatch-check/issues/112)
- 가이드 읽기의 알려진 빈틈: [#82](https://github.com/prompatch-team/prompatch-check/issues/82), [#83](https://github.com/prompatch-team/prompatch-check/issues/83), [#84](https://github.com/prompatch-team/prompatch-check/issues/84)
- AI 참고의 이유 문장 말투: [#85](https://github.com/prompatch-team/prompatch-check/issues/85)
- 배포 판 마지막 점검과 발표 전 점검: [#2](https://github.com/prompatch-team/prompatch-check/issues/2), [#55](https://github.com/prompatch-team/prompatch-check/issues/55)

계획 (문서에만 있어요):

- 로그인·계정과 서버 보완 (보류, 이슈 [#56](https://github.com/prompatch-team/prompatch-check/issues/56)~[#58](https://github.com/prompatch-team/prompatch-check/issues/58)): main에 코드가 없어요. [기능 파일](features/account.md)
- 독자 엔진: 가이드에서 읽을 사람과 고를 이유의 가설을 세워 글 모양을 잡아 주는 기능이에요. [기능 파일](features/reader-engine.md)에 큰 흐름만 적었어요.

## 다음 단계

1. 12/9까지 가이드 읽기 고침을 합치고 배포 판을 마지막으로 점검해요 ([#2](https://github.com/prompatch-team/prompatch-check/issues/2)). 결과 숫자는 [docs/metrics.md](metrics.md)에 적어요.
2. 12/10에 실사용자 시험을 해요 ([마일스톤](https://github.com/prompatch-team/prompatch-check/milestone/1)).
3. 그 뒤 시험 결과를 정리하고 발표 전 점검을 해요 ([#55](https://github.com/prompatch-team/prompatch-check/issues/55)).

정확도와 속도를 잰 기록은 [docs/metrics.md](metrics.md)에 있어요. 점검 결과는 참고용이며 노출·법규 준수를 보장하지 않아요.
