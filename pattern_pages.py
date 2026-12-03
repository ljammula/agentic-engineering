"""Render one pattern as a small static page (no script), so a single pattern can be shared as a URL."""
import html

FAVICON_HREF = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E"
    "%3Crect width='16' height='16' rx='3' fill='%230d1117'/%3E"
    "%3Cpath d='M3 12V8h2v4zm4 0V5h2v7zm4 0V3h2v9z' fill='%2379c0ff'/%3E%3C/svg%3E"
)
SITE_NAME = "Agentic engineering, measured"
HUB_LINK_TEXT = "Open in the hub: concept, quiz, recorded run and measured results"


def esc(text):
    return html.escape(str(text), quote=True)


def _head(entry, site_url):
    title = esc(f'{entry["title"]} - {SITE_NAME}')
    summary = esc(entry.get("summary") or "")
    url = esc(f'{site_url}p/{entry["id"]}.html')
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="color-scheme" content="light dark">\n'
        f"<title>{title}</title>\n"
        f'<meta name="description" content="{summary}">\n'
        f'<link rel="icon" href="{FAVICON_HREF}">\n'
        '<meta property="og:type" content="website">\n'
        f'<meta property="og:title" content="{title}">\n'
        f'<meta property="og:description" content="{summary}">\n'
        f'<meta property="og:url" content="{url}">\n'
        f'<meta property="og:image" content="{esc(site_url)}og.png">\n'
        '<meta property="og:image:width" content="1200">\n'
        '<meta property="og:image:height" content="630">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
        '<link rel="stylesheet" href="../style.css">\n</head>\n'
    )


def _section(heading, body):
    return f"<section><h2>{esc(heading)}</h2>{body}</section>\n"


def _text_sections(entry):
    """Problem, Flow, Use it when, Not for and Cost, each only when the pattern has it."""
    out = []
    if entry.get("problem"):
        out.append(_section("Problem", f'<p>{esc(entry["problem"])}</p>'))
    if entry.get("flow"):
        items = "".join(f"<li>{esc(line)}</li>" for line in entry["flow"])
        out.append(_section("Flow", f"<ol>{items}</ol>"))
    for key, heading in (("use_when", "Use it when"), ("not_for", "Not for"), ("cost", "Cost")):
        if entry.get(key):
            out.append(_section(heading, f"<p>{esc(entry[key])}</p>"))
    return out


def _reference(ref):
    meta = ", ".join(esc(ref[k]) for k in ("kind", "year") if ref.get(k))
    suffix = f' <span class="muted">({meta})</span>' if meta else ""
    return f'<li><a href="{esc(ref["url"])}" rel="noopener">{esc(ref["title"])}</a>{suffix}</li>'


def _references(entry):
    refs = entry.get("references") or []
    if not refs:
        return []
    return [_section("References", '<ul class="linklist">' + "".join(_reference(r) for r in refs) + "</ul>")]


def render(entry, site_url):
    """The complete HTML document for one pattern; `site_url` ends with a slash."""
    parts = [
        _head(entry, site_url),
        '<body>\n<main class="pattern-page">\n',
        '<p><a href="../index.html#map">All patterns</a></p>\n',
        f'<h1>{esc(entry["title"])}</h1>\n',
    ]
    if entry.get("summary"):
        parts.append(f'<p class="unit-summary">{esc(entry["summary"])}</p>\n')
    parts += _text_sections(entry)
    parts += _references(entry)
    parts.append(f'<p><a class="hub-link" href="../index.html#u-{esc(entry["id"])}">{esc(HUB_LINK_TEXT)}</a></p>\n')
    parts.append("</main>\n</body>\n</html>\n")
    return "".join(parts)
