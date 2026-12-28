#!/usr/bin/env python3
"""
EA Hospitality Pulse — server-render the Big Reads index.

WHY THIS EXISTS
---------------
big-reads.html used to ship an empty grid plus the line "No Big Reads
published yet", and filled the grid from guides.js in the browser. Anything
that does not run JavaScript — link-preview bots (WhatsApp, LinkedIn, email
clients), RSS readers, and most AI answer engines (ChatGPT, Perplexity,
ClaudeBot) — therefore saw an EMPTY section even when seven Big Reads were
live. Same diagnosis as build_trackers.py, same fix: write the cards into the
static HTML at build time. The in-page script still runs and re-renders the
same cards from guides.js, so nothing changes for a normal browser.

Run: python3 prerender_big_reads.py   (build_site.py calls render() after guides)
"""
import os, re, json, html, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, "big-reads.html")
BASE = "https://eahospitalitypulse.com"
START, END = "<!--BR_SSR-->", "<!--/BR_SSR-->"


def load_index():
    raw = open(os.path.join(HERE, "guides.js"), encoding="utf-8").read()
    raw = raw.strip()
    raw = raw[raw.index("["): raw.rindex("]") + 1]
    return json.loads(raw)


def big_reads(index=None):
    idx = index if index is not None else load_index()
    br = [g for g in idx if (g.get("category") or "").strip().lower() == "big read"]
    br.sort(key=lambda g: g.get("updated") or "", reverse=True)
    return br


def _date(d):
    try:
        x = datetime.date.fromisoformat(d)
        return f"{x.day} {x.strftime('%b %Y')}"
    except Exception:
        return d or ""


def card(g):
    e = html.escape
    thumb = (f'<img class="thumb" src="{e(g["image"])}" alt="" loading="lazy">'
             if g.get("image") else '<div class="thumb"></div>')
    return (f'<a class="br-card" href="guides/{e(g["slug"])}">{thumb}'
            f'<div class="body"><span class="cat">Big Read</span>'
            f'<h3>{e(g["title"])}</h3><p>{e(g.get("description", ""))}</p>'
            f'<div class="meta">{_date(g.get("updated"))} · {g.get("readMins", "")} min read</div>'
            f'<div class="read">Read the Big Read →</div></div></a>')


def item_list(brs):
    return {"@context": "https://schema.org", "@type": "ItemList",
            "@id": f"{BASE}/big-reads#list", "name": "EA Hospitality Pulse Big Reads",
            "numberOfItems": len(brs),
            "itemListElement": [{"@type": "ListItem", "position": i + 1,
                                 "url": f"{BASE}/guides/{g['slug']}", "name": g["title"]}
                                for i, g in enumerate(brs)]}


def render(index=None):
    brs = big_reads(index)
    s = open(PAGE, encoding="utf-8").read()
    cards = "".join(card(g) for g in brs)
    block = START + cards + END
    if START in s:
        s = re.sub(re.escape(START) + ".*?" + re.escape(END), lambda m: block, s, count=1, flags=re.S)
    else:
        s = s.replace('<div class="grid" id="grid"></div>', f'<div class="grid" id="grid">{block}</div>', 1)
    n = len(brs)
    count = f"{n} Big Read" + ("" if n == 1 else "s") if n else ""
    s = re.sub(r'(<span class="count-note" id="count">)[^<]*(</span>)', lambda m: m.group(1) + count + m.group(2), s, count=1)
    # When Big Reads exist, ship the empty-state box with NO text: text-only
    # readers (link previews, AI crawlers, markdown converters) ignore
    # display:none and were reporting "No Big Reads published yet".
    empty_txt = "" if n else "No Big Reads published yet \u2014 check back soon."
    s = re.sub(r'<div class="empty" id="empty" style="display:[a-z]+">[^<]*</div>',
               lambda m: f'<div class="empty" id="empty" style="display:{"none" if n else "block"}">{empty_txt}</div>',
               s, count=1)
    ld = '<script type="application/ld+json" id="br-itemlist">' + json.dumps(item_list(brs), ensure_ascii=False) + '</script>'
    if 'id="br-itemlist"' in s:
        s = re.sub(r'<script type="application/ld\+json" id="br-itemlist">.*?</script>', lambda m: ld, s, count=1, flags=re.S)
    else:
        # in <body>, not <head>: build_site.polish_static_heads() only adds its
        # CollectionPage/Breadcrumb schema when the head carries no JSON-LD yet
        s = s.replace("</body>", ld + "\n</body>", 1)
    open(PAGE, "w", encoding="utf-8").write(s)
    print(f"Big Reads pre-rendered: {n}")
    return brs


# ---------------------------------------------------------------------------
# Specials: the travel guides (category: Special), grouped by country on
# specials.html. The page is static: everything between the markers is written
# here on each build, so a new Special appears without editing the page.
SPECIALS_PAGE = os.path.join(HERE, "specials.html")
SPECIAL_ORDER = ("Kenya", "Tanzania", "Zanzibar", "Uganda", "Rwanda")
SPECIAL_OTHER = "More of East Africa"


def is_special(g):
    return (g.get("category") or "").strip().lower() == "special"


def specials_by_country(index=None):
    """[(country, guides)], newest first. Empty countries are left out, and a
    guide with no recognised country goes in a last group, not missing."""
    idx = index if index is not None else load_index()
    sp = sorted((g for g in idx if is_special(g)), key=lambda g: g["title"])
    sp.sort(key=lambda g: g.get("updated") or "", reverse=True)
    groups = [(c, [g for g in sp if g.get("country") == c]) for c in SPECIAL_ORDER]
    groups.append((SPECIAL_OTHER, [g for g in sp if g.get("country") not in SPECIAL_ORDER]))
    return [(c, gs) for c, gs in groups if gs]


def _anchor(country):
    return re.sub(r"[^a-z0-9]+", "-", country.lower()).strip("-")


def _count(n):
    return f"{n} guide" + ("" if n == 1 else "s")


def special_card(g):
    e = html.escape
    thumb = (f'<img class="thumb" src="{e(g["image"])}" alt="" width="1200" height="630" loading="lazy" decoding="async">'
             if g.get("image") else '<div class="thumb"></div>')
    return (f'<a class="sp-card" href="guides/{e(g["slug"])}">{thumb}'
            f'<div class="body"><h3>{e(g["title"])}</h3><p>{e(g.get("description", ""))}</p>'
            f'<div class="meta">Updated {_date(g.get("updated"))} · {g.get("readMins", "")} min read</div>'
            f'</div></a>')


def render_specials(index=None):
    groups = specials_by_country(index)
    s = open(SPECIALS_PAGE, encoding="utf-8").read()
    jump = "".join(f'<a href="#{_anchor(c)}">{html.escape(c)} <span>{len(gs)}</span></a>' for c, gs in groups)
    body = "".join(
        f'<section id="{_anchor(c)}"><div class="section-head"><h2>{html.escape(c)}</h2>'
        f'<span class="count-note">{_count(len(gs))}</span></div>'
        f'<div class="grid">' + "".join(special_card(g) for g in gs) + "</div></section>"
        for c, gs in groups)
    items = [g for _, gs in groups for g in gs]
    ld = ('<script type="application/ld+json">' + json.dumps({
        "@context": "https://schema.org", "@type": "ItemList",
        "@id": f"{BASE}/specials#list", "name": "EA Hospitality Pulse Specials",
        "numberOfItems": len(items),
        "itemListElement": [{"@type": "ListItem", "position": i + 1,
                             "url": f"{BASE}/guides/{g['slug']}", "name": g["title"]}
                            for i, g in enumerate(items)]}, ensure_ascii=False).replace("</", "<\\/") + "</script>")
    for name, inner in (("JUMP", jump), ("SPECIALS", body), ("ITEMLIST", ld)):
        s, n = re.subn(f"<!--{name}-->.*?<!--/{name}-->",
                       lambda m: f"<!--{name}-->{inner}<!--/{name}-->", s, count=1, flags=re.S)
        if not n:
            print(f"specials.html: marker {name} missing")
    open(SPECIALS_PAGE, "w", encoding="utf-8").write(s)
    print("Specials pre-rendered:", ", ".join(f"{c}={len(gs)}" for c, gs in groups) or "none")


# ---------------------------------------------------------------------------
# Homepage: the "Latest Big Read", "More Big Reads" and "Guides & playbooks"
# blocks on index.html were also filled only by JavaScript from guides.js, so
# the most-visited page on the site showed no long-form content to link-preview
# bots and AI crawlers. Same fix: write the cards into the static HTML. The
# homepage script still re-renders them from guides.js (same markup), and
# index.html is already committed by the build Action, so this stays current.
HOME = os.path.join(HERE, "index.html")


def _fill(s, box_id, inner):
    tag = f"SSR:{box_id}"
    pat = re.compile(r'(<div[^>]*\bid="' + re.escape(box_id) + r'"[^>]*>)(?:<!--' + tag + r'-->.*?<!--/' + tag + r'-->)?(</div>)', re.S)
    return pat.subn(lambda m: m.group(1) + f"<!--{tag}-->" + inner + f"<!--/{tag}-->" + m.group(2), s, count=1)


def render_home(index=None):
    idx = index if index is not None else load_index()
    e = html.escape
    brs = big_reads(idx)
    # Specials have their own page; the homepage shows one card per country.
    guides = [g for g in idx if (g.get("category") or "").strip().lower() != "big read" and not is_special(g)]
    s = open(HOME, encoding="utf-8").read()
    done = []
    if brs:
        g = brs[0]
        hero = (f'<img class="hero" src="{e(g["image"])}" alt="" loading="eager">' if g.get("image") else "")
        latest = (f'<a class="latest br" href="guides/{e(g["slug"])}">{hero}'
                  f'<div class="lbody"><span class="lbadge">Big Read</span>'
                  f'<time>{_date(g.get("updated"))} · {g.get("readMins", "")} min read</time>'
                  f'<h3>{e(g["title"])}</h3><p>{e(g.get("description", ""))}</p>'
                  f'<span class="go">Read the Big Read →</span></div></a>')
        s, n = _fill(s, "latest-bigread-card", latest); done.append(("latest", n))
        more = "".join(
            f'<a class="gcard" href="guides/{e(x["slug"])}">'
            f'<span class="gcat" style="background:var(--gold);color:#231a06">Big Read</span>'
            f'<h3>{e(x["title"])}</h3><p>{e(x.get("description", ""))}</p>'
            f'<div class="gmeta">{_date(x.get("updated"))} · {x.get("readMins", "")} min read</div>'
            f'<div class="gread">Read the Big Read →</div></a>' for x in brs[1:4])
        s, n = _fill(s, "bigread-cards", more); done.append(("more", n))
    if guides:
        gc = "".join(
            f'<a class="gcard" href="guides/{e(x["slug"])}">'
            f'<span class="gcat">{e(x.get("category", ""))}</span>'
            f'<h3>{e(x["title"])}</h3><p>{e(x.get("description", ""))}</p>'
            f'<div class="gmeta">Updated {_date(x.get("updated"))} · {x.get("readMins", "")} min read</div>'
            f'<div class="gread">Read the guide →</div></a>' for x in guides)
        s, n = _fill(s, "guide-cards", gc); done.append(("guides", n))
    groups = specials_by_country(idx)
    if groups:
        sc = "".join(
            f'<a class="gcard spcard" href="specials#{_anchor(c)}">'
            + (f'<img src="{e(gs[0]["image"])}" alt="" width="1200" height="630" loading="lazy" decoding="async">'
               if gs[0].get("image") else "")
            + f'<h3>{e(c)}</h3><div class="gmeta">{_count(len(gs))}</div></a>' for c, gs in groups)
        s, n = _fill(s, "special-cards", sc); done.append(("specials", n))
    open(HOME, "w", encoding="utf-8").write(s)
    print("Homepage long-form pre-rendered:", ", ".join(f"{k}={'ok' if n else 'container missing'}" for k, n in done))


if __name__ == "__main__":
    render()
    render_specials()
    render_home()
