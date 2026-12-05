# path: 들어오는 길 (담당 donghwan2928-ops)

- 하는 일: 검색어를 정해요. AI를 쓰지 않고, 가이드의 키워드 항목과 블로거가 적은 키워드만 코드가 모아요.
- 고쳐도 되는 파일: 이 폴더의 `checks.py`(검색어를 모으는 코드), `test_path.py`, `eval/`. `prompt.py`는 비어 있어요 (AI에 주는 지시가 없어요). `ai/reader.py`와 다른 폴더는 공통 담당(kartee-dev)과 먼저 얘기해요.
- 단계 코드: `path` (12/10 단계별 확인 시험 기록의 단계와 같아요)
- 재기: `python -m ai.subengines path` (AI를 부르지 않아요. 저장한 AI 답을 다시 넣어요)
- 테스트: `python -m unittest ai.subengines.path.test_path` 또는 저장소 맨 위에서 `python -m unittest`. 커밋 전 확인(훅)은 아직 이 폴더의 테스트를 돌리지 않아서 직접 돌려요
