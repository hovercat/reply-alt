"""The first look: a picture of the rendered page, as a person sees it before reading a word."""

import base64
import pathlib
import subprocess
import tempfile

from markdown_it import MarkdownIt

CSS = """body{font:16px/1.5 sans-serif;color:#1f2328;margin:20px}
pre{background:#f6f8fa;padding:14px;border-radius:6px;font:14px/1.45 monospace;white-space:pre-wrap;overflow-wrap:anywhere}
code{font-family:monospace;background:#eff1f3;padding:2px 4px}pre code{padding:0;background:none}
h1,h2{border-bottom:1px solid #d1d9e0;padding-bottom:6px}
table{border-collapse:collapse}td,th{border:1px solid #d1d9e0;padding:6px 12px}"""

# question -> (what to ask, what the reader thinks if the answer is no)
AT_A_GLANCE = {
    "scene": ("At a glance, can this reader tell which program or place the first example shows?", "can't tell what the example shows"),
    "who": ("Can this reader tell which lines of the example a person typed and which are the answer?", "can't tell who says what in the example"),
    "focus": ("Does the most important part of the example stand out from the text around it?", "nothing stands out in the example"),
}
WRAPS_AT = 50  # characters of code that fit next to an open editor or on a phone


def picture(markdown, width=560, height=800):
    """The first screen of the page as base64 PNG, close to how GitHub shows it."""
    with tempfile.TemporaryDirectory() as tmp:
        page, png = pathlib.Path(tmp, "page.html"), pathlib.Path(tmp, "page.png")
        page.write_text(f"<meta charset=utf-8><style>{CSS}</style>" + MarkdownIt().enable("table").render(markdown))
        subprocess.run(
            ["firefox", "--headless", "--no-remote", "--profile", tmp, "--window-size", f"{width},{height}",
             "--screenshot", str(png), page.as_uri()],
            capture_output=True, timeout=40, check=True, stdin=subprocess.DEVNULL)
        return base64.b64encode(png.read_bytes()).decode()


def wrapping_lines(bits):
    """Jev doesn't notice wrapped lines, so count characters. Single commands may be long."""
    return [(bit.line + i, line) for bit in bits if bit.kind == "code" and "\n" in bit.text
            for i, line in enumerate(bit.text.split("\n"), 1) if len(line) > WRAPS_AT]
