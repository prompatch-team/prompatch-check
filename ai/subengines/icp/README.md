# icp: 읽을 사람 (담당 hoon5198)

- 하는 일: 가이드에서 이 글을 읽을 사람을 셋까지 세워요. 가이드 문장을 댄 사람을 맨 앞에 두고, 나이·성별 말은 가이드에 있을 때만 써요.
- 고쳐도 되는 파일: 이 폴더의 `prompt.py`(AI에 주는 지시 조각과 답 형식), `checks.py`(코드 검사와 결과 조각), `test_icp.py`, `eval/`. `ai/reader.py`와 다른 폴더는 공통 담당(kartee-dev)과 먼저 얘기해요.
- 단계 코드: `who` (12/10 단계별 확인 시험 기록의 단계와 같아요)
- 재기: `python -m ai.subengines icp` (AI를 부르지 않아요. 저장한 AI 답을 다시 넣어요)
- 테스트: `python -m unittest ai.subengines.icp.test_icp` 또는 저장소 맨 위에서 `python -m unittest`. 커밋 전 확인(훅)은 아직 이 폴더의 테스트를 돌리지 않아서 직접 돌려요
- 지시(`prompt.py`)를 고치면 저장한 답은 옛 지시로 받은 것이에요. 새 답을 받으려면 AI를 불러야 해서 먼저 물어요.
