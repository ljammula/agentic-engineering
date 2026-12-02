"""Pattern flow diagrams: parse a pattern's `flow` into stages, lay them out as swimlanes, draw an SVG.

Pure functions, no I/O. build.py embeds the SVG in each unit's shell and the glyphs in each card;
src/diagram.js only moves the "current stage" mark for the later run player."""
import html
import re

ACTORS = ("person", "model", "code", "tool", "gate")  # lane order, top to bottom
ACTOR_NAMES = {"person": "Person", "model": "Model", "code": "Code", "tool": "Tool", "gate": "Gate"}
BY = {"person": "a person", "model": "the model", "code": "code", "tool": "a tool", "gate": "a gate"}

LABEL_W, NODE_W, MIN_NODE_H, GAP, LANE_PAD = 96, 148, 52, 44, 32  # LABEL_W: the HTML lane-label column beside the svg
MIN_W = 600  # every svg is at least this wide, so bands of a short flow still fill the card
LINE_CHARS, LINE_H, TEXT_PAD = 21, 13, 16
PERSON_CHARS = 16  # the ellipse is narrower at its top and bottom lines

NUMBERED = re.compile(r"\[(\d+) ([^\]]+)\]")
BRACKETED = re.compile(r"^\[([^\]]+)\]$")
ARROW = " --> "


def esc(text):
    return html.escape(str(text), quote=True)


def _numbered_stages(flow):
    return [
        {"n": int(m.group(1)), "verb": m.group(2).strip(), "line": i}
        for i, line in enumerate(flow)
        for m in NUMBERED.finditer(line)
    ]


def _fallback_verbs(line):
    """Stage names on one unnumbered line: its bracketed segments, else the segments between the ends."""
    segments = [s.strip() for s in line.split(ARROW)]
    bracketed = [BRACKETED.match(s).group(1).strip() for s in segments if BRACKETED.match(s)]
    return bracketed or segments[1:-1]


def stages(flow):
    """Ordered [{n, verb, line}]. Numbered `[n verb]` stages; with none, each unnumbered line's
    bracketed segments (else its middle segments) in order, numbered from 1."""
    numbered = _numbered_stages(flow)
    if numbered:
        return numbered
    verbs = [(verb, i) for i, line in enumerate(flow) for verb in _fallback_verbs(line)]
    return [{"n": n, "verb": verb, "line": i} for n, (verb, i) in enumerate(verbs, 1)]


def uses_fallback(flow):
    return not _numbered_stages(flow)


def chars_for(actor):
    return PERSON_CHARS if actor == "person" else LINE_CHARS


def node_height(verbs_actors):
    """One node height for a whole diagram: room for the most-wrapped label, never below MIN_NODE_H."""
    most = max((len(wrap(v, chars_for(a))) for v, a in verbs_actors), default=1)
    return max(MIN_NODE_H, most * LINE_H + TEXT_PAD)


def layout(flow, diagram):
    """{lanes, nodes, edges}: lanes are the actors used (fixed order), nodes sit in column order,
    x and y are the node's top-left corner, edges join consecutive stages."""
    parsed = stages(flow)
    actor_of = {s["n"]: diagram[str(s["n"])]["actor"] for s in parsed}
    lanes = [a for a in ACTORS if a in actor_of.values()]
    node_h = node_height((s["verb"], actor_of[s["n"]]) for s in parsed)
    lane_h = node_h + LANE_PAD
    nodes = [
        {"n": s["n"], "verb": s["verb"], "actor": actor_of[s["n"]],
         "x": GAP + i * (NODE_W + GAP),
         "y": lanes.index(actor_of[s["n"]]) * lane_h + LANE_PAD // 2}
        for i, s in enumerate(parsed)
    ]
    edges = [{"from": a["n"], "to": b["n"]} for a, b in zip(nodes, nodes[1:])]
    return {"lanes": lanes, "nodes": nodes, "edges": edges}


def title_text(lay):
    nodes = lay["nodes"]
    parts = ", ".join(f'{n["n"]} {n["verb"]} by {BY[n["actor"]]}' for n in nodes)
    return f'{len(nodes)} stage{"" if len(nodes) == 1 else "s"}: {parts}'


def wrap(text, chars=LINE_CHARS):
    """Greedy word wrap; a word longer than a line is split. Nothing is ever cut off."""
    lines, current = [], ""
    for word in text.split():
        while len(word) > chars:
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:chars])
            word = word[chars:]
        trial = f"{current} {word}".strip()
        if len(trial) <= chars:
            current = trial
        else:
            lines.append(current)
            current = word
    return lines + [current] if current else lines


def shape(actor, x, y, w, h, cls):
    """The actor's outline: person ellipse, model rounded rectangle, code sharp rectangle,
    tool rectangle with a folded corner, gate hexagon. `cls` goes on the filled shape."""
    cx, cy, cut = x + w / 2, y + h / 2, min(12, h * 0.3)
    radius = min(14, h * 0.3)
    if actor == "person":
        return f'<ellipse class="{cls}" cx="{cx:g}" cy="{cy:g}" rx="{w / 2:g}" ry="{h / 2:g}"/>'
    if actor == "model":
        return f'<rect class="{cls}" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{radius:g}"/>'
    if actor == "code":
        return f'<rect class="{cls}" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}"/>'
    if actor == "tool":
        d = f"M{x:g},{y:g}H{x + w - cut:g}L{x + w:g},{y + cut:g}V{y + h:g}H{x:g}Z"
        fold = f"M{x + w - cut:g},{y:g}V{y + cut:g}H{x + w:g}"
        return f'<path class="{cls}" d="{d}"/><path class="dg-fold" d="{fold}"/>'
    inset = min(14, h / 2)
    pts = [(x + inset, y), (x + w - inset, y), (x + w, cy), (x + w - inset, y + h), (x + inset, y + h), (x, cy)]
    return f'<polygon class="{cls}" points="{" ".join(f"{px:g},{py:g}" for px, py in pts)}"/>'


def glyph_symbols():
    """One <symbol> per actor, drawn in a 26 x 18 box with the same shapes as the diagram."""
    return "".join(
        f'<symbol id="glyph-{a}" viewBox="0 0 26 18">{shape(a, 1, 1, 24, 16, f"dg-shape dg-{a}")}</symbol>'
        for a in ACTORS
    )


def sprite():
    """The hidden sprite defined once per page; glyph() and the lane labels refer to it."""
    return f'<svg class="dg-sprite" width="0" height="0" aria-hidden="true" focusable="false">{glyph_symbols()}</svg>'


def glyph(actor, cls="dg-glyph"):
    return f'<svg class="{cls}" viewBox="0 0 26 18" aria-hidden="true" focusable="false"><use href="#glyph-{actor}"/></svg>'


def node_h_of(lay):
    return node_height((n["verb"], n["actor"]) for n in lay["nodes"])


def _size(lay):
    width = max(MIN_W, GAP + len(lay["nodes"]) * (NODE_W + GAP))
    return (width, len(lay["lanes"]) * (node_h_of(lay) + LANE_PAD))


def _band(i, width, lane_h):
    return f'<rect class="dg-band dg-band-{i % 2}" x="0" y="{i * lane_h}" width="{width}" height="{lane_h}"/>'


def _edge(a, b, uid, node_h):
    x1, y1 = a["x"] + NODE_W, a["y"] + node_h // 2
    x2, y2 = b["x"], b["y"] + node_h // 2
    mid = x1 + GAP // 2
    d = f"M{x1},{y1}H{x2}" if y1 == y2 else f"M{x1},{y1}H{mid}V{y2}H{x2}"
    return f'<path class="dg-edge" d="{d}" marker-end="url(#{uid}-arrow)"/>'


def _node(node, active, node_h):
    x, y, cx = node["x"], node["y"], node["x"] + NODE_W / 2
    lines = wrap(node["verb"], chars_for(node["actor"]))
    first = y + node_h / 2 + 4 - LINE_H / 2 * (len(lines) - 1)
    text = "".join(
        f'<tspan x="{cx:g}" y="{first + LINE_H * i:g}">{esc(t)}</tspan>' for i, t in enumerate(lines)
    )
    current = ' aria-current="step"' if node["n"] == active else ""
    return (
        f'<g class="dg-node" data-stage="{node["n"]}"{current}>'
        f'<title>{node["n"]} {esc(node["verb"])} ({ACTOR_NAMES[node["actor"]]})</title>'
        + shape(node["actor"], x, y, NODE_W, node_h, f'dg-shape dg-{node["actor"]}')
        + f'<text class="dg-num" x="{x}" y="{y - 5}">{node["n"]}</text>'
        + f'<circle class="dg-dot" cx="{cx:g}" cy="{y - 9}" r="4"/>'
        + f'<text class="dg-verb" text-anchor="middle">{text}</text></g>'
    )


def render_svg(lay, uid, active=None, scale=1):
    """The diagram as an <svg role="img">; `uid` keeps ids unique on a page; `active` marks one stage; `scale` shrinks
    the drawn size (the viewBox stays, so the drawing scales whole)."""
    width, height = _size(lay)
    node_h = node_h_of(lay)
    bands = "".join(_band(i, width, node_h + LANE_PAD) for i in range(len(lay["lanes"])))
    by_n = {n["n"]: n for n in lay["nodes"]}
    edges = "".join(_edge(by_n[e["from"]], by_n[e["to"]], uid, node_h) for e in lay["edges"])
    nodes = "".join(_node(n, active, node_h) for n in lay["nodes"])
    marker = (
        f'<marker id="{uid}-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" '
        'orient="auto"><path class="dg-arrow" d="M0,0L8,4L0,8Z"/></marker>'
    )
    return (
        f'<svg class="dg-svg" role="img" aria-labelledby="{uid}-t" viewBox="0 0 {width} {height}" '
        f'width="{round(width * scale)}" height="{round(height * scale)}" data-stages="{len(lay["nodes"])}">'
        f'<title id="{uid}-t">{esc(title_text(lay))}</title><defs>{marker}</defs>'
        + bands + edges + nodes + "</svg>"
    )


def render_labels(lay, scale=1):
    """The lane names as an HTML column beside the scrolling svg; each row is exactly one lane tall."""
    lane_h = round((node_h_of(lay) + LANE_PAD) * scale, 1)
    rows = "".join(
        f'<div class="dg-lane-row dg-band-{i % 2}" style="height:{lane_h}px">{glyph(a)}<span>{ACTOR_NAMES[a]}</span></div>'
        for i, a in enumerate(lay["lanes"])
    )
    return f'<div class="dg-labels" aria-hidden="true">{rows}</div>'


def render_diagram(unit, active=None, uid=None, scale=1):
    """The wrapped diagram for a unit (`id`, `flow`, `diagram`), or "" without a diagram: lane labels in a
    fixed column, the svg beside it in a focusable region that scrolls sideways at natural size.
    `uid` (default "dg-<id>") prefixes the svg's ids; a second copy of a unit's diagram on a page needs its own. `scale` draws it smaller."""
    if not unit.get("diagram"):
        return ""
    lay = layout(unit["flow"], unit["diagram"])
    svg = render_svg(lay, uid or "dg-" + unit["id"], active, scale)
    return (
        f'<div class="dg-wrap" style="--label-w:{LABEL_W}px">{render_labels(lay, scale)}'
        '<div class="dg-scroll" role="region" tabindex="0" '
        f'aria-label="Flow diagram of {esc(unit["id"])}, scrolls sideways">{svg}</div></div>'
    )


def render_strip(unit):
    """A card's row of tiny actor shapes in stage order, hidden from assistive technology."""
    if not unit.get("diagram"):
        return ""
    lay = layout(unit["flow"], unit["diagram"])
    return '<span class="card-actors" aria-hidden="true">' + "".join(glyph(n["actor"]) for n in lay["nodes"]) + "</span>"


def render_legend():
    items = "".join(f"<li>{glyph(a)}<span>{ACTOR_NAMES[a]}</span></li>" for a in ACTORS)
    return f'<ul class="dg-legend" aria-label="Who acts at each stage">{items}</ul>'
