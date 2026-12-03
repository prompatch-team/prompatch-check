# ai: 가이드에서 조건 뽑기 (훈)

광고주 가이드 원문을 받아 `contracts/conditions.schema.json`(0.4) 형식의 조건 목록을 내보내요.

- **입력**: 가이드 원문 문자열 (예시: `samples/guide-sample.md`)
- **출력**: 조건 목록 JSON (예시: `contracts/conditions.example.json`)과 버린 목록
- **연결 ①** owner예요. 서버(`be/server.py`)는 `ai/`가 있으면 이 코드를 함수로 불러요 (`/api/extract`, `/api/judge`).

## 실행

1. 설치: `pip install -r ai/requirements.txt` / 테스트 (API 안 부름, 가짜 AI 응답): 저장소 맨 위에서 `python -m unittest` (모든 영역 테스트를 한 번에 돌려요)
2. 예시 가이드로 단독 실행 (`.env`의 `ANTHROPIC_API_KEY`, AI 1번): `python -m ai samples/guide-sample.md --call --compare contracts/conditions.example.json`
3. 서버에 붙여 쓰기: `python -m uvicorn be.server:app --port 8000` (키 없이 돌리려면 `.env`에 `PROMPATCH_AI_MODE=recorded`)

## 하는 일

| 파일 | 하는 일 |
| --- | --- |
| `extract.py` | 가이드 → 조건 목록. 플랫폼 A·플랫폼 B·플랫폼 D의 고정 칸은 코드가 먼저 읽고(`source: "rule"`), AI에는 그 칸을 가린 사본만 보내요 |
| `prompt.py` | AI 지침과 응답 형식(JSON 스키마) |
| `judge.py` | 셀 수 없는 조건 판단. 화면 설정에서 켰을 때만 불러요. 근거 문장이 원고에 없으면 판단 보류로 바꿔요 |
| `photos.py` | 사진 확인 (2026-12-01). 확장이 찍어 보낸 사진에서 번호, 읽은 글자, 또렷한지만 받아요. 화면에서 "AI로 확인하기"를 켰을 때만 불러요. 보낸 번호와 물은 항목만 받고, 사진과 읽은 글자는 남기지 않아요 |
| `draft.py`, `draft_eval.py` | AI 말투 초안 (2026-12-01에 되살림, 2026-12-02 메모 없이). 가이드 항목과 말투 카드(적었으면 경험 메모)로 초안을 받고, 경험·느낌·평가 문장은 코드가 `[예시]`로 표시해요 (가이드 안내 문장, 말투 카드의 인사·마무리, 메모와 맞는 문장만 빼고). 대가를 받지 않았다는 말은 빼고, 제목 속 같은 낱말 반복은 "더 다듬기"에 넣어요. 효능을 단정하는 문장은 코드가 빼요. 2026-12-02 저녁(훈님 확인): 키워드가 많다는 "더 다듬기"는 가이드 횟수의 2배를 넘을 때만(점검 p3와 같은 배수, 가이드 협찬 문구 안의 키워드는 안 세요), 가이드 협찬 문구가 분명하면 그 한 줄만('체험단'만이면 고정 문구 한 줄 더), 키워드 예시는 옆 예시 문단에 이어 붙이고 말투 카드 문장 끝을 따라요, 마침표·본문 이모지 습관은 코드가 맞추고, 경험·평가가 없는 소제목과 제목은 `[예시]` 없이요. `draft_eval.py`는 표시 없이 나온 경험 문장과 효능 문장을 세요. 기본 모델은 `PROMPATCH_DRAFT_MODEL`(비우면 Sonnet 5.5, 거절하면 Haiku 5.5로 한 번 더) |
| `client.py` | AI API를 부르는 유일한 곳. 시간 제한, 1번 다시 시도, 실패 이유 코드, 토큰으로 계산한 비용 |
| `compare.py`, `__main__.py` | 개발용 명령. 결과는 `ai/cache/`에 저장해서 같은 가이드면 다시 부르지 않아요 (`ai/.gitignore`로 올리지 않아요) |
| `IO.md` | 주고받는 값과 누가 쓰는지 |
| `eval.py` | 실제 가이드로 정확도 재기 (아래) |

## 정확도 재기 (`python -m ai.eval`)

실제 가이드·정답지·저장된 응답은 `.env`의 `PROMPATCH_PRIVATE_DATA` 폴더에서만 읽고, 화면에는 숫자만 써요. 폴더가 없으면 "비공개 자료가 없어요"라고 알려 주고 끝나요. 실제 자료는 카티에게 받아요.

- `python -m ai.eval`: 저장된 응답을 지금 코드로 다시 채점해요. AI를 부르지 않아요.
- `python -m ai.eval --max-calls 12 --repeat 2`: 가이드마다 2번씩 실제로 불러 채점해요. 상한은 코드가 세고(최대 60번), 응답은 그 폴더의 `results/`에만 저장해요.

```
PROMPATCH_PRIVATE_DATA/
  guides/<이름>.txt                  실제 가이드 원문
  answer-keys/scoring.json           채점표 (가이드마다 file, form, items. 같은 양식의 공통 항목은 template_items)
  responses/<묶음>/<가이드>-<번>.json  저장된 AI 응답 ({"response": ...})
  results/                           --max-calls로 부른 응답이 쌓이는 곳
```

## 코드가 확인하는 것 (AI 결과를 그대로 믿지 않아요)

- 조건마다 인용(`guide_quote`)이 가이드 원문에 그대로 있어야 해요. 없으면 버리고, 버린 이유를 버린 목록에 코드로 남겨요.
- 키워드·금지어·문구·주소도 가이드 원문에 있어야 해요. 기준 숫자를 인용에서 확인하지 못하면 `needs_review`를 붙여요.
- 셀 수 있는 조건이 이미 나온 가이드 줄에서 AI가 덧붙인 셀 수 없는 조건은 버려요 (저장된 응답 48개로 쟀을 때 잃은 정답지 항목 0개).
- 셀 수 있는 것도 개수는 세지 않아요. 기준값만 뽑고 세는 건 BE가 해요.

## 여기에 적어 주세요

- 쓰는 언어와 라이브러리: 파이썬 3, `anthropic` SDK. 형식 확인 시험에만 `jsonschema` (없으면 그 시험만 건너뛰어요).
- 쓰는 모델과 프롬프트 위치: 기본 `claude-haiku-5-5`, `.env`의 `PROMPATCH_MODEL`로 바꿔요. 생각(thinking)은 끄고 effort는 medium. 프롬프트는 `prompt.py`.
- 정확도: 실제 가이드 6개를 같은 설정으로 여러 번 부른 평균 약 90% (한 번마다 89~92%, 원문은 저장소 밖). 한 번 부르는 데 약 1.1원 (토큰으로 계산).
