"""Build a local HTML copy and a userscript from a single extension source.

Usage: python3 build.py ORIGINAL_HTML [--site-url https://example.com/]
"""

import argparse
import json
import re
from pathlib import Path


root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('original_html', type=Path)
parser.add_argument('--site-url')
args = parser.parse_args()
extension = (root / "power-saving.js").read_text() + '\n' + (root / "ten-pull.js").read_text()
original = args.original_html.read_text()
pattern = re.compile(r"(<script\b[^>]*>)([\s\S]*?)(</script\s*>)", re.I)


def patch(match):
    opening, code, closing = match.groups()
    if "const STORE='human-archive-pixel-2';" not in code or "function createPending()" not in code:
        return match.group()
    tail = re.search(r"\}\)\(\);\s*$", code)
    if not tail:
        raise ValueError("Unsupported game closure")
    return opening + code[:tail.start()] + "\n" + extension + "\n" + code[tail.start():] + closing


patched = pattern.sub(patch, original)
if patched.count("function installBasicTenPull()") != 1:
    raise ValueError("Expected exactly one game script")
# The published copy uses its own URL and does not send visits to the original tracker.
patched = re.sub(r'<!-- Google Tag Manager -->[\s\S]*?<!-- End Google Tag Manager -->\s*', '', patched, count=1)
canonical = '' if not args.site_url else '<link rel="canonical" href="' + args.site_url + '">'
patched = re.sub(r'<link rel="canonical" href="[^"]*">', canonical, patched, count=1)
patched = patched.replace('href="/privacy"', 'href="https://100bcards.com/privacy"')
patched = patched.replace('href="/contact"', 'href="https://100bcards.com/contact"')
(root / "index.html").write_text(patched)
loader = (root / "userscript-loader.js").read_text()
(root / "100bcards-ten-pull.user.js").write_text(loader.replace("__EXTENSION_SOURCE__", json.dumps(extension, ensure_ascii=False)))
