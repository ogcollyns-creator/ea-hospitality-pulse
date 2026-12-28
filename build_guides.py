#!/usr/bin/env python3
"""
Build evergreen guides from guides-src/*.md into guides/*.html + guides.js.

Guides are deliberately NOT editions:
  - schema.org Article, not NewsArticle (no time-sensitivity signal to Google)
  - an "Updated" date, not a "Published" one, so refreshing a guide is a positive
  - stable slugs, so a guide keeps its URL and accumulated ranking across rewrites

Called by build_site.py. Safe to run standalone for testing.
"""
import os, re, json, html, datetime
from build_site import author_node as BS_AUTHOR, AUTHOR_BYLINE as BS_BYLINE
from build_site import share_widget_html

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "guides-src")
OUT = os.path.join(HERE, "guides")

_cfg_path = os.path.join(HERE, "site_config.json")
try:
    _CFG = json.load(open(_cfg_path, encoding="utf-8"))
except Exception:
    _CFG = {}
BASE = (_CFG.get("base") or "https://eahospitalitypulse.com").rstrip("/")
CHANNELS = _CFG.get("channels") or {}


# ---------------------------------------------------------------- markdown
def _inline(t):
    """Inline markdown -> HTML. Escapes first, so source text can't inject markup."""
    t = html.escape(t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)",
               r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
    t = re.sub(r"\*\*([^*\n]+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\w)\*([^*\n]+?)\*(?!\w)", r"<em>\1</em>", t)
    t = re.sub(r"`([^`\n]+?)`", r"<code>\1</code>", t)
    return t


def render_md(md):
    """Compact block-level markdown renderer: headings, lists, tables, quotes, rules."""
    out, lines, i = [], md.split("\n"), 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()

        if not s:
            i += 1
            continue

        # horizontal rule
        if re.fullmatch(r"-{3,}|\*{3,}", s):
            out.append("<hr>")
            i += 1
            continue

        # headings
        m = re.match(r"^(#{2,4})\s+(.*)$", s)
        if m:
            lvl = len(m.group(1))
            text = _inline(m.group(2))
            anchor = re.sub(r"[^a-z0-9]+", "-", m.group(2).lower()).strip("-")
            out.append(f'<h{lvl} id="{anchor}">{text}</h{lvl}>')
            i += 1
            continue

        # table (needs a header row then a |---| separator)
        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            def cells(row):
                return [c.strip() for c in row.strip().strip("|").split("|")]
            head = cells(s)
            i += 2
            body = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                body.append(cells(lines[i]))
                i += 1
            th = "".join(f"<th>{_inline(c)}</th>" for c in head)
            tr = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in body)
            out.append(f'<div class="tw"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>')
            continue

        # blockquote
        if s.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote>" + _inline(" ".join(buf)) + "</blockquote>")
            continue

        # lists
        if re.match(r"^[-*]\s+", s) or re.match(r"^\d+\.\s+", s):
            ordered = bool(re.match(r"^\d+\.\s+", s))
            pat = r"^\d+\.\s+" if ordered else r"^[-*]\s+"
            items = []
            while i < len(lines) and re.match(pat, lines[i].strip()):
                items.append(_inline(re.sub(pat, "", lines[i].strip())))
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{x}</li>" for x in items) + f"</{tag}>")
            continue

        # ---- figures -------------------------------------------------------
        # Added 24 Dec 2026, and now load-bearing: DO NOT remove this block or
        # restore this file from a copy that predates it.
        #
        # _inline() escapes the source before it touches anything, and handles
        # only links, bold, italic and code. It has no image case. For the
        # first 98 guides that did not matter, because every one was a Big Read
        # carrying a single hero and no pictures in the body. The two "Special"
        # travel guides published on 24 December carry six photographs each. On
        # the unpatched renderer those twelve lines printed to the page as raw
        # markdown, brackets, path and all.
        #
        # So: a line that is nothing but an image becomes a <figure>, and an
        # italic line directly beneath it becomes its <figcaption>. A relative
        # src gets the same "../" the hero gets, because guides are served from
        # guides/. alt and src are escaped, so the renderer keeps the
        # no-injection property the rest of it relies on.
        #
        # Twelve published figures depend on this. Reverting it does not fail
        # the build, fail the hero gate or raise anything in CI. It silently
        # turns both pages back into visible markdown.
        # figure: a standalone image line, optionally followed by an italic caption
        m = re.match(r"^!\[([^\]]*)\]\(([^)\s]+)\)$", s)
        if m:
            alt, src = html.escape(m.group(1)), html.escape(m.group(2))
            if not src.startswith(("http://", "https://", "../")):
                src = "../" + src.lstrip("/")
            i += 1
            cap = ""
            while i < len(lines) and not lines[i].strip():
                i += 1
            if i < len(lines):
                c = re.fullmatch(r"\*([^*].*[^*])\*", lines[i].strip())
                if c:
                    cap = f"<figcaption>{_inline(c.group(1))}</figcaption>"
                    i += 1
            out.append(f'<figure class="fig"><img src="{src}" alt="{alt}" loading="lazy">{cap}</figure>')
            continue

        # paragraph (consume until blank line)
        buf = []
        while i < len(lines) and lines[i].strip() and not re.match(
                r"^(#{2,4}\s|[-*]\s|\d+\.\s|>|\|)", lines[i].strip()) and not re.fullmatch(
                r"-{3,}|\*{3,}", lines[i].strip()):
            buf.append(lines[i].strip())
            i += 1
        if buf:
            out.append("<p>" + _inline(" ".join(buf)) + "</p>")
    return "\n".join(out)


# ---------------------------------------------------------------- specials
# Travel guides (category: Special) are grouped by country on /specials. Put
# `country: Kenya` in the frontmatter to set the group. Without that line, the
# first country or place named in the slug, then in the title, decides it.
SPECIAL_COUNTRIES = ("Kenya", "Tanzania", "Zanzibar", "Uganda", "Rwanda")
_PLACES = {
    "Kenya": ("kenya", "nairobi", "maasai mara", "amboseli", "diani", "laikipia",
              "samburu", "tsavo", "lamu", "watamu", "malindi", "mombasa", "naivasha"),
    "Tanzania": ("tanzania", "serengeti", "ngorongoro", "tarangire", "ruaha", "nyerere",
                 "selous", "mahale", "katavi", "arusha", "kilimanjaro", "dar es salaam"),
    "Zanzibar": ("zanzibar", "stone town", "nungwi", "kendwa", "paje", "jambiani",
                 "pemba", "matemwe", "michamvi"),
    "Uganda": ("uganda", "bwindi", "kibale", "queen elizabeth", "murchison", "kidepo",
               "mgahinga", "kampala", "entebbe", "jinja", "fort portal"),
    "Rwanda": ("rwanda", "kigali", "volcanoes national park", "akagera", "nyungwe",
               "lake kivu", "gisenyi", "musanze"),
}


def special_country(meta, slug, title):
    """The /specials group for a guide, or "" when nothing identifies one."""
    named = meta.get("country", "").strip().lower()
    for c in SPECIAL_COUNTRIES:
        if named == c.lower():
            return c
    for text in (slug.replace("-", " "), title):
        hits = [(m.start(), c) for c, places in _PLACES.items() for p in places
                for m in [re.search(rf"\b{p}\b", text, re.I)] if m]
        if hits:
            return min(hits)[1]
    return ""


# ---------------------------------------------------------------- parsing
def parse_guide(path):
    raw = open(path, encoding="utf-8").read()
    meta, body = {}, raw
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
    if m:
        for line in m.group(1).split("\n"):
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"').strip("'")
        body = m.group(2)
    slug = meta.get("slug") or os.path.basename(path).rsplit(".", 1)[0]
    special = meta.get("category", "").strip().lower() == "special"
    return {
        "slug": slug,
        "title": meta.get("title", slug),
        "description": meta.get("description", ""),
        "category": meta.get("category", "Guide"),
        "country": special_country(meta, slug, meta.get("title", "")) if special else "",
        "updated": meta.get("updated", datetime.date.today().isoformat()),
        "author": meta.get("author", ""),          # blank = published under the masthead
        "authorRole": meta.get("author_role", ""),
        "image": meta.get("image", ""),              # optional hero, relative to site root
        "imageCredit": meta.get("image_credit", ""),
        "readMins": max(3, round(len(body.split()) / 220)),
        "bodyHtml": render_md(body),
        "faq": parse_faq(body),
    }


# ---- question blocks --------------------------------------------------------
# Search Console, 1 Aug - 13 Sep 2026: fifteen of the twenty-five queries the
# site was shown for were definitional OTA questions -- "what is ota commission",
# "ota fees meaning", "what are ota fees", "ota rates meaning". 232 impressions,
# zero clicks, average position 85. The guide answered all of it in prose, which
# a retrieval engine has to infer its way into. A "## FAQ" section with "### "
# question headings is lifted verbatim into FAQPage schema so the answer is
# machine-readable and quotable.
#
# Note: Google restricted FAQ *rich results* to government and health sites in
# 2023, so this is not a rich-snippet play. It is a citation play -- ChatGPT,
# Perplexity and AI Overviews all read FAQPage, and a definitional query is
# exactly the kind an answer engine handles instead of sending a click.
def parse_faq(body):
    """Extract (question, answer) pairs from a '## FAQ' section of the source."""
    m = re.search(r"^##\s+FAQ\s*$(.*?)(?=^##\s+|\Z)", body, re.S | re.M)
    if not m:
        return []
    out = []
    for q, a in re.findall(r"^###\s+(.+?)\s*$\n(.*?)(?=^###\s+|\Z)",
                           m.group(1), re.S | re.M):
        text = re.sub(r"\s+", " ", re.sub(r"[*_`]", "", a)).strip()
        if q.strip() and len(text) > 20:
            out.append({"q": q.strip(), "a": text[:600]})
    return out


# ---------------------------------------------------------------- page
# Guides previously declared an anonymous publisher Organization on every page,
# so five evergreen guides taught answer engines five unlinked "EA Hospitality
# Pulse" organisations — the exact fragmentation the edition pages already fixed.
# Reuse the same @id, and the same typed, sameAs-anchored subjects, so a guide
# resolves to the publication an engine already knows.
ORG_ID = BASE + "/#org"
SITE_ID = BASE + "/#website"

def org_node():
    return {"@type": "Organization", "@id": ORG_ID, "name": "EA Hospitality Pulse",
            "url": BASE + "/",
            "logo": {"@type": "ImageObject", "url": BASE + "/apple-touch-icon.png"},
            "sameAs": [CHANNELS[k] for k in ("telegram", "linkedin", "whatsapp")
                       if CHANNELS.get(k)]}

ABOUT_ENTITIES = [
    {"@type": "Place", "name": "Kenya", "sameAs": "https://en.wikipedia.org/wiki/Kenya"},
    {"@type": "Place", "name": "Uganda", "sameAs": "https://en.wikipedia.org/wiki/Uganda"},
    {"@type": "Place", "name": "Tanzania", "sameAs": "https://en.wikipedia.org/wiki/Tanzania"},
    {"@type": "Place", "name": "Zanzibar", "sameAs": "https://en.wikipedia.org/wiki/Zanzibar"},
    {"@type": "Place", "name": "Rwanda", "sameAs": "https://en.wikipedia.org/wiki/Rwanda"},
    {"@type": "Thing", "name": "Hospitality industry",
     "sameAs": "https://en.wikipedia.org/wiki/Hospitality_industry"},
    {"@type": "Thing", "name": "Tourism", "sameAs": "https://en.wikipedia.org/wiki/Tourism"},
]

GUIDE_CSS = """
:root{--sand:#f6f1e7;--ink:#1f2421;--muted:#6b6656;--gold:#c8892f;--gold-d:#a86f1f;--teal:#0f6d63;--teal-d:#0a4f48;--line:#e2d8c4;--sand-2:#efe7d6;--card:#fffdf9}
*{box-sizing:border-box}body{margin:0;font-family:Georgia,Cambria,serif;color:var(--ink);background:var(--sand);line-height:1.65}
.wrap{max-width:780px;margin:0 auto;padding:0 20px}
a{color:var(--teal-d)}
header.s{background:var(--teal-d);color:#fff;padding:14px 0;border-bottom:3px solid var(--gold)}
header.s .wrap{display:flex;align-items:center;gap:10px}
header.s .logo{width:34px;height:34px;border-radius:8px;background:var(--gold);display:grid;place-items:center;font-size:18px}
header.s b{font-size:16px}
header.s a{color:#fff;text-decoration:none}
.art{background:var(--card);margin:24px auto;border:1px solid var(--line);border-radius:14px;padding:30px 34px 38px}
.nav{font-family:var(--sans);font-size:14px;font-weight:600;margin:0 0 10px;display:inline-block}
.cat{font-family:var(--sans);font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:1px;padding:4px 9px;border-radius:20px;background:var(--sand-2);color:var(--gold-d)}
.upd{font-family:var(--sans);font-size:13px;color:var(--muted);margin-left:8px}
.art .hero{display:block;width:calc(100% + 68px);height:auto;margin:-30px -34px 20px -34px;aspect-ratio:1200/630;object-fit:cover;background:var(--teal-d)}
.art .hero.graphic{object-fit:contain}
/* The hero's negative top margin assumed it was the first thing in the card.
   The back link sits above it, so the photograph was covering the link. */
.art .nav + .hero{margin-top:4px}
.share-wrap{position:relative;display:inline-flex;align-items:center;margin:4px 0 18px}
.share-btn{display:inline-flex;align-items:center;gap:7px;font-family:var(--sans);font-size:13px;font-weight:700;color:var(--teal-d);background:var(--sand-2);border:1px solid var(--line);border-radius:20px;padding:7px 14px;cursor:pointer}
.share-btn:hover{border-color:var(--gold);color:var(--gold-d)}
.share-btn svg{width:14px;height:14px;fill:currentColor}
.share-menu{position:absolute;top:calc(100% + 6px);left:0;z-index:30;background:var(--card);border:1px solid var(--line);border-radius:8px;box-shadow:0 10px 26px rgba(0,0,0,.18);padding:6px;min-width:190px}
.share-menu a,.share-menu button{display:flex;align-items:center;gap:9px;width:100%;text-align:left;font-family:var(--sans);font-size:13.5px;font-weight:600;color:var(--ink);background:none;border:none;padding:8px 10px;border-radius:6px;cursor:pointer;text-decoration:none;box-sizing:border-box}
.share-menu a:hover,.share-menu button:hover{background:var(--sand-2)}
.share-toast{margin-left:10px;font-family:var(--sans);font-size:12.5px;color:var(--teal-d);font-weight:600}
.hcredit{margin:-8px 0 18px;font:12px/1.5 var(--sans);color:var(--muted)}
/* In-body figures. The markup comes from render_md(); without these rules the
   browser default applies, which on a 1400px photograph in a 780px column
   means horizontal overflow, a 40px figure indent and a caption that reads as
   body copy. Landscape fills the column, portrait is capped by height and
   centred, so a page mixing the two does not lurch. */
.art .fig{margin:22px 0}
.art .fig img{display:block;margin:0 auto;width:auto;height:auto;max-width:100%;max-height:620px;border:1px solid var(--line);border-radius:8px;background:var(--sand-2)}
.art .fig figcaption{margin:9px 0 0;font:12px/1.5 var(--sans);color:var(--muted);text-align:center}
@media(max-width:640px){.art .fig{margin:18px 0}.art .fig img{max-height:460px}}
.art h1{font-size:29px;line-height:1.22;margin:16px 0 14px;border-bottom:2px solid var(--gold);padding-bottom:14px}
.lede{font-size:18px;color:#3a423c;margin:0 0 20px}
.byline{font-family:var(--sans);font-size:13.5px;color:var(--muted);margin:8px 0 0}
.art h2{font-size:22px;margin:30px 0 10px;line-height:1.3}
.art h3{font-size:18px;margin:22px 0 8px}
.art p{margin:0 0 15px}
.art ul,.art ol{margin:0 0 15px;padding-left:22px}
.art li{margin:0 0 7px}
blockquote{margin:18px 0;background:var(--sand-2);border-left:4px solid var(--gold);padding:12px 16px;border-radius:0 6px 6px 0;font-family:var(--sans);font-size:15px}
code{background:var(--sand-2);padding:1px 5px;border-radius:4px;font-size:14px}
.tw{overflow-x:auto;margin:0 0 16px}
table{border-collapse:collapse;width:100%;font-family:var(--sans);font-size:14.5px}
th,td{border:1px solid var(--line);padding:9px 11px;text-align:left;vertical-align:top}
th{background:var(--sand-2);font-weight:700}
hr{border:none;border-top:1px dashed var(--line);margin:26px 0}
.sub{font-family:var(--sans);font-size:14px;color:var(--muted);margin-top:26px;border-top:1px solid var(--line);padding-top:18px;line-height:1.9}
.sub a{font-weight:600;margin-right:14px}
footer.s{text-align:center;color:var(--muted);font-family:var(--sans);font-size:12px;padding:22px}
.art h1{letter-spacing:-.005em}
@media(max-width:640px){
  .wrap{padding:0 16px}
  .art{padding:22px 18px 28px;margin:16px auto;border-radius:12px}
  .art .hero{width:calc(100% + 36px);margin:-22px -18px 18px -18px}
  .art .nav + .hero{margin-top:2px}
  .art h1{font-size:24px}
  .lede{font-size:16.5px}
  .art h2{font-size:20px}
  table{font-size:13.5px}
}

/* --- editorial refinements (parity with the edition pages) -----------------
   The guides are the evergreen, most-linked-to pages on the site and were the
   only article surface still missing the typographic system, the dark field and
   the print sheet that every daily edition already ships. */
:root{--sans:-apple-system,BlinkMacSystemFont,"Segoe UI Variable Text","Segoe UI",Inter,Roboto,"Helvetica Neue",Arial,sans-serif;
      --mono:ui-monospace,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace}
body{-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
::selection{background:var(--gold);color:#231a06}
/* A fixed 29px headline overflowed on a 360px phone and looked timid on a
   desktop. Let it scale, and let the browser break it on sense not width. */
.art h1{font-size:clamp(24px,3.6vw,31px);text-wrap:balance}
.art h2,.art h3{text-wrap:balance}
.art p,.lede,.art li{text-wrap:pretty}
.lede{hyphens:auto}
a:focus-visible{outline:2px solid var(--gold);outline-offset:2px;border-radius:2px}
.art p a,.art li a{text-decoration:underline;
  text-decoration-color:rgba(15,109,99,.35);text-underline-offset:2px;text-decoration-thickness:1px}
.art p a:hover,.art li a:hover{text-decoration-color:var(--teal-d)}
/* Metadata reads as instrument panel, not body copy. */
.cat{font-family:var(--mono);letter-spacing:.08em;font-size:10.5px;border-radius:3px;
  background:transparent;border:1px solid var(--gold);color:var(--gold-d);padding:4px 8px;
  text-transform:uppercase;font-weight:700}
.upd{font-family:var(--mono);font-size:11.5px;letter-spacing:.04em}
.nav{transition:color .18s ease}
.nav:hover{color:var(--gold-d)}
th{font:700 11px/1.3 var(--mono);letter-spacing:.07em;text-transform:uppercase;color:var(--teal-d)}
footer.s a{color:var(--muted);border-bottom:1px solid transparent;text-decoration:none}
footer.s a:hover{color:var(--teal-d);border-bottom-color:var(--gold)}
@media(prefers-reduced-motion:reduce){
  *,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important}
}

/* Dark field — same editorial palette inverted, gold kept as the single accent.
   Chrome that uses teal as a *background* is set explicitly, because swapping
   the variable alone would flip the header to a light panel. */
@media (prefers-color-scheme: dark){
  :root{--sand:#0d1512;--sand-2:#18211e;--ink:#e6e3d8;--muted:#98a29c;
        --gold:#d9a441;--gold-d:#e8bc63;--teal:#3fae9f;--teal-d:#5fc9b8;
        --line:#26302c;--card:#121a17}
  header.s{background:#0a100e;border-bottom-color:var(--gold)}
  .lede{color:#b9c2bc}
  blockquote{background:#1b2521}
  code{background:#1b2521}
  th{background:#1b2521;color:var(--gold-d)}
  .art p a,.art li a{text-decoration-color:rgba(95,201,184,.4)}
  ::selection{background:var(--gold);color:#0a100e}
  img{opacity:.94}
}

/* Operators print the guides and take them into commercial meetings. */
@media print{
  body{background:#fff;font-size:11.5pt;line-height:1.45}
  header.s,footer.s,.nav,.sub{display:none!important}
  .wrap{max-width:none;padding:0}
  .art{border:none;border-radius:0;margin:0;padding:0;background:#fff}
  .art h1{font-size:19pt;border-bottom:1.5pt solid #000;page-break-after:avoid}
  .art h2,.art h3{page-break-after:avoid}
  .lede{font-size:12.5pt}
  table,blockquote{page-break-inside:avoid}
  a{color:#000;text-decoration:none}
  a[href^="http"]::after{content:" (" attr(href) ")";font-size:8.5pt;color:#555}
}
"""


def guide_page(g):
    url = f"{BASE}/guides/{g['slug']}"
    # A Special goes back to its own country on /specials, everything else to
    # the guides list on the homepage.
    if g["category"].strip().lower() == "special":
        hub_path = "specials" + (f"#{g['country'].lower()}" if g["country"] else "")
        hub_name, hub_link = "Specials", (f"{g['country']} guides" if g["country"] else "All Specials")
    else:
        hub_path, hub_name, hub_link = "#guides", "Guides", "All guides"
    og_image = f"{BASE}/og/default.png"
    hero_html = ""
    if g.get("image"):
        og_image = f"{BASE}/{g['image'].lstrip('/')}"
        _cred = html.escape(g.get("imageCredit") or "")
        _cred_html = f'<p class="hcredit">{_cred}</p>' if _cred else ""
        hero_html = (f'\n    <img class="hero" src="../{g["image"].lstrip("/")}" '
                      f'width="1200" height="630" alt="{html.escape(g["title"])}" '
                      f'loading="eager" fetchpriority="high" decoding="async">\n    {_cred_html}')
    # A guest contributor is credited by name; everything else is the editor's
    # own work and now says so, instead of hiding behind the masthead.
    author_obj = ({"@type": "Person", "name": g["author"],
                   "worksFor": {"@id": ORG_ID}} if g.get("author")
                  else BS_AUTHOR())
    ld = {
        "@context": "https://schema.org", "@type": "Article",
        "headline": g["title"][:110], "description": g["description"],
        "datePublished": g["updated"], "dateModified": g["updated"],
        "url": url, "mainEntityOfPage": url,
        "image": [og_image], "inLanguage": "en", "isAccessibleForFree": True,
        "author": author_obj,
        "publisher": org_node(),
        "isPartOf": {"@type": "WebSite", "@id": SITE_ID, "name": "EA Hospitality Pulse",
                     "url": BASE + "/", "publisher": {"@id": ORG_ID}},
        # The lede is the self-contained answer an engine should lift; naming it
        # explicitly beats making a retriever guess which paragraph is the summary.
        "speakable": {"@type": "SpeakableSpecification",
                      "cssSelector": ["h1", ".lede"]},
        "articleSection": g["category"],
        "keywords": "East Africa hospitality, " + g["category"] +
                    ", Kenya, Uganda, Tanzania, Zanzibar, Rwanda, hotel operations, tourism",
        "wordCount": len(re.sub(r"<[^>]+>", " ", g["bodyHtml"]).split()),
        "about": ABOUT_ENTITIES,
        "spatialCoverage": [a for a in ABOUT_ENTITIES if a["@type"] == "Place"],
    }
    faq_ld = ""
    if g.get("faq"):
        _f = {"@context": "https://schema.org", "@type": "FAQPage",
              "@id": url + "#faq", "isPartOf": {"@id": SITE_ID},
              "mainEntity": [{"@type": "Question", "name": q["q"],
                              "acceptedAnswer": {"@type": "Answer", "text": q["a"]}}
                             for q in g["faq"]]}
        faq_ld = ('<script type="application/ld+json">'
                  + json.dumps(_f) + "</script>\n")
    crumbs = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": BASE + "/"},
            {"@type": "ListItem", "position": 2, "name": hub_name, "item": f"{BASE}/{hub_path}"},
            {"@type": "ListItem", "position": 3, "name": g["title"], "item": url},
        ]}
    upd = g["updated"]
    try:
        upd = datetime.date.fromisoformat(g["updated"]).strftime("%-d %B %Y")
    except Exception:
        pass
    byline_name = g["author"] if g.get("author") else BS_BYLINE
    if g.get("author"):
        role = (", " + html.escape(g["authorRole"])) if g.get("authorRole") else ""
        byline_html = ('\n    <p class="byline">By <b>' + html.escape(g["author"]) + '</b>'
                       + role + ' — guest contributor</p>')
    else:
        byline_html = ('\n    <p class="byline">By <b>' + html.escape(BS_BYLINE) + '</b></p>')
    return f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(g['title'])} | EA Pulse</title>
<meta name="description" content="{html.escape(g['description'])}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1">
<meta name="author" content="{byline_name}">
<link rel="alternate" type="application/rss+xml" title="EA Hospitality Pulse" href="../feed.xml">
<meta property="og:type" content="article"><meta property="og:site_name" content="EA Hospitality Pulse">
<meta property="og:title" content="{html.escape(g['title'])}">
<meta property="og:description" content="{html.escape(g['description'])}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{og_image}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(g['title'])}">
<meta name="twitter:description" content="{html.escape(g['description'])}">
<meta name="twitter:image" content="{og_image}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{html.escape(g['title'])}">
<meta name="twitter:image:alt" content="{html.escape(g['title'])}">
<meta property="og:locale" content="en_GB">
<meta name="twitter:site" content="@eapulse">
<meta property="article:published_time" content="{g['updated']}">
<meta property="article:modified_time" content="{g['updated']}">
<meta property="article:section" content="{html.escape(g['category'])}">
<meta name="theme-color" content="#0a4f48" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0d1512" media="(prefers-color-scheme: dark)">
<meta name="color-scheme" content="light dark">
<link rel="icon" href="../favicon.png"><link rel="apple-touch-icon" href="../apple-touch-icon.png">
<script type="application/ld+json">{json.dumps(ld)}</script>
<script type="application/ld+json">{json.dumps(crumbs)}</script>
{faq_ld}
<style>{GUIDE_CSS}</style></head>
<body>
<header class="s"><div class="wrap"><div class="logo">🏨</div><a href="../"><b>EA Hospitality Pulse</b></a></div></header>
<div class="wrap">
  <article class="art">
    <a class="nav" href="../{hub_path}">← {hub_link}</a>{hero_html}
    <div><span class="cat">{html.escape(g['category'])}</span><span class="upd">Updated {upd} · {g['readMins']} min read</span></div>
    <h1>{html.escape(g['title'])}</h1>{byline_html}
    <p class="lede">{html.escape(g['description'])}</p>
    {share_widget_html(url, g['title'])}
    {g['bodyHtml']}
    <div class="sub">
      <b>Get the Daily Briefs</b> — across Kenya, Uganda, Tanzania, Zanzibar &amp; Rwanda.<br>
      <a href="{CHANNELS.get('telegram','#')}" target="_blank" rel="noopener">📣 Telegram</a>
      <a href="{CHANNELS.get('whatsapp','#')}" target="_blank" rel="noopener">💬 WhatsApp</a>
      <a href="{CHANNELS.get('linkedin','#')}" target="_blank" rel="noopener">💼 LinkedIn</a>
      <a href="../{hub_path}">📚 {hub_link}</a>
    </div>
  </article>
</div>
<footer class="s">EA Hospitality Pulse — Daily market intelligence for East Africa's hospitality and travel trade.<br>
<a href="../">Home</a> · <a href="../credits">Image credits</a> · Kenya · Uganda · Tanzania · Zanzibar · Rwanda</footer>
</body></html>"""


# ---------------------------------------------------------------- main
def build():
    if not os.path.isdir(SRC):
        os.makedirs(SRC, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    guides = []
    for fn in sorted(os.listdir(SRC)):
        if not fn.lower().endswith(".md"):
            continue
        g = parse_guide(os.path.join(SRC, fn))
        open(os.path.join(OUT, g["slug"] + ".html"), "w", encoding="utf-8").write(guide_page(g))
        guides.append(g)
    guides.sort(key=lambda x: x["updated"], reverse=True)
    index = [{k: g[k] for k in ("slug", "title", "description", "category", "updated", "readMins", "image")
              + (("country",) if g["country"] else ())}
             for g in guides]
    with open(os.path.join(HERE, "guides.js"), "w", encoding="utf-8") as f:
        f.write("window.GUIDES = " + json.dumps(index, ensure_ascii=False, indent=1) + ";\n")
    print(f"Guides built: {len(guides)}")
    return guides


if __name__ == "__main__":
    build()
