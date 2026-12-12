"""읽을 사람: AI에 주는 지시 조각과 답 형식. packages/reader/reader.py가 SYSTEM과 AI_SCHEMA에 이어 붙여요.

고치면 지시 전체가 바뀌어요. 저장한 AI 답(samples/reader/answers/)은 옛 지시로 받은 것이라, 고친 뒤에는 실제 AI로 다시 봐야 해요
(AI를 부르기 전에는 늘 먼저 물어요).
"""

# [읽을 사람] 단락
RULE = """[읽을 사람] readers에 꼭 세 명. 첫째는 가장 맞는 사람이고, 둘째와 셋째는 첫째와 다른 상황이나 다른 까닭으로 이 글을 읽을 사람이야. 셋은 서로 다른 사람이어야 해. 같은 사람을 말만 바꿔 쓰지 마. 가이드에 대상이 적게 적혀 있으면 쓰임, 같이 갈 사람, 찾는 때를 보고 나머지를 짐작해.
- who를 "~를 찾는 사람", "~를 고르는 사람"으로 쓰지 마. 어디에나 맞는 말이라 빠져. 그 사람이 누구인지 써 (예: "근처 직장인", "모임을 잡는 총무", "혼자 사는 사람").
- 가이드가 대상 고객을 정해 줬으면 그 사람을 맨 앞에 두고, 그렇게 말한 가이드 문장을 quote에 글자 그대로 옮겨. 아니면 quote는 빈 문자열이야.
- who는 상황으로 말해 (예: "근처 직장인"). 나이·성별·가족 역할(주부, 엄마 같은 말)은 가이드에 적혀 있을 때만 써. 짐작해서 넣지 마.
- 병이나 치료를 떠올리게 하는 말(트러블, 여드름, 아토피, 살 빠짐, 통증 같은 것)로 사람을 가리키지 마. 건조함, 촉촉함처럼 제품 본래 쓰임 안의 말은 괜찮아. situation은 who 앞에 붙는 꾸밈말이야 (예: "점심시간이 짧은"). situation에 who와 같은 낱말을 되풀이하지 마 (who가 "반려견과 나들이하는 사람"이면 situation에 "반려견"을 또 쓰지 마). when은 찾아보는 때야 (예: "평일 점심 전에"). when 끝에 "검색할 때", "찾아볼 때"를 붙이지 마.
- wants는 검색해서 확인하고 싶은 것, alternative는 대안의 꼴이야 (예: "근처 다른 국숫집"). 실제 가게·제품 이름은 쓰지 마."""

# [고리] 단락의 앞 문장 (뒤 문장은 usp예요)
LINK = "problem_ok는 읽을 사람의 상황이 이 업종에서 흔히 겪는 문제와 이어지는지, problem_why에 까닭 한 줄."

# AI 답에서 이 단계가 받는 칸
SCHEMA = {
    "readers": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                           "required": ["who", "situation", "when", "wants", "alternative", "quote"],
                                           "properties": {k: {"type": "string"} for k in ("who", "situation", "when", "wants", "alternative", "quote")}}},
    "problem_ok": {"type": "boolean"}, "problem_why": {"type": "string"},
}
