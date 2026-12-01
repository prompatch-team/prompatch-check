"""사진 확인 시험에 쓰는 그림을 그려서 만들어요. 전부 코드로 그려서 지어낸 것이에요 (실제 사진·실제 글이 아니에요).

    python samples/photos/make_photos.py            # 이 폴더의 그림을 다시 만들어요

- Pillow가 있어야 해요 (다시 만들 때만. 시험은 만들어 둔 파일을 그대로 써요).
- 한글 글꼴은 컴퓨터에 있는 것을 써요. 다른 글꼴이면 그림의 바이트가 달라질 수 있어요 (시험은 바이트를 보지 않아요).
- 얼굴과 차 번호는 도형으로 그렸어요. 진짜 사진으로 보는 시험은 저장소에 넣지 않아요.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = (r"C:\Windows\Fonts\malgunbd.ttf", r"C:\Windows\Fonts\malgun.ttf", "/System/Library/Fonts/AppleSDGothicNeo.ttc",
         "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf")
DISCLOSURE = "업체로부터 제품을 제공받아 작성했어요"       # 지어낸 협찬 문구


def font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONTS:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    sys.exit("한글 글꼴을 찾지 못했어요. FONTS에 글꼴 경로를 더해 주세요.")


def centered(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], text: str, size: int, fill) -> None:
    f = font(size)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=f)
    x = box[0] + (box[2] - box[0] - (right - left)) / 2 - left
    y = box[1] + (box[3] - box[1] - (bottom - top)) / 2 - top
    draw.text((x, y), text, font=f, fill=fill)


def scene(size: tuple[int, int], sky, ground) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """글자 없는 그림의 바탕: 하늘, 땅, 해."""
    img = Image.new("RGB", size, sky)
    d = ImageDraw.Draw(img)
    d.rectangle((0, size[1] * 2 // 3, size[0], size[1]), fill=ground)
    d.ellipse((size[0] - 150, 40, size[0] - 60, 130), fill=(250, 214, 90))
    return img, d


def banner_clear() -> Image.Image:
    img = Image.new("RGB", (860, 180), (255, 247, 230))
    d = ImageDraw.Draw(img)
    d.rectangle((6, 6, 853, 173), outline=(120, 80, 20), width=3)
    centered(d, (0, 0, 860, 180), DISCLOSURE, 40, (40, 30, 10))
    return img


def banner_faint() -> Image.Image:
    """글자색이 바탕과 거의 같은 배너 (공정위 점검 자료의 "배경과 구별하기 어려운 흐릿한 이미지")."""
    img = Image.new("RGB", (860, 180), (246, 246, 246))
    centered(ImageDraw.Draw(img), (0, 0, 860, 180), DISCLOSURE, 22, (234, 234, 234))
    return img.filter(ImageFilter.GaussianBlur(1.2))


def sticker_disclosure() -> Image.Image:
    img = Image.new("RGB", (240, 240), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.ellipse((10, 10, 230, 230), fill=(255, 226, 120), outline=(90, 60, 0), width=5)
    centered(d, (0, 0, 240, 170), "협찬", 64, (60, 40, 0))
    centered(d, (0, 120, 240, 220), "제공받았어요", 26, (60, 40, 0))
    return img


def sticker_plain() -> Image.Image:
    img = Image.new("RGB", (200, 200), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.polygon([(100, 15), (125, 75), (190, 80), (140, 122), (158, 188), (100, 150), (42, 188), (60, 122), (10, 80), (75, 75)], fill=(255, 150, 170))
    return img


def photo_plain() -> Image.Image:
    img, d = scene((800, 600), (168, 208, 240), (120, 170, 110))
    d.polygon([(120, 400), (300, 180), (480, 400)], fill=(110, 110, 130))        # 산
    d.rectangle((560, 300, 700, 400), fill=(200, 120, 90))                       # 집
    d.polygon([(545, 300), (630, 230), (715, 300)], fill=(150, 70, 60))
    return img


def photo_sign() -> Image.Image:
    """간판 글자가 든 그림 (협찬 표시는 아니에요)."""
    img, d = scene((800, 600), (200, 220, 240), (150, 150, 150))
    d.rectangle((180, 200, 620, 400), fill=(235, 225, 205), outline=(90, 70, 50), width=4)
    d.rectangle((240, 130, 560, 200), fill=(60, 80, 120))
    centered(d, (240, 130, 560, 200), "시험카페", 44, (255, 255, 255))
    d.rectangle((360, 290, 440, 400), fill=(120, 80, 50))
    return img


def photo_face() -> Image.Image:
    """도형으로 그린 얼굴."""
    img, d = scene((600, 600), (230, 235, 240), (200, 200, 190))
    d.ellipse((170, 110, 430, 400), fill=(250, 220, 190), outline=(90, 60, 40), width=4)
    d.ellipse((235, 210, 265, 240), fill=(40, 30, 30))
    d.ellipse((335, 210, 365, 240), fill=(40, 30, 30))
    d.arc((245, 270, 355, 350), 20, 160, fill=(150, 50, 50), width=6)
    d.pieslice((160, 70, 440, 300), 180, 360, fill=(50, 40, 40))
    d.rectangle((230, 400, 370, 600), fill=(90, 120, 170))
    return img


def photo_plate() -> Image.Image:
    """도형으로 그린 차와 지어낸 번호판."""
    img, d = scene((800, 500), (190, 215, 235), (110, 110, 115))
    d.rounded_rectangle((170, 200, 630, 360), 30, fill=(60, 110, 170))
    d.rounded_rectangle((250, 130, 550, 220), 30, fill=(90, 140, 200))
    d.ellipse((220, 320, 310, 410), fill=(30, 30, 30))
    d.ellipse((490, 320, 580, 410), fill=(30, 30, 30))
    d.rectangle((320, 285, 480, 335), fill=(255, 255, 255), outline=(20, 20, 20), width=3)
    centered(d, (320, 285, 480, 335), "00가 0000", 28, (20, 20, 20))
    return img


def photo_tall() -> Image.Image:
    """창보다 긴 세로 그림 (나눠 찍어 이어 붙이는 시험). 맨 아래에만 협찬 문구가 있어요."""
    img = Image.new("RGB", (600, 1500), (245, 240, 230))
    d = ImageDraw.Draw(img)
    for i, color in enumerate(((230, 120, 110), (240, 190, 90), (120, 180, 140), (110, 150, 210), (170, 130, 200))):
        d.rectangle((40, 40 + i * 270, 560, 270 + i * 270), fill=color)
    d.rectangle((40, 1390, 560, 1470), fill=(255, 255, 255), outline=(60, 60, 60), width=3)
    centered(d, (40, 1390, 560, 1470), "소정의 원고료를 지원받았어요", 30, (30, 30, 30))
    return img


PICTURES = {
    "banner-clear.jpg": banner_clear, "banner-faint.jpg": banner_faint, "sticker-disclosure.jpg": sticker_disclosure,
    "sticker-plain.jpg": sticker_plain, "photo-plain.jpg": photo_plain, "photo-sign.jpg": photo_sign,
    "photo-face.jpg": photo_face, "photo-plate.jpg": photo_plate, "photo-tall.jpg": photo_tall,
}


def main() -> int:
    for name, draw in PICTURES.items():
        draw().save(HERE / name, "JPEG", quality=82, optimize=True)
        print(f"{name}\t{(HERE / name).stat().st_size:,}바이트")
    return 0


if __name__ == "__main__":
    sys.exit(main())
