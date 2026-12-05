# 독자 엔진

- 상태: 계획. 코드와 형식 파일이 없어요. 만들 때 따를 규칙은 PR [#104](https://github.com/prompatch-team/prompatch-check/pull/104)에 있어요
- owner(설계·책임): kartee-dev
- 지금까지 구현: 없음 (main에 코드가 없어요)

## 문제와 목표

지금 초안과 조언은 가이드 조건을 채우는 데 맞춰져 있어요. 그 글을 누가 읽고 왜 고를지는 다루지 않아요. 가이드에서 "읽을 사람"과 "고를 이유"의 가설을 세우고, 그 가설로 글 모양과 제목, 미리보기까지 잡아 주는 것이 목표예요.

## 사용자 시나리오

계획이에요. 큰 흐름만 적어요.

1. 블로거가 가이드를 붙여 넣어요.
2. 가이드 읽기가 끝나면 가설 문장이 나와요: 이 글을 읽을 사람과 그 사람이 고를 이유예요.
3. 가설에 맞춘 글 모양이 나와요.
4. 제목과 미리보기를 가설에 맞춰 잡아요.
5. 초안과 점검으로 이어져요.

## 설계와 이유

만들 때 따를 선은 정했고, PR [#104](https://github.com/prompatch-team/prompatch-check/pull/104)가 그 선을 CLAUDE.md에 옮겨요. 여기에는 옮겨 적지 않아요. 다른 기능과 같은 원칙이에요: AI가 낸 것은 참고로만 보여 주고, 가이드에 없는 사실은 지어내지 않아요.

## 완료 기준

아직 정하지 않았어요. 구현 이슈를 만들 때 데모로 확인할 수 있는 문장으로 적어요.

## 기기 저장과 추천 제목 (2026-12-04, #162)

- 받은 추천은 보관함 캠페인과 같이 기기 안에 둬요. 다시 연 캠페인은 AI를 다시 부르지 않고 둔 카드를 보여 줘요.
- 가이드를 고치면 새 캠페인이라 다시 받아요. 자동 지우기, 지우기 버튼, 파일 내보내기·가져오기를 캠페인과 같이 따라요.
- 추천 제목 요청에도 초안과 같은 모양으로 실어요. 제목에는 읽을 사람, 상황, 고를 이유만 써요.
- 카드는 읽을 사람과 고를 이유 두 줄만 먼저 보여요. 화면 말은 `docs/plain-words.md`의 "글 방향 추천 문구" 표를 따라요.
- 스위치가 꺼져 있으면 화면, 요청, 저장이 전과 같아요.

## 파일 구조 (2026-12-05)

독자 엔진 코드를 단계마다 폴더로 나눴어요. 하는 일은 나누기 전과 같아요.

- `ai/reader.py`: 겉 엔진과 공통 검사예요. 지시를 이어 붙이고, AI를 부르고, 결과를 묶어요. 서버는 여기만 불러요.
- `ai/promreader.py`, `ai/promreader_names.py`: PromReader(독자 유형)와 글 꼴이에요.
- `ai/subengines/icp/`: 읽을 사람 (단계 코드 `who`)
- `ai/subengines/usp/`: 고를 이유 (`why`)
- `ai/subengines/path/`: 들어오는 길 (`path`). AI 없이 코드만이에요.
- `ai/subengines/click/`: 제목·미리보기 첫 두 줄·대표 사진 (`click`)
- `ai/subengines/order/`: 끝까지 읽기·글 구성 (`order`)
- 폴더마다 `prompt.py`(AI에 주는 지시 조각), `checks.py`(코드 검사와 결과 조각), 테스트, `eval/`(평가 묶음 자리), `README.md`가 있어요. 담당은 `.github/CODEOWNERS`에 있어요.
- 재기: `python -m ai.subengines <이름>`. AI를 부르지 않고 `samples/reader/`의 지어낸 가이드와 저장한 AI 답으로 돌려요.

## 관련 자료

- 코드, 테스트, 형식 파일: 없어요
- 이슈: [#103](https://github.com/prompatch-team/prompatch-check/issues/103)
- PR: [#104](https://github.com/prompatch-team/prompatch-check/pull/104) (CLAUDE.md와 README에 규칙을 옮기는 PR이에요)
