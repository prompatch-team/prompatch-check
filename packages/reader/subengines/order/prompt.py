"""끝까지 읽기(글 구성): AI에 주는 지시 조각과 답 형식. packages/reader/reader.py가 SYSTEM과 AI_SCHEMA에 이어 붙여요.

고치면 지시 전체가 바뀌어요. 저장한 AI 답(samples/reader/answers/)은 옛 지시로 받은 것이라, 고친 뒤에는 실제 AI로 다시 봐야 해요
(AI를 부르기 전에는 늘 먼저 물어요).
"""

# [끝까지 읽기] 단락
RULE = """[끝까지 읽기] order는 글 차례 셋에서 여섯이야. part는 그 자리에 쓸 것, why는 그 자리인 까닭 한 줄이야. 협찬 문구는 코드가 맨 앞에 두니 넣지 마. <locked>에 "글 차례"가 있으면 빈 목록이야."""

# AI 답에서 이 단계가 받는 칸
SCHEMA = {
    "order": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["part", "why"],
                                         "properties": {"part": {"type": "string"}, "why": {"type": "string"}}}},
}
