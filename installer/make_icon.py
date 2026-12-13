"""Stacy Onmal AI 아이콘 생성(onmal/assets/app.ico, app.png). 다시 만들 때만 실행. (Stacy LipSync AI make_icon.py 방식)
디자인: 주황→보라 그라데이션 둥근 사각형 + 흰 말풍선 + 말풍선 안 음성 파형 막대."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "onmal" / "assets"
S = 1024


def make() -> Image.Image:
    top, bot = (255, 122, 69), (124, 77, 255)                  # #FF7A45 → #7C4DFF
    g = Image.new("RGBA", (1, S))
    for y in range(S):
        t = y / (S - 1)
        g.putpixel((0, y), tuple(int(a + (b - a) * t) for a, b in zip(top, bot)) + (255,))
    bg = g.resize((S, S))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((40, 40, S - 40, S - 40), radius=220, fill=255)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    img.paste(bg, (0, 0), mask)
    d = ImageDraw.Draw(img)
    # 말풍선(몸통 + 꼬리)
    d.rounded_rectangle((170, 220, S - 170, 720), radius=150, fill=(255, 255, 255, 250))
    d.polygon([(330, 690), (300, 870), (480, 710)], fill=(255, 255, 255, 250))
    # 파형 막대
    heights = [0.30, 0.55, 0.85, 0.50, 0.95, 0.60, 0.35]
    n, w, gap = len(heights), 44, 30
    x0 = (S - (n * w + (n - 1) * gap)) // 2
    cy = 470
    for i, h in enumerate(heights):
        hh = int(h * 330)
        x = x0 + i * (w + gap)
        d.rounded_rectangle((x, cy - hh // 2, x + w, cy + hh // 2), radius=w // 2, fill=(30, 26, 48, 255))
    shadow = img.filter(ImageFilter.GaussianBlur(2))
    return Image.alpha_composite(shadow, img)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    im = make()
    im.resize((256, 256), Image.LANCZOS).save(OUT / "app.png")
    im.save(OUT / "app.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("아이콘 생성:", OUT)
