"""끝까지 읽기(글 구성): AI에 주는 지시 조각과 답 형식. ai/reader.py가 SYSTEM과 AI_SCHEMA에 이어 붙여요.

고치면 지시 전체가 바뀌어요. 저장한 AI 답(samples/reader/answers/)은 옛 지시로 받은 것이라, 고친 뒤에는 실제 AI로 다시 봐야 해요
(AI를 부르기 전에는 늘 먼저 물어요).
2026-12-06 (#179): 차례가 글 꼴(shape)과 가이드 글자 수·사진 자리를 따르게 했어요. 숫자와 업종 꼴은 checks.py·PromReader와 같은 값이에요.
"""
from ... import promreader
from .checks import CAP_BY_LENGTH, MAX_PARTS, MIN_PARTS

_KIND = lambda shape: ", ".join(k for k, v in promreader.INDUSTRY.items() if v[1] == shape)
(_A, _N1), (_B, _N2) = CAP_BY_LENGTH

# [끝까지 읽기] 단락
RULE = f"""[끝까지 읽기] order는 글 차례야. part는 그 자리에 쓸 것, why는 그 자리인 까닭 한 줄이야. 협찬 문구는 코드가 맨 앞에 두니 넣지 마. part에 협찬·제공·광고 같은 말을 쓰면 그 자리를 버려. <locked>에 "글 차례"가 있으면 빈 목록이야.
- 차례는 네가 고른 shape를 따라: story면 겪은 차례대로(가거나 받은 때부터 마무리까지), criteria면 기준마다 한 자리이고 마지막은 정리야.
- 가이드 문장(shape_quote) 없이 업종에서 흔한 꼴과 다른 shape를 고르면 코드가 흔한 꼴로 바꾸고 order는 버려. 흔한 꼴은 {_KIND("criteria")} 업종이 criteria이고, {_KIND("story")}과 그 밖의 업종은 story야.
- 개수는 가이드 글자 수를 따라: 글자 수가 없거나 {_A:,}자 미만이면 {MIN_PARTS}~{_N1}개, {_B:,}자 미만이면 {_N1}~{_N2}개, 그 이상이면 {_N2}~{MAX_PARTS}개야. {MIN_PARTS}개보다 적게 내지 마. 가이드 사진 장수가 적으면 자리마다 사진이 한 장은 들어가게 줄여.
- 가이드가 넣으라고 한 사진·동영상·지도·링크는 들어갈 자리를 part에 적어. 가이드가 위치를 정했으면(예: 지도는 글 하단) 그 위치에 둬."""

# AI 답에서 이 단계가 받는 칸
SCHEMA = {
    "order": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["part", "why"],
                                         "properties": {"part": {"type": "string"}, "why": {"type": "string"}}}},
}
