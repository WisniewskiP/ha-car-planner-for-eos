"""Check the card in a real browser: tools/card_checks.js in tools/card_demo.html.   py tools/check_card.py

Needs Microsoft Edge. Ends with an error if a check fails.
"""

import html
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

failed = False
for lang in ("en", "de"):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        page = subprocess.run(
            [EDGE, "--headless", "--disable-gpu", f"--user-data-dir={profile}", "--virtual-time-budget=8000", "--dump-dom",
             (ROOT / "tools/card_demo.html").as_uri() + f"?check=1&lang={lang}"],
            check=True, capture_output=True, timeout=60,
        ).stdout.decode("utf-8")
    found = re.search(r'<pre id="results">(.*?)</pre>', page, re.S)
    lines = html.unescape(found[1]).splitlines() if found else ["FAILED the checks did not finish"]
    failed |= any(not line.startswith(("ok", "done")) for line in lines) or lines[-1] != "done"
    print(lang, *lines, sep="\n  ")
sys.exit(failed)
