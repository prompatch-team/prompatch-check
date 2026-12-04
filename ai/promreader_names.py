"""PromReader(독자 유형) 이름표 (2026-12-05). 임시 이름이에요: 카티가 고르면 이 파일만 고쳐요.

- 코드는 축의 값(skim, now, worth, story 같은 안쪽 이름)으로만 셈해요. 글자·화면 이름·유형 이름은 모두 여기서 읽어요.
- 서버가 이름을 결과에 실어 보내요. 화면은 받은 것만 그려요. 그래서 이름을 바꾸면 화면도 같이 바뀌어요.
  (이미 받아 둔 추천은 이 기기에 저장된 옛 이름 그대로예요. 다시 받으면 새 이름이에요.)
"""

LABEL = "PromReader(독자 유형)"

# 네 글자 차례: 앞 셋은 독자, 넷째는 이 독자에게 맞는 글 꼴이에요
ORDER = ("read", "time", "value", "shape")

AXES = {
    "read": {"title": "읽는 법", "skim": ("G", "훑어봐요"), "full": ("L", "끝까지 읽어요")},
    "time": {"title": "찾는 때", "now": ("H", "지금 갈 곳"), "save": ("K", "저장해 둘 곳")},
    "value": {"title": "고르는 기준", "worth": ("W", "실속"), "aura": ("A", "특별함")},
    "shape": {"title": "이 독자에게 맞는 글 꼴", "story": ("V", "가본 듯이"), "criteria": ("R", "기준별로")},
}

# (읽는 법, 찾는 때, 고르는 기준, 글 꼴) → (쉬운 이름, 영어 이름)
TYPES = {
    ("skim", "now", "worth", "story"): ("서둘러 고르는 사람", "Dasher"),
    ("skim", "now", "aura", "story"): ("끌리면 바로 가는 사람", "Spark"),
    ("skim", "now", "worth", "criteria"): ("빠르게 견주는 사람", "Scout"),
    ("skim", "now", "aura", "criteria"): ("특별한 곳을 골라내는 사람", "Spotter"),
    ("full", "save", "worth", "story"): ("미리 계획하는 사람", "Planner"),
    ("full", "save", "aura", "story"): ("천천히 음미하는 사람", "Savorer"),
    ("full", "save", "worth", "criteria"): ("꼼꼼히 모아 두는 사람", "Archivist"),
    ("full", "save", "aura", "criteria"): ("안목으로 고르는 사람", "Connoisseur"),
    ("full", "now", "worth", "story"): ("다 읽고 바로 가는 사람", "Rover"),
    ("full", "now", "aura", "story"): ("이야기를 따라가는 사람", "Wanderer"),
    ("full", "now", "worth", "criteria"): ("하나하나 따지는 사람", "Auditor"),
    ("full", "now", "aura", "criteria"): ("깐깐하게 보는 사람", "Critic"),
    ("skim", "save", "worth", "story"): ("일단 담아 두는 사람", "Pinner"),
    ("skim", "save", "aura", "story"): ("느낌을 모으는 사람", "Moodboarder"),
    ("skim", "save", "worth", "criteria"): ("후보를 추리는 사람", "Shortlister"),
    ("skim", "save", "aura", "criteria"): ("골라 두는 사람", "Selector"),
}
