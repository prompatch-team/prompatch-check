"""독자 엔진의 서브 엔진 다섯 (2026-12-05에 packages/reader/reader.py에서 나눴어요. 하는 일은 그대로예요).

- 겉 엔진(make, redo)과 둘 넘게 같이 쓰는 검사는 packages/reader/reader.py에 있어요. 여기는 폴더 하나가 단계 하나예요.
- 폴더마다 담당이 있어요 (.github/CODEOWNERS). prompt.py는 AI에 주는 지시 조각과 답 형식, checks.py는 그 단계만 쓰는 코드 검사와 결과 조각이에요.
- checks.py는 공통 함수를 `from ... import reader as common`으로 써요. 파일 맨 위(불러올 때)에서는 common의 값을 쓰지 않아요.
  그때는 reader가 아직 다 불러지지 않았을 수 있어요. 함수 안에서만 써요.
- 재기: python -m packages.reader.subengines <이름> (AI를 부르지 않아요. packages/reader/subengines/__main__.py)
"""

# 이름 → (단계 코드, 결과에서 맡은 칸). 차례는 카드의 차례예요. 단계 코드는 단계별 확인 시험 기록의 단계와 같아요 (packages/reader/reader.py의 STAGE_NAMES)
SUBENGINES = {
    "icp": ("who", "readers"),            # 읽을 사람
    "usp": ("why", "reasons"),            # 고를 이유
    "path": ("path", "search"),           # 들어오는 길 (코드만)
    "click": ("click", "click"),          # 제목·미리보기 첫 두 줄·대표 사진
    "order": ("order", "read_to_end"),    # 끝까지 읽기·글 구성
}
