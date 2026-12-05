"""클릭(제목·미리보기 첫 두 줄·대표 사진): AI에 주는 지시 조각과 답 형식. ai/reader.py가 SYSTEM과 AI_SCHEMA에 이어 붙여요.

고치면 지시 전체가 바뀌어요. 저장한 AI 답(samples/reader/answers/)은 옛 지시로 받은 것이라, 고친 뒤에는 실제 AI로 다시 봐야 해요
(AI를 부르기 전에는 늘 먼저 물어요).
"""

# [클릭] 단락
RULE = """[클릭] title은 제목 하나야. <keywords>가 있으면 첫 키워드를 그대로 넣어. 같은 낱말을 세 번 넘게 쓰지 마 (제품 이름과 키워드 안에 든 것도 세). first_lines는 검색 결과 미리보기에 보이는 첫 두 줄 가운데 네가 쓸 줄이야. <preview>의 "네가 쓸 줄 수"만큼만 써. 협찬 줄은 코드가 맨 위에 그대로 넣으니 쓰지도 바꾸지도 마. 협찬 줄 다음에 바로 읽히게, 고를 이유가 보이게, 한 줄은 40자 안쪽 해요체로 써. cover_photo는 대표 사진으로 찍을 장면 한 줄이야. 얼굴, 피부 상태, 사용 전후 비교는 빼. <locked>에 적힌 자리는 빈 문자열로 둬."""

# AI 답에서 이 단계가 받는 칸
SCHEMA = {
    "title": {"type": "string"}, "first_lines": {"type": "array", "items": {"type": "string"}}, "cover_photo": {"type": "string"},
}
