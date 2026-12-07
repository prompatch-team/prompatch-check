"""PromPatch 로고 만들기: Pretendard 글자를 윤곽선(path)으로 바꿔 SVG로 써요. 글꼴 없이도 똑같이 보여요.

실행 (저장소 맨 위 폴더에서, 개발용 도구가 필요해요: pip install fonttools brotli):
  python tools/make_logo.py            docs/brand/의 로고 SVG와 apps/web-legacy/favicon.svg를 만들고, 화면 머리(index·privacy·404)와 확장 패널 머리의 로고를 바꿔요
  python tools/make_logo.py --png      위에 더해 크롬으로 PNG 파비콘(16·32px), 확장 아이콘(48·128px), 공유 미리보기(apps/web-legacy/og-image.png)도 만들어요 (pillow 필요)

- 지금 로고(2026-12-02): 초록·주황 두 조각이 이어진 P (prompatch-p-*.svg). 색은 짙은 초록 #1F4D3A, 주황빨강 #FC624A, 흰색뿐이에요.
  16·32px(파비콘, 확장 작은 아이콘)은 가운데 이음새를 메운 단순형이에요. 아래는 옛 워드마크(prompatch-*.svg) 이야기예요. 지우지 않고 그대로 둬요.
- 색은 두 가지뿐이에요: 남색 #23395B(물결), 먹색 #1E2226 (어두운 바탕용은 먹색 자리에 흰색, 물결은 옅은 남색).
  화면에서 빨강은 원고 위 "고칠 곳" 표시에만 써서, 로고 물결은 대표 색인 남색으로 바꿨어요 (디자인 방향 A).
  시안 1·3(option-*)은 처음 그대로 빨강이에요.
- 글꼴은 저장소의 apps/web-legacy/fonts/Pretendard-Bold.subset.woff2만 써요.
- 시안 세 개(option-*.svg)는 --options를 줄 때만 만들어요. 고른 것은 시안 2 "물결 밑줄"이에요 (팀 저장소에는 고른 로고 4개만 둬요).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FONT = ROOT / "apps/web-legacy" / "fonts" / "Pretendard-Bold.subset.woff2"
OUT = ROOT / "docs" / "brand"
RED, INK, PAPER = "#B3141E", "#1E2226", "#FFFFFF"
NAVY, NAVY_LIGHT = "#23395B", "#A9B8D3"        # 로고 물결 (밝은 바탕 / 어두운 바탕)
GREEN, ORANGE = "#1F4D3A", "#FC624A"           # 새 로고 (2026-12-02)
TRACK = -0.02                       # 글자 사이 (글자 크기 대비)

_font = None


def font() -> TTFont:
    global _font
    if _font is None:
        _font = TTFont(str(FONT))
    return _font


def text_path(text: str, size: float, x: float = 0, y: float = 0, track: float = TRACK) -> tuple[str, float]:
    """글자 → (path d, 너비). y는 글자 바닥선이에요."""
    f = font()
    glyphs, cmap, upm = f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm
    s = size / upm
    parts, cx = [], x
    for ch in text:
        name = cmap[ord(ch)]
        pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        glyphs[name].draw(TransformPen(pen, (s, 0, 0, -s, cx, y)))
        parts.append(pen.getCommands())
        cx += glyphs[name].width * s + track * size
    return " ".join(p for p in parts if p), cx - x - track * size


def wave(x0: float, x1: float, y: float, amp: float, length: float) -> str:
    """물결 밑줄 (화면의 "고칠 곳" 표시와 같은 모양). 반 물결마다 위아래로 번갈아요."""
    half = length / 2
    n = max(2, round((x1 - x0) / half))
    half = (x1 - x0) / n
    d = f"M{x0:.1f} {y:.1f} Q{x0 + half / 2:.1f} {y - amp:.1f} {x0 + half:.1f} {y:.1f}"
    for _ in range(n - 1):
        d += " T"
        x0 += half
        d += f"{x0 + half:.1f} {y:.1f}"
    return d


def svg(w: float, h: float, body: str, title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" width="{w:.0f}" height="{h:.0f}" '
            f'role="img" aria-label="{title}"><title>{title}</title>{body}</svg>\n')


# ── 고른 시안: 물결 밑줄 (워드마크 + "P" 글자 심볼) ─────────────────────────

def wordmark(ink: str = INK, mark: str = NAVY) -> str:
    """PromPatch 글자 + 남색 물결 밑줄 (교정 펜 자국 모양)."""
    size, base = 64, 62
    d, width = text_path("PromPatch", size, 4, base)
    w = width + 8
    body = (f'<path fill="{ink}" d="{d}"/>'
            f'<path fill="none" stroke="{mark}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" '
            f'd="{wave(6, width + 2, base + 17, 4.5, 20)}"/>')
    return svg(w, base + 28, body, "PromPatch")


def symbol(ink: str = INK, paper: str | None = None, size: int = 64, mark: str = NAVY) -> str:
    """심볼: 굵은 "P" 아래 남색 물결. 16px에서도 보이게 획을 두껍게, 요소는 둘만."""
    d, width = text_path("P", 46, 0, 0, 0)
    x = (size - width) / 2
    d, _ = text_path("P", 46, x, 42, 0)
    back = f'<rect x="1" y="1" width="{size - 2}" height="{size - 2}" rx="8" fill="{paper}"/>' if paper else ""
    body = (back + f'<path fill="{ink}" d="{d}"/>'
            f'<path fill="none" stroke="{mark}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" '
            f'd="{wave(14, size - 14, 53, 4.5, 18)}"/>')
    return svg(size, size, body, "PromPatch")


# ── 새 로고 (2026-12-02): 두 조각이 이어진 P ─────────────────────────────────
# 조각 하나 = 줄기 + 고리. 위 조각(P)과 그것을 180° 돌린 아래 조각이 가운데 칸(0..60, 0..60)을 비우고 맞물려요.
# 줄기만 15° 기울이고, 고리의 둥근 끝은 기울이지 않은 반원이에요. 아래 조각의 줄기가 주황이에요.

T, H, W_UP, W_LO = 60, 190, 230, 200           # 굵기, 조각 높이, 위·아래 조각 너비 (구멍 가운데 높이에서)
SLANT = 0.268                                  # tan 15°
TOP = 60 - H                                   # 조각 위 끝 (-130)
MID = (TOP + T) / 2                            # 고리 가운데 높이 (-35)


def _at(u: float, y: float) -> tuple[float, float]:
    """기울이기 전 (u, y) → 그릴 자리. 가운데 칸의 가운데 높이(y 30)는 그대로예요."""
    return u - SLANT * (y - 30), y


def _xy(u: float, y: float) -> str:
    x, y = _at(u, y)
    return f"{x:.1f} {y:.1f}"


def _piece(w: float) -> tuple[str, str]:
    """(줄기 path, 나머지 path). 줄기 바깥 모서리는 반지름 = 굵기라서, 줄기와 나머지의 경계가 곧은 선 하나예요."""
    k = 0.5523                                                     # 사분원을 곡선 하나로 그리는 비율
    (ax, ay), (cx_, cy_), (bx, by) = _at(0, TOP + T), _at(0, TOP), _at(T, TOP)
    corner = (f"C{ax + k * (cx_ - ax):.1f} {ay + k * (cy_ - ay):.1f} "
              f"{bx + k * (cx_ - bx):.1f} {by + k * (cy_ - by):.1f} {bx:.1f} {by:.1f}")
    cap = _at(0, MID)[0] + w - H / 2                               # 둥근 끝(반원)의 가운데 x
    r_in = H / 2 - T
    stem = f"M{_xy(0, 0)}L{_xy(0, TOP + T)}{corner}L{_xy(T, 0)}Z"
    rest = (f"M{_xy(T, TOP)}H{cap:.1f}A{H / 2} {H / 2} 0 0 1 {cap:.1f} 60H{_at(T, 60)[0]:.1f}L{_xy(T, 0)}"
            f"H{cap:.1f}A{r_in} {r_in} 0 0 0 {cap:.1f} {TOP + T}H{_at(T, TOP + T)[0]:.1f}Z")
    return stem, rest


def p_mark(a: str = GREEN, b: str = ORANGE, seam: bool = True) -> str:
    """기호 path들. a: 위 조각과 아래 고리, b: 아래 줄기. seam=False면 가운데 칸을 메워요 (16·32px용)."""
    us, ur = _piece(W_UP)
    ls, lr = _piece(W_LO)
    turn = 'transform="rotate(180 30 30)" '
    fill = f'<path fill="{a}" d="M{_xy(0, 0)}L{_xy(T, 0)}L{_xy(T, 60)}L{_xy(0, 60)}Z"/>' if not seam else ""
    return (f'<path fill="{a}" d="{us}{ur}"/>{fill}'
            f'<path fill="{a}" {turn}d="{lr}"/><path fill="{b}" {turn}d="{ls}"/>')


def _mark_box() -> tuple[float, float, float, float]:
    """기호의 테두리 (x, y, 너비, 높이)."""
    left = 60 - (_at(0, MID)[0] + W_LO)                            # 아래 조각 고리의 왼쪽 끝 (돌린 자리)
    right = _at(0, MID)[0] + W_UP
    return left, TOP, right - left, 2 * H - 60


def p_symbol(seam: bool = True, size: int = 64) -> str:
    """기호만, 정사각형 (바탕 없음)."""
    x, y, w, h = _mark_box()
    s = size / w
    body = f'<g transform="translate(0 {(size - h * s) / 2:.2f}) scale({s:.5f}) translate({-x:.1f} {-y:.1f})">{p_mark(seam=seam)}</g>'
    return svg(size, size, body, "PromPatch")


def p_app(seam: bool = True, size: int = 128) -> str:
    """앱 아이콘: 초록 둥근 사각형 + 흰 P (아래 줄기는 주황). 작은 크기는 기호를 조금 크게 담아요."""
    x, y, w, h = _mark_box()
    s = size * (0.70 if seam else 0.80 if size > 16 else 0.92) / w          # 16px는 구멍이 뭉개지지 않게 더 크게
    body = (f'<rect width="{size}" height="{size}" rx="{size * 0.22:.1f}" fill="{GREEN}"/>'
            f'<g transform="translate({size / 2} {size / 2}) scale({s:.5f}) translate({-(x + w / 2):.1f} {-(y + h / 2):.1f})">'
            f'{p_mark(PAPER, ORANGE, seam)}</g>')
    return svg(size, size, body, "PromPatch")


def p_logo(ink: str = GREEN, mark: str = GREEN) -> str:
    """가로형 로고: 기호 + PromPatch 글자 + "Patch" 밑 주황 물결 (교정 펜 자국)."""
    x, y, w, h = _mark_box()
    size, base, mh = 64, 62, 76
    s = mh / h
    tx = w * s + 18
    _, prom = text_path("Prom", size, 0, 0)
    d, width = text_path("PromPatch", size, tx, base)
    x0, x1 = tx + prom + 8, tx + width - 2
    body = (f'<g transform="translate(4 {base - 54:.1f}) scale({s:.5f}) translate({-x:.1f} {-y:.1f})">{p_mark(mark, ORANGE)}</g>'
            f'<path fill="{ink}" d="{d}"/>'
            f'<path fill="none" stroke="{ORANGE}" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round" '
            f'd="{wave(x0, x1, base + 16, 4, (x1 - x0) / 1.5)}"/>')
    return svg(tx + width + 8, base + 28, body, "PromPatch")


# ── 시안 1, 3 (고르지 않은 것, docs/ui/logo-options.png에만) ────────────────

def option_caret() -> str:
    """시안 1 삽입표: "Prom"과 "Patch" 사이 아래에 빨간 ∧ (빠진 글자를 넣으라는 교정 부호). 심볼은 ∧ 하나."""
    size, base = 64, 58
    d1, w1 = text_path("Prom", size, 4, base)
    gap = 26
    d2, w2 = text_path("Patch", size, 4 + w1 + gap, base)
    cx = 4 + w1 + gap / 2
    body = (f'<path fill="{INK}" d="{d1} {d2}"/>'
            f'<path fill="none" stroke="{RED}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" '
            f'd="M{cx - 11:.1f} {base + 18} L{cx:.1f} {base - 2} L{cx + 11:.1f} {base + 18}"/>')
    return svg(4 + w1 + gap + w2 + 8, base + 26, body, "시안 1")


def option_margin() -> str:
    """시안 3 여백 체크: 종이 한 장(먹색 줄 셋) 옆 여백에 빨간 체크 + 글자. 교정지 여백에 다는 확인 표시."""
    size, base = 56, 56
    d, w = text_path("PromPatch", size, 84, base)
    page = (f'<rect x="6" y="8" width="54" height="64" rx="3" fill="none" stroke="{INK}" stroke-width="5"/>'
            f'<path stroke="{INK}" stroke-width="5" stroke-linecap="round" d="M18 26h30M18 40h30M18 54h18"/>'
            f'<path fill="none" stroke="{RED}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" d="M40 56l8 9 16-22"/>')
    return svg(84 + w + 8, 80, page + f'<path fill="{INK}" d="{d}"/>', "시안 3")


def option_caret_symbol() -> str:
    """시안 1 심볼: 먹색 바닥선 위로 빨간 ∧ (빠진 곳 표시)."""
    body = (f'<path stroke="{INK}" stroke-width="7" stroke-linecap="round" d="M8 46h48"/>'
            f'<path fill="none" stroke="{RED}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round" d="M18 56L32 22L46 56"/>')
    return svg(64, 64, body, "시안 1 심볼")


def option_margin_symbol() -> str:
    """시안 3 심볼: 종이 한 장과 여백의 빨간 체크."""
    body = (f'<rect x="8" y="6" width="40" height="52" rx="3" fill="none" stroke="{INK}" stroke-width="6"/>'
            f'<path stroke="{INK}" stroke-width="6" stroke-linecap="round" d="M18 22h20M18 34h20"/>'
            f'<path fill="none" stroke="{RED}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" d="M30 46l8 8 18-24"/>')
    return svg(64, 64, body, "시안 3 심볼")


# ── 화면 머리: 세 화면과 확장 패널의 로고를 같은 가로형 로고로 (글자 없이 path만) ─────────

START, END = "<!-- 로고: tools/make_logo.py가 넣어요 -->", "<!-- /로고 -->"
PAGES = ("index.html", "privacy.html", "404.html")
PANEL = ROOT / "apps/extension" / "panel.html"


def header_logo() -> str:
    text = re.sub(r"<title>.*?</title>", "", p_logo()).replace(' xmlns="http://www.w3.org/2000/svg"', "")   # HTML 안에서는 필요 없어요
    text = re.sub(r' width="\d+" height="\d+" role="img" aria-label="PromPatch"',
                  ' class="wordmark" aria-hidden="true" focusable="false"', text)
    return f"{START}{text.strip()}{END}"


def update_pages() -> None:
    old = re.compile(r'<svg class="mark".*?</svg>\s*<span class="word">PromPatch</span>', re.S)
    for name in PAGES:
        path = ROOT / "apps/web-legacy" / name
        page = path.read_text(encoding="utf-8")
        if START in page:
            page = re.sub(re.escape(START) + ".*?" + re.escape(END), lambda m: header_logo(), page, flags=re.S)
        else:
            page, n = old.subn(lambda m: header_logo(), page)
            assert n == 1, name
        path.write_text(page, encoding="utf-8", newline="\n")
    panel = PANEL.read_text(encoding="utf-8")
    logo = header_logo().replace('class="wordmark" aria-hidden="true"', 'class="panel-brand" role="img" aria-label="PromPatch"')
    if START in panel:
        panel = re.sub(re.escape(START) + ".*?" + re.escape(END), lambda m: logo, panel, flags=re.S)
    else:
        panel, n = re.subn(r'<span class="panel-brand">PromPatch</span>', lambda m: logo, panel)
        assert n == 1, "panel.html"
    PANEL.write_text(panel, encoding="utf-8", newline="\n")


# ── PNG (크롬으로 그려요): 파비콘 16·32px, 공유 미리보기 1200×630 ──────────────

OG_TEXT = "체험단 원고, 내기 전에 가이드와 맞춰 봐요"


def shoot(html: str, out: Path, w: int, h: int, transparent: bool = False) -> None:
    import subprocess
    import tempfile
    from tests.web_legacy.test_fe import find_chrome
    chrome = find_chrome()
    if not chrome:
        raise SystemExit("크롬을 찾지 못했어요 (CHROME 환경 변수에 경로를 넣어 주세요)")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(html, encoding="utf-8")
        args = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp}/c", "--hide-scrollbars",
                "--virtual-time-budget=3000", f"--window-size={max(w, 520)},{max(h, 200)}", f"--screenshot={out}", page.as_uri()]
        if transparent:
            args.insert(1, "--default-background-color=00000000")
        subprocess.run(args, capture_output=True, timeout=120)


def pngs() -> None:
    from PIL import Image
    tmp = OUT / "_shot.png"
    icons = {ROOT / "apps/web-legacy" / "favicon-16.png": p_app(False, 16), ROOT / "apps/web-legacy" / "favicon-32.png": p_app(False, 32),
             ROOT / "apps/extension" / "icon-48.png": p_app(True, 48), ROOT / "apps/extension" / "icon-128.png": p_app(True, 128)}
    for out, icon in icons.items():
        size = int(re.search(r'width="(\d+)"', icon).group(1))
        shoot(f'<!doctype html><body style="margin:0;background:transparent">{icon}</body>', tmp, size, size, transparent=True)
        Image.open(tmp).crop((0, 0, size, size)).save(out)
    font_url = (ROOT / "apps/web-legacy" / "fonts" / "Pretendard-Bold.subset.woff2").as_uri()
    logo = re.sub(r' width="\d+" height="\d+"', ' style="height:118px;width:auto;display:block"', p_logo(), count=1)
    og = (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>'
          f'@font-face {{ font-family: P; font-weight: 700; src: url("{font_url}"); }}'
          f'body {{ margin: 0; width: 1200px; height: 630px; background: #F3F0E8; display: flex; align-items: center; }}'
          f'.sheet {{ margin-left: 96px; }}'
          f'p {{ margin: 46px 0 0 6px; font: 700 50px/1.35 P, sans-serif; color: {INK}; letter-spacing: -0.02em; }}'
          f'</style></head><body><div class="sheet">{logo}<p>{OG_TEXT}</p></div></body></html>')
    shoot(og, tmp, 1200, 630)
    Image.open(tmp).crop((0, 0, 1200, 630)).save(ROOT / "apps/web-legacy" / "og-image.png")
    tmp.unlink()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        OUT / "prompatch-wordmark.svg": wordmark(),
        OUT / "prompatch-wordmark-dark.svg": wordmark(ink=PAPER, mark=NAVY_LIGHT),   # 어두운 바탕용: 먹색 자리에 흰색
        OUT / "prompatch-symbol.svg": symbol(),
        OUT / "prompatch-symbol-dark.svg": symbol(ink=PAPER, mark=NAVY_LIGHT),
        OUT / "prompatch-p-symbol.svg": p_symbol(),                     # 새 로고 (2026-12-02)
        OUT / "prompatch-p-symbol-small.svg": p_symbol(seam=False),
        OUT / "prompatch-p-app.svg": p_app(),
        OUT / "prompatch-p-app-small.svg": p_app(False, 32),
        OUT / "prompatch-p-logo.svg": p_logo(),
        OUT / "prompatch-p-logo-dark.svg": p_logo(ink=PAPER, mark=PAPER),   # 짙은 바탕용: 초록 자리에 흰색
        ROOT / "apps/web-legacy" / "favicon.svg": p_app(False, 32),
    }
    if "--options" in sys.argv:                                  # 고르지 않은 시안은 달라고 할 때만
        files.update({
            OUT / "option-1-caret.svg": option_caret(),
            OUT / "option-2-wave.svg": wordmark(mark=RED),        # 시안은 처음 그대로
            OUT / "option-3-margin.svg": option_margin(),
            OUT / "option-1-symbol.svg": option_caret_symbol(),
            OUT / "option-2-symbol.svg": symbol(mark=RED),
            OUT / "option-3-symbol.svg": option_margin_symbol(),
        })
    for path, text in files.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print(path.relative_to(ROOT), len(text))
    update_pages()
    if "--png" in sys.argv:
        pngs()


if __name__ == "__main__":
    main()
