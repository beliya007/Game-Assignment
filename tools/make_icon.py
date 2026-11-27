"""生成应用图标 ``assets/icon.ico``（可选工具，产物已随仓库提供）。

用法::

    python tools/make_icon.py

需要 Pillow（仅生成图标时用，运行与打包都不依赖它）：

    pip install pillow
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

# 与 app/ui/theme.py 同一套游戏色板
BG_TOP = (18, 57, 49)
BG_BOTTOM = (7, 26, 25)
MARIGOLD = (242, 179, 61)
MARIGOLD_BRIGHT = (255, 208, 105)
CORAL_TOP = (255, 128, 88)
CORAL_BOTTOM = (179, 49, 27)
CREAM = (247, 232, 201)
BEZEL = (14, 42, 38)
BEZEL_EDGE = (42, 74, 65)


def render(size: int) -> Image.Image:
    """深青底 + 珊瑚抢答键 + 金色跑马灯 + 奶油麦克风。"""
    scale = 4
    big = size * scale
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))

    radius = int(big * 0.22)
    gradient = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(gradient)
    for y in range(big):
        ratio = y / max(1, big - 1)
        color = tuple(
            int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * ratio) for i in range(3)
        )
        gdraw.line([(0, y), (big, y)], fill=color + (255,))
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, big - 1, big - 1], radius, fill=255)
    image.paste(gradient, (0, 0), mask)

    draw = ImageDraw.Draw(image)
    cx = big / 2
    cy = big / 2

    # 跑马灯
    bulb_ring = big * 0.37
    bulb_r = big * 0.024
    for index in range(12):
        angle = index * math.tau / 12 - math.pi / 2
        x = cx + math.cos(angle) * bulb_ring
        y = cy + math.sin(angle) * bulb_ring
        color = MARIGOLD_BRIGHT if index % 3 == 0 else MARIGOLD
        draw.ellipse(
            [x - bulb_r, y - bulb_r, x + bulb_r, y + bulb_r],
            fill=color + (255,),
        )

    # 深色键座
    bezel_r = big * 0.32
    draw.ellipse(
        [cx - bezel_r, cy - bezel_r, cx + bezel_r, cy + bezel_r],
        fill=BEZEL + (255,),
        outline=BEZEL_EDGE + (255,),
        width=max(2, int(big * 0.008)),
    )

    # 珊瑚圆顶
    face_r = big * 0.265
    face = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(face)
    for y in range(int(cy - face_r), int(cy + face_r)):
        ratio = (y - (cy - face_r)) / max(1, 2 * face_r)
        color = tuple(
            int(CORAL_TOP[i] + (CORAL_BOTTOM[i] - CORAL_TOP[i]) * ratio)
            for i in range(3)
        )
        fdraw.line([(0, y), (big, y)], fill=color + (255,))
    face_mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(face_mask).ellipse(
        [cx - face_r, cy - face_r, cx + face_r, cy + face_r], fill=255
    )
    image.paste(face, (0, 0), face_mask)
    draw = ImageDraw.Draw(image)
    draw.ellipse(
        [cx - face_r, cy - face_r, cx + face_r, cy + face_r],
        outline=(255, 231, 198, 230),
        width=max(2, int(big * 0.008)),
    )

    # 奶油麦克风
    capsule_w = big * 0.105
    capsule_h = big * 0.17
    top = big * 0.28
    draw.rounded_rectangle(
        [cx - capsule_w / 2, top, cx + capsule_w / 2, top + capsule_h],
        radius=capsule_w / 2,
        fill=CREAM + (255,),
    )
    arc_w = big * 0.18
    arc_top = top + capsule_h * 0.42
    arc_bottom = top + capsule_h + big * 0.065
    draw.arc(
        [cx - arc_w / 2, arc_top, cx + arc_w / 2, arc_bottom],
        start=0,
        end=180,
        fill=CREAM + (255,),
        width=max(2, int(big * 0.032)),
    )
    draw.line(
        [(cx, arc_bottom - big * 0.008), (cx, arc_bottom + big * 0.05)],
        fill=CREAM + (255,),
        width=max(2, int(big * 0.032)),
    )
    base_w = big * 0.15
    draw.line(
        [
            (cx - base_w / 2, arc_bottom + big * 0.05),
            (cx + base_w / 2, arc_bottom + big * 0.05),
        ],
        fill=CREAM + (255,),
        width=max(2, int(big * 0.032)),
    )

    return image.resize((size, size), Image.LANCZOS)


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = [render(size) for size in sizes]
    ico = ASSETS / "icon.ico"
    images[-1].save(ico, format="ICO", sizes=[(s, s) for s in sizes])
    images[-1].save(ASSETS / "icon.png")
    total = sum(p.stat().st_size for p in ASSETS.glob("icon.*"))
    print(f"已生成 {ico}（{total / 1024:.0f} KB，含 {len(sizes)} 种尺寸）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
