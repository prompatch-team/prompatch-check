# usp: 고를 이유 (담당 hoon5198)

- 하는 일: 이 가게·제품을 고를 이유를 셋까지 세워요. 가이드 문장을 댄 이유는 가이드에 있는지 코드가 확인하고, 없으면 추정으로 둬요.
- 고쳐도 되는 파일: 이 폴더의 `prompt.py`(AI에 주는 지시 조각과 답 형식), `checks.py`(코드 검사와 결과 조각), `test_usp.py`, `eval/`. `ai/reader.py`와 다른 폴더는 공통 담당(kartee-dev)과 먼저 얘기해요.
- 단계 코드: `why` (12/10 단계별 확인 시험 기록의 단계와 같아요)
- 재기: `python -m ai.subengines usp` (AI를 부르지 않아요. 저장한 AI 답을 다시 넣어요)
- 테스트: `python -m unittest ai.subengines.usp.test_usp` 또는 저장소 맨 위에서 `python -m unittest`. 커밋 전 확인(훅)은 아직 이 폴더의 테스트를 돌리지 않아서 직접 돌려요
- 지시(`prompt.py`)를 고치면 저장한 답은 옛 지시로 받은 것이에요. 새 답을 받으려면 AI를 불러야 해서 먼저 물어요.
