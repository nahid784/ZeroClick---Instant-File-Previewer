"""Generate a crisp multi-resolution icon for ZeroClick."""

from pathlib import Path
from PIL import Image, ImageDraw


def draw_icon(size: int = 512) -> Image.Image:
    """Render a sleek modern dark rounded-square icon with an instant-preview eye/aperture."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(size * 0.06)
    radius = int(size * 0.22)
    box = [pad, pad, size - pad, size - pad]

    # Deep indigo-to-slate vertical gradient background masked to rounded rect
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    for y in range(pad, size - pad):
        t = (y - pad) / max(1, (size - 2 * pad))
        r = int(16 + (28 - 16) * t)
        g = int(20 + (34 - 20) * t)
        b = int(38 + (66 - 38) * t)
        gdraw.line([(pad, y), (size - pad, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
    img.paste(grad, (0, 0), mask)

    # Subtle glowing border
    draw.rounded_rectangle(box, radius=radius, outline=(99, 132, 255, 190), width=max(2, int(size * 0.022)))

    cx, cy = size // 2, size // 2

    # Subtle outer cyan glow ring
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    for i in range(6, 0, -1):
        r_ring = int(size * 0.30) + i * max(1, int(size * 0.012))
        alpha = int(14 * (7 - i) / 6)
        glow_draw.ellipse([cx - r_ring, cy - r_ring, cx + r_ring, cy + r_ring], fill=(56, 189, 248, alpha))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    # Stylized eye outline (two intersecting arcs rendered via polygon for crispness)
    eye_w = size * 0.33
    eye_h = size * 0.21
    top_pts = []
    bot_pts = []
    steps = 48
    for i in range(steps + 1):
        t = i / steps
        x = cx - eye_w + 2 * eye_w * t
        # Smooth parabolic arch
        arch = 1.0 - (2 * t - 1) ** 2
        top_pts.append((x, cy - eye_h * arch))
        bot_pts.append((x, cy + eye_h * arch))

    eye_poly = top_pts + bot_pts[::-1]
    draw.polygon(eye_poly, fill=(14, 23, 42, 235))
    draw.line(top_pts, fill=(56, 189, 248, 255), width=max(2, int(size * 0.036)), joint="curve")
    draw.line(bot_pts, fill=(129, 140, 248, 255), width=max(2, int(size * 0.036)), joint="curve")

    # Iris
    iris_r = int(size * 0.135)
    draw.ellipse(
        [cx - iris_r, cy - iris_r, cx + iris_r, cy + iris_r],
        fill=(56, 189, 248, 255),
    )

    # Inner pupil
    pupil_r = int(size * 0.068)
    draw.ellipse(
        [cx - pupil_r, cy - pupil_r, cx + pupil_r, cy + pupil_r],
        fill=(15, 23, 42, 255),
    )

    # Crisp specular highlight
    spec_r = int(size * 0.028)
    sx, sy = cx - int(size * 0.045), cy - int(size * 0.045)
    draw.ellipse([sx - spec_r, sy - spec_r, sx + spec_r, sy + spec_r], fill=(255, 255, 255, 245))

    # Small lightning/spark dot at top-right corner of the eye (symbolizing instant ZeroClick)
    ax, ay = int(size * 0.74), int(size * 0.27)
    s = int(size * 0.065)
    bolt = [
        (ax + int(s * 0.2), ay - s),
        (ax - int(s * 0.55), ay + int(s * 0.12)),
        (ax + int(s * 0.05), ay + int(s * 0.12)),
        (ax - int(s * 0.2), ay + s),
        (ax + int(s * 0.58), ay - int(s * 0.12)),
        (ax - int(s * 0.02), ay - int(s * 0.12)),
    ]
    draw.polygon(bolt, fill=(250, 204, 21, 255))

    return img


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    master = draw_icon(512)
    png_path = out_dir / "zeroclick.png"
    ico_path = out_dir / "zeroclick.ico"
    master.save(png_path, format="PNG")
    master.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Generated {png_path} and {ico_path}")


if __name__ == "__main__":
    main()
