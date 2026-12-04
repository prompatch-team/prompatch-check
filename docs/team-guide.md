# 동료용 안내: 30분 안에 시작하기

처음 들어온 사람이 자기 영역에서 첫 이슈를 시작할 때까지 필요한 것만 모았어요. 규칙은 새로 만들지 않고 [CLAUDE.md](../CLAUDE.md)와 [README.md](../README.md)에 있는 것을 가리켜요. 두 문서와 다르면 그 문서가 맞아요.

## 읽는 순서

1. [README.md](../README.md): 무엇을 만드는지, 폴더와 담당 (5분)
2. [CLAUDE.md](../CLAUDE.md): 영역 경계, 제품 규칙, 공개 저장소 규칙 (10분)
3. [contracts/README.md](../contracts/README.md): 영역 사이에 주고받는 JSON 형식. 내 영역이 보내고 받는 연결만 먼저 봐요 (5분)
4. 내 영역 폴더의 `README.md`와 `CLAUDE.md`: 실행 방법, 파일마다 하는 일 (5분)
5. [기능 목록](features/README.md): 내 이슈가 어느 기능인지, 지금 상태가 어떤지 (5분)

화면 글자나 서버가 돌려주는 설명을 고칠 때는 [plain-words.md](plain-words.md)의 용어 표를 먼저 봐요.

## 폴더 구조

| 폴더 | 하는 일 | owner |
| --- | --- | --- |
| `ai/` | 가이드 원문 → 조건 목록, 셀 수 없는 조건 판단, 사진 확인, 초안 | hoon5198 |
| `be/` | 조건 + 원고 → 점검 결과, 서버, 배포 | donghwan2928-ops |
| `fe/` | 붙여넣기 화면, 결과 화면, 기기 안 저장 | gimg72407-alt |
| `extension/` | 크롬 확장(시험용). 화면은 `fe/`의 파일을 그대로 써요 | kartee-dev |
| `criteria/` | 정답지와 비교 기록 | kartee-dev |
| `contracts/` | 연결 형식: 스키마, 예시, 바뀐 기록 | 연결마다 owner (아래) |
| `samples/` | 지어낸 예시 가이드·원고·그림 | 전원 |
| `tools/` | 커밋 전 대조 | 전원 |
| `docs/` | 지표 기록, 용어 표, 확장 설치 안내, 이 문서들 | 전원 |

## 실행과 테스트

설치 줄은 영역 README에 있는 그대로예요. 그 아래 명령은 2026-12-03에 main(ddd4a9e)에서 직접 돌려 확인했어요. 파이썬 3.14, AI 키 없이 돌렸어요.

```bash
pip install -r be/requirements.txt -r ai/requirements.txt

python -m unittest                  # 모든 영역 테스트. 608개 통과, 1개 건너뜀
python contracts/validate.py        # 형식 예시 16개가 스키마에 맞는지
python -m be contracts/conditions.example.json contracts/check-request.example.json   # 엔진만 한 번
```

서버와 화면:

```bash
# .env에 PROMPATCH_AI_MODE=recorded를 적으면 AI 키 없이 저장된 예시 응답으로 돌아요
python -m uvicorn be.server:app --port 8000     # http://127.0.0.1:8000
```

- 서버 없이 화면만 보려면 크롬에서 `fe/index.html`을 열어요. 지어낸 예시로 도는 예시 모드예요 ([fe/README.md](../fe/README.md)).
- 화면과 확장 테스트는 크롬 계열 브라우저가 있을 때만 브라우저 시험까지 돌아요. 없으면 건너뛰어요.
- 자동 테스트는 AI API를 부르지 않아요. 실제 AI로 확인하는 방법은 [ai/README.md](../ai/README.md)에 있어요.
- 확장 만들기는 `python extension/make.py`예요 ([extension/README.md](../extension/README.md)).

## 연결 형식

파일은 모두 `contracts/`에 있어요. 종류마다 `*.schema.json`과 `*.example.json`이 짝이에요.

| 연결 | 누가 → 누구 | 파일 이름 앞머리 | owner |
| --- | --- | --- | --- |
| ① 조건 목록 | AI → BE | `conditions` | hoon5198 |
| ② 점검 요청·결과 | FE ↔ BE | `check-request`, `check-result` | gimg72407-alt |
| ③ 사진 확인 요청·결과 | 확장 ↔ BE | `photo-request`, `photo-result` | kartee-dev |
| ④ 초안 요청·결과 | FE ↔ BE | `draft-request`, `draft-result` | kartee-dev |
| ⑤ 제목 요청·결과 | FE ↔ BE | `title-request`, `title-result` | kartee-dev |

- 형식은 owner만 고쳐요. 불편하면 고치지 말고 owner에게 제안해요.
- 형식을 바꿀 때는 스키마·예시·`version`을 함께 고치고 `contracts/CHANGELOG.md`에 한 줄 적어요.
- 내가 내보내는 JSON은 `python contracts/validate.py <종류> <파일>`로 확인해요.
- 앞 영역이 아직 없으면 `contracts/*.example.json`을 대신 써요.

## 브랜치, 이슈, PR

CLAUDE.md에 있는 규칙이에요.

- 작업은 내 영역 폴더 안에서만 해요. 다른 영역 폴더는 읽기만 해요.
- 이슈의 "다 된 기준"을 끝내는 데 필요한 만큼만 만들어요.
- 커밋 메시지와 PR은 한국어로 쓰고, PR 본문에 `Closes #이슈번호`를 넣어요.
- 내 영역에서 정한 기술과 실행 방법은 그 폴더 README에 적어요.
- API 키, 토큰, 웹훅 주소는 코드와 커밋에 넣지 않아요. `.env`에서 읽고, 새 변수는 `.env.example`에 이름만 더해요.
- 실제 가이드·원고, 블로그 주소, 사람 이름을 파일에 넣지 않아요. 테스트에는 `samples/`만 써요.

CLAUDE.md 밖에 있는 것은 그 자리에서 봐요.

- 브랜치 이름과 처음 시작하는 명령, 누가 보고 합치는지: [README.md](../README.md)의 "처음 시작하기"
- 이슈와 PR의 틀: 조직 저장소 [prompatch-team/.github](https://github.com/prompatch-team/.github)의 것을 써요 (이슈 틀은 기능·작업·버그·공통)
- 커밋 전에 실제 글이 섞였는지 대조하는 도구: [tools/README.md](../tools/README.md)

## 제품 규칙에서 자주 걸리는 것

전체는 CLAUDE.md에 있어요. 어느 영역에나 걸리는 것만 골랐어요.

- 셀 수 있는 것은 코드로 세요. AI에 세게 하지 않아요.
- 상태 값은 `kept`, `missing`, `hold` 셋뿐이에요. 애매하면 `hold`로 두고 이유를 `note`에 적어요.
- 가이드에 없는 조건을 만들지 않아요. 가이드 항목과 우리 기준이 부딪히면 가이드가 먼저예요.
- 위치(`start`, `end`)는 원문 문자열의 글자 위치이고 `end`는 포함하지 않아요.
- 법규 준수를 보증하는 문구를 쓰지 않아요.

## 첫 이슈 찾기

[기능 목록](features/README.md)에서 내 영역의 "만드는 중" 줄을 봐요. 기능 파일 아래에 열린 이슈가 있어요. 시작하는 명령은 README의 "처음 시작하기"에 있어요.
