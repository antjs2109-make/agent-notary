"""SVG badge rendering.

A badge is the portable, low-effort way a directory shows that a peer held a
receipt: it carries the verdict, the counts and the expiry, and links to the
receipt itself. No image service, no tracking pixel.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

__all__ = ["badge_svg", "embed_html"]

_COLOURS = {
    "pass": ("#0b6b3a", "#e6f4ec"),
    "pass_with_skips": ("#7a4a00", "#fdf1dc"),
    "fail": ("#8a1c1c", "#fbe7e7"),
    "unknown": ("#3d3d3d", "#eeeeee"),
}

_LABELS = {
    "pass": "verified",
    "pass_with_skips": "verified with skips",
    "fail": "checks failed",
    "unknown": "not checked",
}


def badge_svg(verdict: str, passed: int, total: int, skipped: int, expires: str, subject_host: str) -> str:
    fg, bg = _COLOURS.get(verdict, _COLOURS["unknown"])
    label = _LABELS.get(verdict, _LABELS["unknown"])
    detail = f"{passed}/{total} checks"
    if skipped:
        detail += f" · {skipped} skipped"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="360" height="56" viewBox="0 0 360 56" role="img" aria-label="Agent Notary: {escape(label)} for {escape(subject_host)}. {escape(detail)}. Expires {escape(expires)}.">
  <title>Agent Notary: {escape(label)} — {escape(subject_host)} — {escape(detail)}</title>
  <rect x="0.5" y="0.5" width="359" height="55" rx="8" fill="{bg}" stroke="{fg}" stroke-width="1"/>
  <circle cx="28" cy="28" r="9" fill="{fg}"/>
  <path d="M23.5 28.5 L27 32 L33 24.5" fill="none" stroke="{bg}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="46" y="24" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif" font-size="14" font-weight="600" fill="{fg}">Agent Notary · {escape(label)}</text>
  <text x="46" y="42" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif" font-size="12" fill="{fg}" opacity="0.85">{escape(subject_host)} · {escape(detail)} · expires {escape(expires)}</text>
</svg>
"""


def embed_html(receipt_url: str, badge_url: str, alt: str) -> str:
    return (
        f'<a href="{escape(receipt_url)}" rel="noopener">'
        f'<img src="{escape(badge_url)}" alt="{escape(alt)}" width="360" height="56" loading="lazy">'
        f"</a>"
    )
