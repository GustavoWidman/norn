"""Draws the zone on the readme's front page: a few records, the comment on each and
who may write it. Run from the repository root:

    python3 docs/zone.py

Writes docs/img/zone-{light,dark}.svg.
"""

from html import escape
from pathlib import Path

IMG = Path(__file__).resolve().parent / "img"

THEMES = {
    "light": {"ink": "#1f2328", "muted": "#59636e", "line": "#d1d9e0",
              "web": "#1f8a55", "mail": "#3f6fc4", "fleet": "#c8431f", "you": "#8a94a0"},
    "dark": {"ink": "#f0f6fc", "muted": "#9198a1", "line": "#3d444d",
             "web": "#3fb376", "mail": "#6b97ea", "fleet": "#ff8469", "you": "#6e7681"},
}
# owner, type, name, comment, who writes it
RECORDS = [
    ("web", "A", "s3.example.com", "norn v1 host=web-1", "web-1"),
    ("web", "A", "grafana.example.com", "norn v1 host=web-1", "web-1"),
    ("mail", "MX", "example.com", "norn v1 host=mail-1", "mail-1"),
    ("fleet", "CNAME", "coeus.example.com", "norn v1 fleet t=1794942959", "the whole fleet"),
    ("you", "CNAME", "shop.example.com", "old shop, ask first", "you"),
    ("you", "TXT", "_verify.example.com", "", "you"),
]
WIDTH, ROW, TOP = 600, 34, 34
TYPE, NAME, COMMENT, WRITER = 14, 68, 244, 480
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"
SPOKEN = (
    "six records of one cloudflare zone. two carry the comment of web-1 and only web-1 writes "
    "them. one carries mail-1's and only mail-1 writes it. one carries the fleet's, and the "
    "whole fleet shares it. one has a note a person wrote and one has no comment, and norn "
    "leaves both to you."
)


def text(x, y, content, color, weight=400, font=SANS, size=14):
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-family="{font}" font-size="{size}"'
        f' font-weight="{weight}">{escape(content)}</text>'
    )


for theme, ink in THEMES.items():
    parts = [
        text(TYPE, 18, "record", ink["muted"]),
        text(COMMENT, 18, "its comment", ink["muted"]),
        text(WRITER, 18, "who writes it", ink["muted"]),
    ]
    for line, (owner, kind, name, comment, writer) in enumerate(RECORDS):
        top, base = TOP + line * ROW, TOP + line * ROW + 21
        color, theirs = ink[owner], owner == "you"
        parts.append(
            f'<rect x="0" y="{top}" width="{WIDTH}" height="{ROW - 3}" rx="3" fill="{color}"'
            f' fill-opacity="{0.07 if theirs else 0.13}"/>'
            f'<rect x="0" y="{top}" width="4" height="{ROW - 3}" rx="2" fill="{color}"/>'
        )
        parts.append(text(TYPE, base, kind, ink["muted"], font=MONO, size=13))
        parts.append(text(NAME, base, name, ink["ink"], font=MONO, size=13))
        parts.append(text(COMMENT, base, comment or "no comment",
                          ink["muted"] if theirs else ink["ink"],
                          font=MONO if comment else SANS, size=13 if comment else 14))
        parts.append(text(WRITER, base, writer, ink["ink"], weight=600))
    height = TOP + ROW * len(RECORDS)
    (IMG / f"zone-{theme}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}"'
        f' viewBox="0 0 {WIDTH} {height}" role="img">\n<title>{escape(SPOKEN)}</title>\n'
        + "\n".join(parts) + "\n</svg>\n"
    )
print(SPOKEN)
