# click: 제목·미리보기 첫 두 줄·대표 사진 (담당 kartee-dev)

- 하는 일: 추천 제목, 미리보기 첫 두 줄(협찬 줄은 코드가 넣어요), 대표 사진 장면을 만들어요. 가이드가 정한 자리는 잠가요.
- 고쳐도 되는 파일: 이 폴더의 `prompt.py`(AI에 주는 지시 조각과 답 형식), `checks.py`(코드 검사와 결과 조각), `test_click.py`, `eval/`. `ai/reader.py`와 다른 폴더는 공통 담당(kartee-dev)과 먼저 얘기해요.
- 단계 코드: `click` (12/10 단계별 확인 시험 기록의 단계와 같아요)
- 재기: `python -m ai.subengines click` (AI를 부르지 않아요. 저장한 AI 답을 다시 넣어요)
- 맞물림 재기: `python -m ai.subengines.click.measure [--answers 폴더]` (미리보기에 고를 이유가 보이는지, 가설 문장과 미리보기·대표 사진·첫 독자가 어긋나는지, 가설 문장이 끊기는지 낱말로 세요. AI를 부르지 않아요)
- 테스트: `python -m unittest ai.subengines.click.test_click` 또는 저장소 맨 위에서 `python -m unittest`
- 지시(`prompt.py`)를 고치면 저장한 답은 옛 지시로 받은 것이에요. 새 답을 받으려면 AI를 불러야 해서 먼저 물어요.
