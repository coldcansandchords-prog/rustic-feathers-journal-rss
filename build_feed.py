"""Public Shopify Atom -> Pinterest RSS 2.0. No Shopify credentials or writes."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

DOMAIN = "rusticfeathersoutdoors.com"
SOURCE = f"https://{DOMAIN}/blogs/journal.atom"
BLOG = f"https://{DOMAIN}/blogs/journal"
SELF = "https://coldcansandchords-prog.github.io/rustic-feathers-journal-rss/feed.xml"
ATOM = "http://www.w3.org/2005/Atom"
MEDIA = "http://search.yahoo.com/mrss/"
ET.register_namespace("atom", ATOM)
ET.register_namespace("media", MEDIA)


def clean(text):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text or "")


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.canonical, self.words = {}, None, []
        self.scripts, self.script, self.in_script, self.hidden = [], [], False, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            self.meta[a.get("property", a.get("name", ""))] = a.get("content", "")
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href")
        if tag in ("script", "style"):
            self.hidden += 1
        if tag == "script" and a.get("type") == "application/ld+json":
            self.in_script, self.script = True, []

    def handle_endtag(self, tag):
        if tag == "script" and self.in_script:
            self.scripts.append("".join(self.script))
            self.in_script = False
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if self.in_script:
            self.script.append(data)
        elif not self.hidden:
            self.words.append(data)


def plain(html):
    p = Page()
    p.feed(html or "")
    return clean(" ".join(" ".join(p.words).split()))


def canonical(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ("http", "https") or p.hostname != DOMAIN:
        raise ValueError("Article link is not on the claimed domain")
    if not p.path.startswith("/blogs/journal/") or p.username or p.port:
        raise ValueError("Not a Journal article URL")
    return urllib.parse.urlunsplit(("https", DOMAIN, p.path.rstrip("/"), "", ""))


def date(value):
    d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError("Publication date must have timezone")
    return d.astimezone(timezone.utc)


def fetch(url, method="GET"):
    req = urllib.request.Request(url, method=method, headers={
        "User-Agent": "RusticFeathersJournalRSS/1.0 (+https://rusticfeathersoutdoors.com/blogs/journal)",
        "Accept": "application/atom+xml,application/xml,text/html,image/*;q=0.8,*/*;q=0.5",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        if r.status != 200:
            raise ValueError(f"HTTP {r.status}")
        return r.read(4_000_001), r.headers.get_content_type(), r.geturl()


def entries(xml, earliest, now):
    if b"<!DOCTYPE" in xml.upper() or len(xml) > 4_000_000:
        raise ValueError("Unsupported source XML")
    root = ET.fromstring(xml)
    if root.tag != f"{{{ATOM}}}feed":
        raise ValueError("Source is not an Atom feed")
    found = {}
    for e in root.findall(f"{{{ATOM}}}entry"):
        links = [x.get("href") for x in e.findall(f"{{{ATOM}}}link") if x.get("rel", "alternate") == "alternate"]
        if not links:
            raise ValueError("Article lacks link")
        link = canonical(links[0])
        published = date(e.findtext(f"{{{ATOM}}}published") or "")
        if published < earliest or published > now:
            continue
        title = plain(e.findtext(f"{{{ATOM}}}title") or "")[:100]
        summary = plain(e.findtext(f"{{{ATOM}}}summary") or e.findtext(f"{{{ATOM}}}content") or "")
        summary = re.sub(r"\s+More$", "", summary)[:500].rstrip()
        if not title or not summary:
            raise ValueError("Article title/description missing")
        found.setdefault(link, {"link": link, "guid": link, "title": title,
                                "description": summary, "published": published.isoformat(),
                                "updated": e.findtext(f"{{{ATOM}}}updated") or published.isoformat()})
    return list(found.values())


def article_image(html, article_url):
    p = Page()
    p.feed(html)
    if not p.canonical or canonical(p.canonical) != article_url:
        raise ValueError("Canonical article URL mismatch")
    image = p.meta.get("og:image:secure_url") or p.meta.get("og:image")
    if not image:
        raise ValueError("Featured image missing")
    u = urllib.parse.urlsplit(image)
    if u.hostname not in (DOMAIN, "cdn.shopify.com"):
        raise ValueError("Unexpected featured image host")
    # Shopify copies the approved Article.image into its /articles/ asset path.
    # A missing featured image otherwise falls back to a shop logo; never pin it.
    if "/articles/" not in u.path:
        raise ValueError("No article-specific featured image; logo fallback rejected")
    image = urllib.parse.urlunsplit(("https", u.netloc, u.path, u.query, ""))
    width, height = int(p.meta.get("og:image:width", "0")), int(p.meta.get("og:image:height", "0"))
    if min(width, height) < 400 or max(width, height) < 600:
        raise ValueError("Featured image too small")
    return {"url": image, "width": width, "height": height}


def enrich(item, cache, now):
    saved = cache.get(item["link"], {})
    if saved.get("updated") == item["updated"] and saved.get("checked_at"):
        if now - date(saved["checked_at"]) < timedelta(hours=24):
            return dict(item, image=saved["image"], checked_at=saved["checked_at"])
    html, mime, final = fetch(item["link"])
    if mime != "text/html" or canonical(final) != item["link"]:
        raise ValueError("Article not publicly accessible at canonical URL")
    image = article_image(html.decode("utf-8"), item["link"])
    _, mime, final = fetch(image["url"], "HEAD")
    if mime not in ("image/jpeg", "image/png", "image/webp", "image/avif"):
        raise ValueError("Featured URL is not a supported image")
    if urllib.parse.urlsplit(final).hostname not in (DOMAIN, "cdn.shopify.com"):
        raise ValueError("Unexpected image redirect")
    image["type"] = mime
    return dict(item, image=image, checked_at=now.isoformat())


def render(items):
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    for key, value in [("title", "Rustic Feathers® Journal"), ("link", BLOG),
                       ("description", "Practical backyard birding, garden and outdoor living guides from Rustic Feathers®."),
                       ("language", "en-us"), ("ttl", "60")]:
        ET.SubElement(channel, key).text = value
    ET.SubElement(channel, f"{{{ATOM}}}link", {"href": SELF, "rel": "self", "type": "application/rss+xml"})
    if items:
        ET.SubElement(channel, "lastBuildDate").text = format_datetime(max(date(x["updated"]) for x in items), usegmt=True)
    for row in sorted(items, key=lambda x: (x["published"], x["link"])):
        item = ET.SubElement(channel, "item")
        for key in ("title", "description", "link"):
            ET.SubElement(item, key).text = clean(row[key])
        ET.SubElement(item, "guid", {"isPermaLink": "true"}).text = row["guid"]
        ET.SubElement(item, "pubDate").text = format_datetime(date(row["published"]), usegmt=True)
        image = row["image"]
        ET.SubElement(item, f"{{{MEDIA}}}content", {"url": image["url"], "medium": "image",
            "type": image["type"], "width": str(image["width"]), "height": str(image["height"])})
    ET.indent(rss, space="  ")
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    root = args.root
    config = json.loads((root / "config.json").read_text())
    now = datetime.now(timezone.utc)
    cache_file = root / "state/articles.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    xml, mime, final = fetch(SOURCE)
    if final != SOURCE or mime not in ("application/atom+xml", "application/xml", "text/xml"):
        raise ValueError("Unexpected source response")
    selected = entries(xml, date(config["earliest_publication"]), now)
    # Fail the whole build on a new invalid item rather than silently pinning
    # logos or publishing a truncated replacement. Last deployed feed stays live.
    with ThreadPoolExecutor(max_workers=4) as pool:
        enriched = list(pool.map(lambda item: enrich(item, cache, now), selected))
    output = render(enriched)
    parsed = ET.fromstring(output)
    assert parsed.tag == "rss" and parsed.get("version") == "2.0"
    assert len({x.findtext("guid") for x in parsed.findall("./channel/item")}) == len(enriched)
    public = root / "public"
    public.mkdir(exist_ok=True)
    cache_file.parent.mkdir(exist_ok=True)
    (public / "feed.xml").write_bytes(output + b"\n")
    (public / ".nojekyll").touch()
    (public / "index.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Rustic Feathers Journal RSS</title><h1>Rustic Feathers® Journal RSS</h1><p><a href="feed.xml">RSS 2.0 feed</a> · <a href="https://rusticfeathersoutdoors.com/blogs/journal">Read the Journal</a></p></html>', encoding="utf-8")
    cache_file.write_text(json.dumps({x["link"]: x for x in enriched}, indent=2, ensure_ascii=False) + "\n")
    (public / "status.json").write_text(json.dumps({"checked_at": now.isoformat(), "source": SOURCE,
        "items": len(enriched), "format": "RSS 2.0", "images_verified": True}, indent=2) + "\n")
    print(f"Validated RSS 2.0: {len(enriched)} unique articles; canonical links and featured images verified")


if __name__ == "__main__":
    main()
