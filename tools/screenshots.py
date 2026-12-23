"""Make the README's pictures from tools/card_demo.html (made-up trips).   py tools/screenshots.py

Needs Microsoft Edge and Pillow.
"""

from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PICTURES = {"card": ("", 640, 1000), "card-dark-de": ("?lang=de&dark=1", 640, 1000), "trip-dialog": ("?form=1", 640, 1000)}

(ROOT / "images").mkdir(exist_ok=True)
for name, (query, width, height) in PICTURES.items():
    out = ROOT / "images" / f"{name}.png"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        subprocess.run(
            [EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}", f"--window-size={width},{height}",
             "--force-device-scale-factor=2", "--virtual-time-budget=3000", f"--screenshot={out}",
             (ROOT / "tools/card_demo.html").as_uri() + query],
            check=True, capture_output=True, timeout=60,
        )
    picture = Image.open(out).convert("RGB")
    box = ImageChops.difference(picture, Image.new("RGB", picture.size, picture.getpixel((2, 2)))).getbbox()
    if box and name != "trip-dialog":  # cut the empty space below the card
        picture = picture.crop((0, 0, picture.width, min(picture.height, box[3] + 24)))
    picture.save(out, optimize=True)
    print(out.name, picture.size)
