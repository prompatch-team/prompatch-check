"""PromReader(독자 유형) 이름표 (2026-12-05 카티 결정). 이름을 바꿀 때는 이 파일만 고쳐요.

- 코드는 축의 값(skim, now, worth, story 같은 안쪽 이름)으로만 셈해요. 글자·화면 이름·유형 이름은 모두 여기서 읽어요.
- 서버가 이름을 결과에 실어 보내요. 화면은 받은 것만 그려요. 그래서 이름을 바꾸면 화면도 같이 바뀌어요.
  (이미 받아 둔 추천은 이 기기에 저장된 옛 이름 그대로예요. 다시 받으면 새 이름이에요.)
"""

LABEL = "PromReader(독자 유형)"

# 네 글자 차례: 앞 셋은 독자, 넷째는 이 독자에게 맞는 글 꼴이에요
# 이름에 "곳"을 쓰지 않아요. 방문 캠페인에도 배송 제품에도 맞게요
ORDER = ("read", "time", "value", "shape")

AXES = {
    "read": {"title": "읽는 법", "skim": ("Q", "훑어봐요"), "full": ("T", "끝까지 읽어요")},
    "time": {"title": "찾는 때", "now": ("G", "지금 쓸 것"), "save": ("P", "나중에 쓸 것")},
    "value": {"title": "고르는 기준", "worth": ("V", "실속"), "aura": ("M", "특별함")},
    "shape": {"title": "이 독자에게 맞는 글 꼴", "story": ("J", "겪어 본 듯이"), "criteria": ("B", "기준별로")},
}

# (읽는 법, 찾는 때, 고르는 기준, 글 꼴) → (쉬운 이름, 영어 이름)
TYPES = {
    ("skim", "now", "worth", "story"): ("서둘러 고르는 사람", "Dasher"),
    ("skim", "now", "aura", "story"): ("끌리면 바로 정하는 사람", "Spark"),
    ("skim", "now", "worth", "criteria"): ("빠르게 견주는 사람", "Comparer"),
    ("skim", "now", "aura", "criteria"): ("눈에 띄는 것을 바로 짚는 사람", "Spotter"),
    ("full", "save", "worth", "story"): ("미리 계획하는 사람", "Planner"),
    ("full", "save", "aura", "story"): ("천천히 음미하는 사람", "Savorer"),
    ("full", "save", "worth", "criteria"): ("꼼꼼히 모아 두는 사람", "Archivist"),
    ("full", "save", "aura", "criteria"): ("안목으로 알아보는 사람", "Connoisseur"),
    ("full", "now", "worth", "story"): ("끝까지 확인하고 바로 쓰는 사람", "Verifier"),
    ("full", "now", "aura", "story"): ("이야기를 따라가는 사람", "Wanderer"),
    ("full", "now", "worth", "criteria"): ("값어치를 하나하나 따지는 사람", "Auditor"),
    ("full", "now", "aura", "criteria"): ("특별함을 깐깐하게 매기는 사람", "Critic"),
    ("skim", "save", "worth", "story"): ("일단 담아 두는 사람", "Bookmarker"),
    ("skim", "save", "aura", "story"): ("느낌을 수집하는 사람", "Moodboarder"),
    ("skim", "save", "worth", "criteria"): ("후보를 추리는 사람", "Shortlister"),
    ("skim", "save", "aura", "criteria"): ("마음에 드는 것을 찜해 두는 사람", "Collector"),
}
