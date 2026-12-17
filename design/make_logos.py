"""Draws the logo drafts (SVG) and a comparison picture. Run: py design/make_logos.py   (needs Microsoft Edge)

The user chose A (2026-12-17); export_brand.py turns it into the integration's brand images.
"""

from math import cos, pi, sin
from pathlib import Path
import subprocess
import tempfile

OUT = Path(__file__).resolve().parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
BLUE, LIGHT, GREEN, SUN, SLATE = "#1F6FEB", "#4DA3FF", "#2EAD5B", "#FFB300", "#37474F"


def svg(body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">{body}</svg>'


def bolt(cx: float, cy: float, k: float, colour: str) -> str:
    points = ((8, -34), (-22, 6), (-3, 6), (-8, 34), (22, -8), (3, -8))
    return f'<polygon points="{" ".join(f"{cx + x * k:.1f},{cy + y * k:.1f}" for x, y in points)}" fill="{colour}"/>'


def car(cx: float, cy: float, k: float, body: str, window: str) -> str:
    """A car from the front, about 120 wide and 92 high at k = 1."""
    return (
        f'<g transform="translate({cx} {cy}) scale({k})">'
        f'<rect x="-52" y="22" width="22" height="26" rx="7" fill="{body}"/><rect x="30" y="22" width="22" height="26" rx="7" fill="{body}"/>'
        f'<path d="M-34 -44 H34 a12 12 0 0 1 11 8 L55 -8 a14 14 0 0 1 5 11 V24 a10 10 0 0 1 -10 10 H-50 a10 10 0 0 1 -10 -10 V3 '
        f'a14 14 0 0 1 5 -11 L-45 -36 a12 12 0 0 1 11 -8 Z" fill="{body}"/>'
        f'<path d="M-30 -32 H30 a4 4 0 0 1 4 3 L41 -10 H-41 L-34 -29 a4 4 0 0 1 4 -3 Z" fill="{window}"/>'
        f'<circle cx="-40" cy="11" r="8" fill="{window}"/><circle cx="40" cy="11" r="8" fill="{window}"/></g>'
    )


def calendar() -> str:
    """A: the car in a calendar."""
    out = f'<rect x="22" y="38" width="212" height="196" rx="28" fill="{BLUE}"/>'
    out += '<path d="M38 92 H218 V206 a12 12 0 0 1 -12 12 H50 a12 12 0 0 1 -12 -12 Z" fill="#fff"/>'
    for x in (78, 178):
        out += f'<rect x="{x - 9}" y="18" width="18" height="42" rx="9" fill="{LIGHT}" stroke="#fff" stroke-width="5"/>'
    return svg(out + car(128, 155, 1.05, SLATE, "#fff") + bolt(128, 164, 0.5, SUN))


def route() -> str:
    """B: the way from home to the goal; the goal's pin carries the charge."""
    out = (f'<path d="M118 226 H196 C236 226 236 190 190 186" fill="none" stroke="{LIGHT}" stroke-width="18" '
           'stroke-linecap="round" stroke-dasharray="1 27"/>')
    out += f'<path d="M22 206 L58 174 L94 206 V232 a8 8 0 0 1 -8 8 H30 a8 8 0 0 1 -8 -8 Z" fill="{SLATE}" stroke="#fff" stroke-width="5"/>'
    out += (f'<path d="M160 176 C118 122 100 104 100 76 a60 60 0 0 1 120 0 C220 104 202 122 160 176 Z" fill="{BLUE}"/>'
            '<circle cx="160" cy="76" r="41" fill="#fff"/>')
    return svg(out + bolt(160, 76, 0.95, SUN))


def gauge() -> str:
    """C: a ring that is clock and charge level at once, 80 % full."""
    def at(share: float) -> str:
        angle = 2 * pi * share - pi / 2
        return f"{128 + 98 * cos(angle):.1f} {128 + 98 * sin(angle):.1f}"
    out = f'<circle cx="128" cy="128" r="98" fill="none" stroke="{LIGHT}" stroke-opacity=".28" stroke-width="24"/>'
    out += f'<path d="M{at(0)} A98 98 0 1 1 {at(0.8)}" fill="none" stroke="{GREEN}" stroke-width="24" stroke-linecap="round"/>'
    x, y = at(0.8).split()
    out += f'<circle cx="{x}" cy="{y}" r="21" fill="#fff" stroke="{GREEN}" stroke-width="10"/>'
    return svg(out + car(128, 130, 0.98, BLUE, "#fff"))


LOGOS = {
    "a-calendar": ("A  Calendar with car", calendar()),
    "b-route": ("B  Route to a charged goal", route()),
    "c-gauge": ("C  Clock and charge ring", gauge()),
}

if __name__ == "__main__":
    rows = ""
    for name, (title, code) in LOGOS.items():
        (OUT / f"{name}.svg").write_text(code, encoding="utf8", newline="\n")
        sizes = "".join(f'<span style="width:{s}px;height:{s}px">{code}</span>' for s in (180, 64, 40, 24))
        rows += f'<h2>{title}</h2><div class="r"><div class="p l">{sizes}</div><div class="p d">{sizes}</div></div>'
    page = (
        '<!doctype html><meta charset="utf8"><style>body{margin:24px;font:16px Segoe UI,sans-serif;background:#eee}'
        "h2{font-size:18px;margin:14px 0 8px}.r{display:flex;gap:16px}.p{display:flex;gap:22px;align-items:center;"
        "padding:20px;border-radius:12px}.l{background:#fff}.d{background:#1c1c1c}span{display:block}</style>" + rows
    )
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        html = Path(tmp, "p.html")
        html.write_text(page, encoding="utf8")
        subprocess.run(
            [EDGE, "--headless", "--disable-gpu", f"--user-data-dir={tmp}\\profile", "--hide-scrollbars",
             "--window-size=940,850", f"--screenshot={OUT / 'preview.png'}", html.as_uri()],
            check=True, capture_output=True, timeout=60,
        )
