"""고를 이유: AI에 주는 지시 조각과 답 형식. packages/reader/reader.py가 SYSTEM과 AI_SCHEMA에 이어 붙여요.

고치면 지시 전체가 바뀌어요. 저장한 AI 답(samples/reader/answers/)은 옛 지시로 받은 것이라, 고친 뒤에는 실제 AI로 다시 봐야 해요
(AI를 부르기 전에는 늘 먼저 물어요).
"""

# [고를 이유] 단락
RULE = """[고를 이유] reasons에 셋까지, 15자 안쪽 명사구로 (예: "집으로 오는 준비물 꾸러미". "준비물이 집으로 옴"처럼 끝내지 마). 어느 곳에나 맞는 말(맛있다, 친절하다, 깨끗하다, 분위기 좋다)은 버려. 가이드 문장에 근거가 있으면 그 문장을 quote에 글자 그대로 옮겨. 없으면 빈 문자열이야."""

# [고리] 단락의 뒤 문장 (앞 문장은 icp예요)
LINK = "versus_ok는 고를 이유가 대안과 견줘 말이 되는지, versus_why에 까닭 한 줄."

# AI 답에서 이 단계가 받는 칸
SCHEMA = {
    "reasons": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["text", "quote"],
                                           "properties": {"text": {"type": "string"}, "quote": {"type": "string"}}}},
    "versus_ok": {"type": "boolean"}, "versus_why": {"type": "string"},
}
