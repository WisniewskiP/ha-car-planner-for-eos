"""Exports the chosen logo (A, the calendar) as PNGs into custom_components/eos_car_planner/brand.

Run: py design/export_brand.py   (needs Pillow and Microsoft Edge)
"""
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
BRAND = HERE.parent / "custom_components" / "eos_car_planner" / "brand"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def render(body: str, w: int, h: int) -> Image.Image:
    """HTML → transparent RGBA image, trimmed to its content."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page, png = Path(tmp, "p.html"), Path(tmp, "p.png")
        page.write_text(f'<!doctype html><meta charset="utf8"><style>body{{margin:0}}</style>{body}', encoding="utf8")
        subprocess.run([EDGE, "--headless", "--disable-gpu", f"--user-data-dir={tmp}\\profile", "--hide-scrollbars",
                        "--default-background-color=00000000", f"--window-size={w},{h}",
                        f"--screenshot={png}", page.as_uri()], check=True, capture_output=True, timeout=60)
        img = Image.open(png).convert("RGBA")
        img.load()
    return img.crop(img.getbbox())


def save(img: Image.Image, name: str, height: int) -> None:
    for suffix, h in (("", height), ("@2x", 2 * height)):
        out = img.resize((round(img.width * h / img.height), h), Image.LANCZOS)
        out.save(BRAND / f"{name}{suffix}.png", optimize=True)


BRAND.mkdir(exist_ok=True)
drawing = (HERE / "a-calendar.svg").read_text(encoding="utf8")

icon = render(f'<div style="width:1024px;height:1024px">{drawing}</div>', 1024, 1024)
side = max(icon.size)
square = Image.new("RGBA", (side, side))
square.paste(icon, ((side - icon.width) // 2, (side - icon.height) // 2))
save(square, "icon", 256)

for name, colour in (("logo", "#37474F"), ("dark_logo", "#ECEFF1")):
    html = (f'<div style="display:flex;align-items:center;gap:40px;width:4400px"><div style="width:800px;flex:none">{drawing}</div>'
            f'<div style="font:600 300px Segoe UI,sans-serif;color:{colour};white-space:nowrap;padding-top:60px">'
            'Car <span style="color:#1F6FEB">Planner</span> for EOS</div></div>')
    save(render(html, 4400, 900), name, 200)
