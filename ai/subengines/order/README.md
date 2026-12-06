# order: 끝까지 읽기·글 구성 (담당 donghwan2928-ops)

- 하는 일: 글 차례를 세워요. 협찬 표시는 늘 맨 앞에 두고, 가이드가 글 차례를 정했으면 잠가요.
- 고쳐도 되는 파일: 이 폴더의 `prompt.py`(AI에 주는 지시 조각과 답 형식), `checks.py`(코드 검사와 결과 조각), `test_order.py`, `eval/`. `ai/reader.py`와 다른 폴더는 공통 담당(kartee-dev)과 먼저 얘기해요.
- 단계 코드: `order` (12/10 단계별 확인 시험 기록의 단계와 같아요)
- 재기: `python -m ai.subengines order` (AI를 부르지 않아요. 저장한 AI 답을 다시 넣어요)
- 차례 맞춤 재기: `python -m ai.subengines.order.eval.fit [--answers 폴더]` (AI 답 그대로의 차례가 글 꼴·분량·가이드 자리와 어긋난 곳을 세요)
- 코드가 맞추는 것 (#179): 글 꼴이 PromReader와 다르면 업종 차례로, 개수는 가이드 글자 수·사진 장수의 상한까지(우리 기준), 가이드가 넣으라고 한 사진·동영상·지도·링크 자리를 더하고 글 하단 자리는 맨 끝으로
- 테스트: `python -m unittest ai.subengines.order.test_order` 또는 저장소 맨 위에서 `python -m unittest`
- 지시(`prompt.py`)를 고치면 저장한 답은 옛 지시로 받은 것이에요. 새 답을 받으려면 AI를 불러야 해서 먼저 물어요.
