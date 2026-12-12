"""PromReader(독자 유형)와 글 꼴 조립 (2026-12-05). 독자 엔진(packages/reader/reader.py)이 AI 답을 검사한 뒤 불러요. AI를 따로 부르지 않아요.

네 축을 정하는 주체가 달라요 (docs/plan/2026-12-04-reader-engine-v0.md):
- 읽는 법(훑기·끝까지): 코드. 찾는 때와 가이드 글자 수로 정해요.
- 찾는 때(지금·저장): 코드가 기본값. AI는 가이드 문장을 댈 때만 뒤집어요 (문장이 가이드에 있는지는 reader가 확인해요).
- 고르는 기준(실속·특별함): 코드. 고를 이유의 낱말로 정해요.
- 글 꼴(겪어 본 듯이·기준별로): AI가 골라요. 기자단이면 기준별로 고정이에요. 업종 참고값과 다르면 가이드 문장을 대야 해요.

조립: 업종 블록 사전 + 축 규칙. 가이드가 정한 자리(첫 문단, 대표 사진, 글 차례, 글자 수, 사진 수)는 가이드대로 두고 빈자리만 채워요.
숫자와 낱말 목록은 모두 우리 기준이에요 (근거 없음). 이름은 packages/reader/promreader_names.py 한 곳에 있어요.
"""
from __future__ import annotations

import re

from packages.checker import engine as rules
from packages.draft import draft

from . import promreader_names as names

# ── 업종 사전 (우리 기준. 데이터예요: 카티와 블로거가 고쳐요) ─────────────────────────────
# 업종: (찾는 낱말, 글 꼴 참고값, 겪은 차례 블록 [(블록, 사진 장면)], 기준별 블록 [(기준, 사진 장면)])
# ponytail: 낱말 무늬로만 업종을 골라요. 두 업종에 걸치면(필라테스, 키즈카페) 먼저 많이 걸린 쪽이에요. 자주 틀리면 블로거가 바꾸는 칸을 둬요
INDUSTRY = {
    "음식점": (r"식당|맛집|백반|국밥|한식|중식|일식|양식|고기|삼겹|갈비|파스타|피자|치킨|초밥|횟집|분식|술집|포차|정식|요리|반찬|밥집|훠궈|마라탕|샤브|전골|회식|단체석", "story",
            [("들어가는 길", "가게 앞과 입구"), ("자리", "앉은 자리와 둘레"), ("주문", "메뉴판"), ("대표 메뉴", "대표 메뉴 가까이"),
             ("곁들임", "반찬과 곁들임"), ("먹는 장면", "먹는 장면 (손만)"), ("계산", "계산하는 곳")],
            [("맛", "대표 메뉴 가까이"), ("양과 가격", "한 상 전체"), ("자리", "앉은 자리와 둘레"), ("기다림과 시간", "입구와 안내판")]),
    "카페·디저트": (r"카페|커피|라떼|디저트|베이커리|빵|케이크|브런치|깜빠뉴|쿠키", "story",
               [("들어가는 길", "가게 앞과 입구"), ("자리", "앉은 자리와 창가"), ("주문", "메뉴판과 진열대"),
                ("대표 음료와 디저트", "대표 메뉴 가까이"), ("머문 시간", "머문 자리의 둘레"), ("포장", "포장한 모습")],
               [("음료와 디저트", "대표 메뉴 가까이"), ("자리", "앉은 자리와 창가"), ("오래 머물기", "콘센트·자리 간격"), ("포장", "포장한 모습")]),
    "화장품·뷰티": (r"화장품|(?<!아이스)(?<!생)크림|세럼|토너(?!먼트)|앰플|로션|선크림|립밤|립스틱|립글로스|립틴트|쿠션|파운데이션|클렌징|마스크팩|샴푸|뷰티|네일|에센스|스킨(?!십)", "criteria",
               [("받은 모습", "상자와 구성"), ("제형과 향", "손등 위 제형"), ("쓰는 순서", "덜어 쓰는 양"), ("쓴 느낌", "손등에 바른 뒤"),
                ("용기와 보관", "용기와 뚜껑")],
               [("제형과 발림", "손등 위 제형"), ("향", "제품과 용기"), ("쓰는 순서와 양", "덜어 쓰는 양"), ("용기와 보관", "용기와 뚜껑")]),
    # 시술·관리 (2026-12-10 감사 #19): 가서 받는 시술이 화장품 틀(손등 위 제형)로 나왔어요. 낱말 수가 같으면 화장품이 먼저예요(두피 관리 샴푸). 가서 받는데 화장품으로 잡히면 가이드의 시술 낱말로 다시 봐요 (industry)
    "시술·관리": (r"시술|피부\s*관리|에스테틱|마사지|왁싱|관리실|두피\s*관리|속눈썹|반영구", "story",
              [("들어가는 길", "가게 앞과 입구"), ("상담", "상담하는 자리"), ("관리 받은 곳", "관리실 모습"), ("관리 순서", "쓰는 도구와 자리"),
               ("받고 난 뒤", "관리실 둘레"), ("예약과 가격", "안내판과 가격표")],
              [("상담", "상담하는 자리"), ("관리 순서", "쓰는 도구와 자리"), ("자리와 청결", "관리실 모습"), ("예약과 가격", "안내판과 가격표")]),
    "숙박·여행": (r"숙소|숙박|펜션|호텔|리조트|스테이|게스트하우스|글램핑|캠핑|객실|체크인|여행", "story",
              [("가는 길", "가는 길과 입구"), ("체크인", "체크인하는 곳"), ("객실", "객실 전체"), ("욕실", "욕실"), ("부대시설", "부대시설"),
               ("아침", "아침 식사"), ("체크아웃", "떠나며 본 바깥")],
              [("객실", "객실 전체"), ("욕실", "욕실"), ("부대시설", "부대시설"), ("위치와 주차", "주차장과 입구")]),
    # 교재·도서 (2026-12-08): 무료 강의를 함께 주는 교재가 "강의"에 걸려 수업 틀(교실, 과제와 피드백)로 나왔어요
    "교재·도서": (r"교재|도서(?!\s*산간)|문제집|워크북|단어장|학습지|수험서|참고서|학습서|그림책|동화책", "criteria",
              [("받은 모습", "표지와 구성"), ("내용 구성", "펼친 내부 페이지"), ("공부하는 법", "책상 위에서 공부하는 모습"),
               ("써 본 느낌", "필기한 페이지"), ("누구에게 맞을지", "수준이 보이는 페이지")],
              [("구성", "표지와 목차"), ("난이도", "펼친 내부 페이지"), ("공부하는 법", "책상 위에서 공부하는 모습"), ("함께 주는 자료", "함께 주는 자료")]),
    "교육·강의": (r"학원|강의|수업|클래스|과외|레슨|코칭|교육|강좌|수강", "criteria",
              [("시작한 까닭", "준비물이나 첫 화면"), ("신청과 첫 수업", "신청 화면이나 교실"), ("수업 방식", "수업 장면 (얼굴 없이)"),
               ("과제와 피드백", "과제와 받은 피드백"), ("해 본 느낌", "만든 것이나 공책"), ("누구에게 맞을지", "수업 자료")],
              [("수업 방식", "수업 장면 (얼굴 없이)"), ("난이도", "첫 주 자료"), ("피드백", "받은 피드백"), ("준비물과 시간", "준비물")]),
    "식품·건강식품": (r"유산균|영양제|비타민|건강식품|즙|스틱|분말|밀키트|간식|식품|음료|차\s*티백|젤리", "criteria",
                [("받은 모습", "상자와 구성"), ("먹는 법", "타거나 담은 모습"), ("맛", "먹기 직전"), ("휴대와 보관", "들고 다니는 모습")],
                [("맛", "먹기 직전"), ("먹는 법", "타거나 담은 모습"), ("양", "한 번 먹는 양"), ("휴대와 보관", "들고 다니는 모습")]),
    "생활용품": (r"청소기|건조대|수납|정리함|주방|세제|이불|침구|가전|매트|용품|가습기|선풍기|조명|의자", "criteria",
             [("받은 모습", "상자와 구성"), ("설치", "설치하는 모습"), ("쓰는 장면", "쓰는 장면"), ("손질과 보관", "손질하는 모습"),
              ("써 본 느낌", "놓아 둔 자리")],
             [("설치", "설치하는 모습"), ("쓰는 법", "쓰는 장면"), ("손질과 보관", "손질하는 모습"), ("크기와 무게", "크기가 보이는 모습")]),
}
OTHER = ("기타", "story", [("첫인상", "처음 받은(본) 모습"), ("써 본 과정", "쓰는 장면"), ("좋았던 점", "고를 이유가 보이는 장면")],
         [("첫인상", "처음 받은(본) 모습"), ("쓰는 법", "쓰는 장면"), ("좋았던 점", "고를 이유가 보이는 장면")])
# 가서 쓸 때만 있는 블록 (2026-12-10 감사: 배달 도시락에 들어가는 길·자리·계산 틀이 나왔어요). 받아서 쓰면 빼고 "받은 모습"을 앞에 둬요
VISIT_ONLY = {"들어가는 길", "가는 길", "자리", "계산", "머문 시간", "오래 머물기", "기다림과 시간", "체크인", "체크아웃", "위치와 주차"}
GOT = ("받은 모습", "받은 포장과 구성")
SHIP_GUIDE = re.compile(r"배송형|배달형|택배|배달\s*(?:체험|리뷰|후기|받|로|해\s*드|됩)|배송\s*(?:받|체험|해\s*드|됩|지)|받으실\s*주소")
VISIT_GUIDE = re.compile(r"방문|내점|매장에서|오시는\s*길")
# 배달·배송 표시 (2026-12-11 N2: AI가 같은 배달 가이드에 ship과 visit을 번갈아 냈어요). 한 번만 나와도 세요. 우리 기준 낱말이에요
SHIP_SIGN = re.compile(r"배송형|배달형|배송|배달|택배|포장\s*수령|받으실\s*주소")
# 플랫폼 공통 일정 안내는 방문 표시로 세지 않아요 (2026-12-11: 배달 가이드에도 "방문 후 7일 이내 포스팅", "방문 전 예약 확인"이 붙어 와요)
SCHEDULE = re.compile(r"방문\s*(?:체험\s*)?(?:후|전)[^\n.]{0,20}?(?:이내|예약|확인|문의|포스팅|작성|등록|리뷰)")
# 캠페인 종류별 조건을 알리는 플랫폼 공통 줄 ("배송형은 받은 상자 사진을 꼭 넣어 주세요")은 배달·배송 표시로 세지 않아요 (2026-12-11: 방문 시술 가이드가 ship이 됐어요)
COMMON = re.compile(r"(?:배송|배달)\s*(?:형|체험|캠페인|리뷰)(?:\s*(?:체험|캠페인|리뷰))?\s*(?:은|는|의\s*경우|일\s*(?:경우|때)|이면|인\s*경우)")
DENIED = re.compile(r"\s*(?:은|는|이|가|도)?\s*\)?\s*(?:아님|아니|아닙|안\s*[돼되됩]|불가|없이|없는|하지\s*않|않)")      # "배달은 안 돼요", "방문 없이"
SERVICE = re.compile(r"시술|에스테틱|관리실|왁싱")      # 화장품으로 잡혀도 시술 글로 다시 보는 낱말 (우리 기준. "마사지하듯 발라"는 빼요)
# 가이드가 그 말을 했을 때만 두는 블록 (2026-12-10 감사 #18·#19: 포장 못 하는 카페에 포장, 조식 없는 숙소에 아침). 우리 기준 낱말이에요
OPTIONAL = {"포장": r"포장|테이크\s*아웃|싸\s*(?:가|갈)", "아침": r"조식|아침\s*식사|브렉퍼스트"}
NOT_OFFERED = re.compile(r"안\s*[돼되됩]|않|불가|어렵|어려|없어|없습|없음|없는|못\s*해|못\s*합|금지|미포함|미제공")
SAVE_KINDS = ("숙박·여행", "교육·강의", "교재·도서")            # 미리 알아보는 업종 (우리 기준)
BODY_KINDS = ("화장품·뷰티", "식품·건강식품", "시술·관리")       # 몸에 쓰거나 먹는 것, 몸에 받는 것
BODY_WORDS = re.compile(r"효능|병명|의약|피부|다이어트|체중|운동|필라테스|요가|시술|건강")      # 애매하면 몸 쪽이에요 (우리 기준)
MEAL = re.compile(r"점심|저녁|아침|브런치|맛집|밥|백반|국밥|식당|카페|커피|디저트|빵|술집|야식|혼밥")
AURA = re.compile(r"분위기|감성|뷰|전망|야경|풍경|노을|숲|바다|정원|인테리어|특별|기념|야외|프라이빗|아늑|고즈넉|한적|조용|포토|테라스|루프탑|오션|향기|무드")
DETAIL = re.compile(r"자세히|상세|꼼꼼")
SKIM_BELOW, FULL_FROM = 600, 1500                  # 훑기·끝까지를 뒤집는 가이드 글자 수 (우리 기준)
DEFAULT_CHARS, DEFAULT_PHOTOS, OVER = 600, 5, 50   # 가이드에 없을 때의 글자 수·사진 수, 가이드보다 조금 넘게 (우리 기준)
SHARE = {"lead": 8, "middle": 12, "detail": 60, "cons": 8, "end": 12}   # 블록 묶음별 글자 비율 % (우리 기준)


def mins(conditions: dict, kind: str) -> int | None:
    vals = [(c.get("params") or {}).get("min") for c in conditions.get("conditions") or [] if c.get("type") == kind]
    vals = [v for v in vals if isinstance(v, int) and v > 0]
    return max(vals) if vals else None


def has(conditions: dict, kind: str) -> list[dict]:
    return [c.get("params") or {} for c in conditions.get("conditions") or [] if c.get("type") == kind]


# 넣지 말라는 사진 조건과 주의 줄 (우리 기준). "나오지 않게·찍히지 않도록"도 넣지 말라는 말이에요 (2026-12-10). "빠지지 않게"는 넣으라는 말이라 빼요
DONT = re.compile(r"넣지|금지|말아|마세요|말\s*것|제외|안\s*돼|안\s*됩|노출하지|찍지|올리지|삼가|주의|(?:나오|보이|비치|찍히|담기|드러나)지\s*않")


def photo_rules(conditions: dict) -> list[dict]:
    """사진을 봐야 아는 조건 (judgment의 about: photo). 장수 없이 어떤 장면을 넣으라거나 넣지 말라는 것이에요."""
    return [c for c in conditions.get("conditions") or [] if c.get("type") == "judgment" and (c.get("params") or {}).get("about") == "photo"]


def industry(guide: str, product: str, words: list[str], meet: str) -> dict:
    """업종 세 칸: 업종, 만나는 방식, 표현 제한. 제품 이름 → 키워드 → 가이드 차례로 먼저 걸린 곳에서 가장 많이 걸린 업종이에요."""
    kind = OTHER[0]
    # 주의·넣지 말라는 줄과 문장은 업종을 고를 때 세지 않아요 (2026-12-10: 사진 주의 줄의 낱말로 업종이 바뀔 수 있어요).
    # 한 문단으로 붙여 넣은 가이드도 있어서 문장마다 봐요
    plain = plain_of(guide)
    for text in (product, " ".join(words), plain):
        hits = {k: len(re.findall(v[0], text or "")) for k, v in INDUSTRY.items()}
        best = max(hits, key=hits.get)
        # 받는 교재에 강의가 딸려 와도 보내 주는 것은 교재예요 (2026-12-08 카티 결정. 우리 기준): 배송이면서 제품 이름·키워드에 교재 낱말이 있거나,
        # 가이드 글에서 교재 낱말이 강의 낱말과 같거나 더 많으면 교재·도서. 방문·온라인이면 지금처럼 더 많이 걸린 쪽이에요
        if best == "교육·강의" and hits["교재·도서"] and meet == "ship" and (text is not plain or hits["교재·도서"] >= hits["교육·강의"]):
            best = "교재·도서"
        if hits[best]:
            kind = best
            break
    if kind == "화장품·뷰티" and SERVICE.search(plain):
        kind = "시술·관리"                        # 이름은 "네일"이어도 시술을 받는 글이에요 (2026-12-10)
    claims = "body" if kind in BODY_KINDS or BODY_WORDS.search(guide) else "none"
    return {"kind": kind, "meet": meet_of(guide, meet), "claims": claims}


def plain_of(guide: str) -> str:
    """주의·넣지 말라는 줄과 문장을 뺀 가이드. 한 문단으로 붙여 넣은 가이드도 있어서 문장마다 한 줄이에요."""
    return "\n".join(ln for ln in re.split(r"\n|(?<=[.!?])\s+", guide or "") if not DONT.search(ln))


def meet_of(guide: str, meet) -> str:
    """AI가 낸 만남 방식을 가이드 표시로 바로잡아요. reader.ask가 AI 답을 받자마자 한 번 부르고, industry도 불러요 (같은 답이 나와요)."""
    plain = plain_of(guide)
    ship_text = "\n".join(ln for ln in plain.split("\n") if not COMMON.search(ln))
    meet = meet if meet in ("visit", "ship", "online") else "visit"
    # 가이드에 배달·배송 표시만 있으면 받아서 쓰는 글, 방문 표시만 있으면 가서 쓰는 글이에요 (2026-12-11 N2). 그쪽 표시가 둘 이상일 때만이고, 하나뿐이거나 없으면 AI 답 그대로예요.
    # 안 된다는 말("배달은 안 돼요", "방문 없이")은 표시로 세지 않아요. 온라인은 그대로 둬요
    # 둘 다 있으면 배달·배송 표시가 방문 표시의 두 배 이상일 때만 받아서 쓰는 글이에요 (우리 기준). 그 밖에는 AI 답 그대로예요
    signs = lambda pat, text: [m for m in pat.finditer(text) if not DENIED.match(text, m.end()) and not SCHEDULE.match(text, m.start())]
    ships, visits = len(signs(SHIP_SIGN, ship_text)), len(signs(VISIT_GUIDE, plain))
    if meet in ("visit", "ship"):
        if ships >= 2 and ships >= 2 * visits:
            meet = "ship"
        elif visits >= 2 and not ships:
            meet = "visit"
    # AI가 "가서 씀"으로 골라도 가이드가 배달·배송 캠페인이라고 더 말하면 받아서 쓰는 글이에요 (2026-12-10 2회차 #8:
    # 플랫폼 방문 안내와 배달 안내가 섞인 가이드에서 방문 블록과 가게 사진 자리가 남았어요). 낱말 수로 봐요 (우리 기준)
    said = [m for m in SHIP_GUIDE.finditer(ship_text) if not re.match(r"\s*\)?\s*(?:아님|아니|아닙)", ship_text[m.end():])]      # "배송형 아님"은 빼요
    ship, visit = len(said), len(VISIT_GUIDE.findall(plain))
    # 배송형·배달형이라고 적었거나, 배달·배송 말이 둘 이상이고 방문 말보다 많을 때만 (공방 체험의 "작품은 택배로" 한 번은 방문 글이에요)
    if meet == "visit" and ship > visit and (ship >= 2 or any(m.group(0) in ("배송형", "배달형") for m in said)):
        meet = "ship"
    return meet


def say(axis: str, side: str, by: str, text: str, quote: str | None = None) -> dict:
    title = names.AXES[axis]["title"]
    return {"axis": axis, "side": side, "title": title, "label": names.AXES[axis][side][1], "by": by, "say": text, "quote": quote}


def axes(ind: dict, conditions: dict, guide: str, words: list[str], reason: str, ai: dict) -> list[dict]:
    """네 축을 정해진 차례로: 고르는 기준 → 찾는 때 → 읽는 법 → 글 꼴. 화면에 보일 까닭 한 줄을 같이 만들어요.
    까닭은 블로거가 바로 알아듣는 말로만 써요 (2026-12-12, 테스터 의견: "쓰임 쪽", "끼니 말"을 못 알아들었어요. inner_words.py의 말은 쓰지 않아요).
    우리가 어림한 것은 "~로 봤어요"로 말해요."""
    if not reason:
        value = say("value", "worth", "code", "고를 이유를 아직 못 찾아서 실속으로 뒀어요")
    elif AURA.search(reason):
        value = say("value", "aura", "code", "고를 이유가 분위기나 특별한 점이에요")
    else:
        value = say("value", "worth", "code", "고를 이유가 실제로 도움이 되는 점이에요")

    joined = " ".join(words)
    if ind["meet"] != "visit":
        side, why = "save", "받아서 쓰는 거라 미리 찾아 저장해 둘 사람으로 봤어요"
    elif ind["kind"] in SAVE_KINDS:
        side, why = "save", "미리 알아보고 정하는 것이라 저장해 둘 사람으로 봤어요"
    elif rules.REGION.search(joined) or MEAL.search(joined):
        side, why = "now", "키워드를 보면 바로 갈 곳을 찾는 사람으로 봤어요"
    else:
        side, why = "save", "키워드에 동네나 식사 이야기가 없어서 미리 찾는 사람으로 봤어요"
    if ai.get("time") in ("now", "save") and ai["time"] != side and ai.get("time_quote"):
        time = say("time", ai["time"], "ai", "가이드 문장을 보고 정했어요", ai["time_quote"])
    else:
        time = say("time", side, "code", why)

    chars = mins(conditions, "length")
    if chars is None:
        read = say("read", "skim", "code", "가이드에 글자 수가 없어서 빠르게 훑어볼 사람으로 봤어요")
    elif chars < SKIM_BELOW:
        read = say("read", "skim", "code", f"가이드가 {chars:,}자라 빠르게 훑어볼 글로 봤어요")
    elif chars >= FULL_FROM:
        read = say("read", "full", "code", f"가이드가 {chars:,}자 이상이라 천천히 읽을 글로 봤어요")
    elif DETAIL.search(guide):
        read = say("read", "full", "code", "가이드가 자세히 쓰라고 해서 천천히 읽을 글로 봤어요")
    elif time["side"] == "now":
        read = say("read", "skim", "code", "바로 정하려는 사람이라 빠르게 훑어볼 것으로 봤어요")
    else:
        read = say("read", "full", "code", "미리 알아보는 사람이라 천천히 읽을 것으로 봤어요")

    ref = (INDUSTRY.get(ind["kind"]) or OTHER)[1]
    if conditions.get("campaign_type") == "기자단":
        shape = say("shape", "criteria", "rule", "기자단이라 다녀온 것처럼 쓰지 않고 항목을 나눠 소개해요")       # 체험한 것처럼 쓰면 안 돼서예요 (p6)
    elif ai.get("shape") == ref:
        shape = say("shape", ref, "ai", "가이드와 업종을 보고 골랐어요")
    elif ai.get("shape") in ("story", "criteria") and ai.get("shape_quote"):
        shape = say("shape", ai["shape"], "ai", "가이드 문장을 보고 골랐어요", ai["shape_quote"])
    else:
        shape = say("shape", ref, "ref", "비슷한 글에서 흔히 쓰는 방식으로 뒀어요")
    return [read, time, value, shape]


def spread(total: int, n: int) -> list[int]:
    """total을 n칸에 고르게. 남는 것은 앞 칸부터 하나씩."""
    return [total // n + (1 if i < total % n else 0) for i in range(n)] if n else []


def offered(name: str, guide: str) -> bool:
    """가이드가 이 블록의 말을 했고, 그 문장이 안 된다고 하지 않았는지 (OPTIONAL 블록만 봐요)."""
    said = [s for s in re.split(r"\n|(?<=[.!?])\s+", guide or "") if re.search(OPTIONAL[name], s)]
    return any(not NOT_OFFERED.search(s) for s in said)


def assemble(ind: dict, sides: dict, conditions: dict, locked: dict, reason: str, cover: str, cons: bool = True, guide: str = "") -> dict:
    """블록 차례·글자 수·사진 수·찍을 사진. 가이드가 정한 자리는 가이드대로(locked), 숫자는 가이드가 먼저예요.
    cons가 아니면(가이드가 아쉬운 점도 적어 달라고 하지 않았으면) 아쉬운 점 블록을 두지 않고 그 몫은 세부 블록에 나눠요 (2026-12-12 카티 결정)."""
    guide_chars = mins(conditions, "length")
    counts = has(conditions, "photo_count")
    plain = [p["min"] for p in counts if isinstance(p.get("min"), int) and p["min"] > 0 and not p.get("subject")]
    subject = sum(p["min"] for p in counts if isinstance(p.get("min"), int) and p["min"] > 0 and p.get("subject"))
    guide_photos = max(plain) if plain else None          # 대상이 정해진 사진 장수는 전체 장수가 아니에요. 그 합보다는 많게 둬요
    total = guide_chars + max(OVER, int(guide_chars * draft.LENGTH_OVER)) if guide_chars else DEFAULT_CHARS      # 초안의 [글자 수]와 같은 목표 (2026-12-10)
    photos = max(guide_photos or DEFAULT_PHOTOS, subject, 1)
    _, _, story, criteria = INDUSTRY.get(ind["kind"]) or OTHER
    picked = story if sides["shape"] == "story" else criteria[: 3 if total < 800 else 4]
    picked = [x for x in picked if x[0] not in OPTIONAL or offered(x[0], guide)]
    if ind["meet"] != "visit":
        picked = [x for x in picked if x[0] not in VISIT_ONLY]
        if ind["meet"] == "ship" and GOT[0] not in dict(picked) and conditions.get("campaign_type") != "기자단":      # 기자단은 받은 상자를 여는 글이 아니에요
            picked = [GOT, *picked]
    keep = max(3, min(len(picked), photos - 1))
    if len(picked) > keep:          # 사진이 블록보다 적으면 뒤쪽 블록을 한 자리로 합쳐요 (장면은 앞 블록의 것)
        picked = picked[: keep - 1] + [("·".join(n for n, _ in picked[keep - 1:])[:30], picked[keep - 1][1])]
    visit, now, skim = ind["meet"] == "visit", sides["time"] == "now", sides["read"] == "skim"
    table = " 표" if sides["shape"] == "criteria" else ""

    # (블록, 묶음, 잠김) — 묶음은 글자 비율을 나눌 때 써요
    blocks = [("협찬 문구", None, False)]
    if locked.get("first"):
        blocks.append(("가이드가 정한 첫 문단", None, True))
    blocks += [("총평", "lead", False), ("대표 사진", None, bool(locked.get("cover")))]
    if visit and now:
        blocks.append(("위치 한 줄", "middle", False))
    if skim:
        blocks.append(("한눈에 정리" + table, "middle", False))
    blocks += [(name, "detail", False) for name, _ in picked]
    if cons:
        blocks.append(("아쉬운 점", "cons", False))
    if not skim:
        blocks.append(("정리" + table, "middle", False))
    if visit and not now:
        blocks.append(("위치", "middle", False))
    if now and visit:
        blocks.append(("가는 길", "end", False))
    elif has(conditions, "link") and not visit:
        blocks.append(("구하는 길", "end", False))
    # 꼭 넣을 문구는 블록이 아니라 글 문장 안에 들어가요 (2026-12-10: 따로 된 블록이라 AI가 글 끝에 한 줄로 썼어요)
    blocks += [(name, None, False) for name, kind in (("지도", "map"), ("링크", "link")) if has(conditions, kind)]
    blocks.append(("마무리 · 태그", "end", False))

    groups: dict[str, list[int]] = {}
    for i, (_, g, _) in enumerate(blocks):
        if g:
            groups.setdefault(g, []).append(i)
    share = SHARE if cons else {**SHARE, "detail": SHARE["detail"] + SHARE["cons"]}
    chars = [0] * len(blocks)
    for g, idx in groups.items():
        for i, n in zip(idx, spread(total * share[g] // 100, len(idx))):
            chars[i] = round(n / 5) * 5
    chars[groups["detail"][0]] += max(0, total - sum(chars))        # 반올림으로 모자란 글자는 첫 세부 블록에
    pics = [0] * len(blocks)
    pics[next(i for i, b in enumerate(blocks) if b[0] == "대표 사진")] = 1
    for i, n in zip(groups["detail"], spread(photos - 1, len(groups["detail"]))):
        pics[i] = n

    shots = [{"scene": "가이드가 정한 대표 사진" if locked.get("cover") else (cover or (f"고를 이유가 보이는 장면: {reason}" if reason else "가게나 제품 전체"))[:60],
              "part": "대표 사진", "count": 1, "from": "guide" if locked.get("cover") else "reason", "cover": True}]
    for p in has(conditions, "photo_count"):
        subject = p.get("subject")
        if isinstance(subject, str) and subject.strip():
            shots.append({"scene": subject.strip()[:60], "part": "가이드 사진", "count": p.get("min") or 1, "from": "guide", "cover": False})
    # 장수 없이 어떤 장면을 넣으라는 사진 조건 (judgment, about: photo. 2026-12-08)도 가이드 사진으로 먼저 넣어요. 가이드 문장 그대로예요.
    # 넣지 말라는 조건은 찍을 사진이 아니라서 아래 주의(notes)에 둬요
    banned = []
    for c in photo_rules(conditions):
        said = (c.get("guide_quote") or {}).get("text") or c.get("label") or ""
        said = " ".join(said.split())
        if not said:
            continue
        if DONT.search(said):
            banned.append(said)
        else:
            shots.append({"scene": said[:60], "part": "가이드 사진", "count": 1, "from": "guide", "cover": False})
    scenes = dict(picked)
    shots += [{"scene": scenes[name], "part": name, "count": n, "from": "industry", "cover": False}
              for (name, _, _), n in zip(blocks, pics) if n and name in scenes]
    notes = [f"가이드: {said}"[:80] for said in banned][:2] + ["대표 사진은 작게 보여도 알아보게 가까이 한 장 더 찍어요"]
    if visit:
        notes.append("다른 손님 얼굴이 나오지 않게 찍어요")
    if ind["meet"] == "online":
        notes.append("가이드가 허락한 화면만 찍어 주세요")
    if ind["claims"] == "body":
        notes.append("얼굴·피부·쓰기 전후 장면은 넣지 않아요")
    layout = [] if locked.get("order") else [{"part": name, "chars": c, "photos": n, "locked": lock}
                                             for (name, _, lock), c, n in zip(blocks, chars, pics)]
    return {"layout": layout, "order_locked": bool(locked.get("order")), "shots": shots[:20], "notes": notes[:4],
            "size": {"chars": total, "photos": photos, "chars_from": "guide" if guide_chars else "ours",
                     "photos_from": "guide" if guide_photos else "ours"}}


def decide(conditions: dict, guide: str, product: str, words: list[str], locked: dict, meet: str,
           reason: str, cover: str, ai: dict) -> dict:
    """PromReader 결과 (reader-result의 promreader). ai: {shape, shape_quote, time, time_quote}. 인용은 가이드에 있는 것만 들어와요."""
    ind = industry(guide, product, words, meet)
    picked = axes(ind, conditions, guide, words, reason, ai)
    sides = {a["axis"]: a["side"] for a in picked}
    key = tuple(sides[a] for a in ("read", "time", "value", "shape"))
    code = "".join(names.AXES[a][sides[a]][0] for a in names.ORDER)
    return {"code": code, "name": names.TYPES[key][0], "axes": picked, "industry": ind,
            **assemble(ind, sides, conditions, locked, reason, cover, draft.asks_cons(conditions, guide), guide)}
