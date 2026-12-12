import argparse
import fcntl
import re
import sys
import time
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode, urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from protego import Protego
from pydantic import BaseModel

BASE = "https://libcat.arlingtonva.us"
AGENT = "APLBookLookup"
CACHE = Path.home() / ".cache" / "apl-book-lookup"
_results = {}


class CatalogError(Exception):
    pass


class Edition(BaseModel):
    format: Literal["physical", "ebook", "audiobook", "unknown"]
    label: str
    digital_provider: str | None
    availability: Literal["available", "unavailable", "unknown"]
    status_text: str
    available_copies: int | None
    total_copies: int | None
    waitlist_count: int | None
    branch_locations: list[str]
    edition_urls: list[str]


class Book(BaseModel):
    title: str
    author: str | None
    catalog_url: str
    editions: list[Edition]


class Results(BaseModel):
    search_url: str
    match: Literal["candidates", "exact", "ambiguous", "uncertain", "no_results"]
    books: list[Book]


def search_url(query):
    query = " ".join(query.split())
    if not query:
        raise CatalogError("Empty query")
    return (
        BASE
        + "/Union/Search?"
        + urlencode(
            {
                "view": "list",
                "lookfor": query,
                "searchIndex": "Keyword",
                "searchSource": "local",
            }
        )
    )


def fetch(url):
    # Serialize local CLI processes. Never persist searches or patron data.
    CACHE.mkdir(parents=True, exist_ok=True, mode=0o700)
    robots = CACHE / "robots.txt"
    with (
        (CACHE / "next").open("a+") as lock,
        httpx.Client(headers={"User-Agent": AGENT}, timeout=12) as client,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX)

        def get(target, delay):
            lock.seek(0)
            time.sleep(max(0, float(lock.read() or 0) - time.time()))
            try:
                response = client.get(target)
                response.raise_for_status()
                if response.headers.get("cf-mitigated") == "challenge":
                    raise CatalogError("Catalog challenge")
                return response.text
            finally:
                lock.seek(0)
                lock.truncate()
                lock.write(str(time.time() + delay))
                lock.flush()

        if not robots.exists() or time.time() - robots.stat().st_mtime > 900:
            rules = get(BASE + "/robots.txt", 20)
            if (
                not re.search(r"(?im)^user-agent:\s*\*", rules)
                or "<html" in rules.lower()
            ):
                raise CatalogError("Unrecognized robots policy")
            robots.write_text(rules)
        policy = Protego.parse(robots.read_text())
        if not policy.can_fetch(url, AGENT):
            raise CatalogError("Search disallowed by robots.txt")
        delay = max(20, policy.crawl_delay(AGENT) or 0)
        time.sleep(max(0, robots.stat().st_mtime + delay - time.time()))
        return get(url, delay)


def content(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def local(href):
    if not href or href.startswith("#"):
        return None
    url = urljoin(BASE, href)
    if url.startswith(BASE + "/"):
        return url


def edition(row, label):
    links = [local(a["href"]) for a in row.select(".manifestation-format a[href]")]
    urls = list(
        dict.fromkeys(
            u
            for u in links
            if u
            and re.match(
                r"/(?:Record|OverDrive|Hoopla|CloudLibrary|Axis360|PalaceProject|SideLoads)/[^/]+",
                urlsplit(u).path,
                re.IGNORECASE,
            )
        )
    )
    detail = label + " " + content(row.select_one(".manifestation-format a"))
    provider = next(
        (
            p
            for p in (
                "OverDrive",
                "Hoopla",
                "CloudLibrary",
                "Axis360",
                "PalaceProject",
                "Libby",
                "Kanopy",
            )
            if p.lower()
            in re.sub(
                r"\s", "", detail + " " + " ".join(urlsplit(u).path for u in urls)
            ).lower()
        ),
        None,
    )
    name = label.lower()
    if re.search("audio|books? on (cd|mp3)|playaway", name):
        fmt = "audiobook"
    elif re.search(r"e[ -]?book|kindle", name):
        fmt = "ebook"
    elif re.fullmatch(
        "book|print book|large (print|type)( book)?|paperback|hardcover|braille|graphic novel",
        name,
    ):
        fmt = "physical"
    else:
        fmt = "unknown"
    status = content(row.select_one(".related-manifestation-shelf-status"))
    msg = content(row.select_one(".related-manifestation-copies-message"))

    def count(pattern):
        m = re.search(pattern, msg, re.IGNORECASE)
        return int(m[1].replace(",", "")) if m else None

    num = r"(\d[\d,]*)"
    copies = r"\s+cop(?:y|ies)"
    available = count(num + r"(?: of [\d,]+)?(?:" + copies + r")? available\b")
    total = (
        count(r"\bof " + num + copies)
        if " of " in msg
        else count(r"^" + num + copies + r"(?=[.,]|$)")
    )
    wait = count(num + r" (?:person is|people are) on the wait ?list")
    state = "unknown"
    if (
        status.lower()
        in (
            "available",
            "on shelf",
            "it's here",
            "available online",
            "always available",
        )
        or "Always Available" in msg
    ):
        state = "available"
    elif status.lower() in (
        "checked out",
        "on order",
        "withdrawn / unavailable",
        "unavailable",
        "not available",
    ):
        state = "unavailable"
    if available is not None:
        counted = "available" if available else "unavailable"
        state = counted if state in ("unknown", counted) else "unknown"
    locations = [
        n.get("data-shelflocation") or content(n.strong)
        for n in row.select(".itemLocationDetails")
    ]
    return Edition(
        format=fmt,
        label=detail.strip() if row.select_one(".btn-variation") else label,
        digital_provider=provider,
        availability=state,
        status_text=(status + " " + msg).strip(),
        available_copies=available,
        total_copies=total,
        waitlist_count=wait,
        branch_locations=list(dict.fromkeys(filter(None, locations))),
        edition_urls=urls,
    )


def parse(html, url):
    soup = BeautifulSoup(html, "html.parser")
    books = []
    for card in soup.select(".resultsList-grouped-work"):
        title = card.select_one("a.result-title")
        link = local(title.get("href")) if title else None
        if not link or not content(title):
            raise CatalogError("Incomplete work record")
        editions = []
        for group in card.select(
            ".related-manifestation[data-format], .horizontal-format-button"
        ):
            label = group.get("data-format") or content(
                group.select_one(".horizontal-format-button-format")
            )
            rows = [
                a.find_parent(class_="row") for a in group.select("a.btn-variation")
            ]
            for row in rows or [group]:
                editions.append(edition(row, label))
        books.append(
            Book(
                title=content(title),
                author=content(card.select_one(".result-author.result-value")) or None,
                catalog_url=link,
                editions=editions,
            )
        )
    if not books and content(soup.h1).lower() != "no results found":
        raise CatalogError("Unrecognized catalog response or access challenge")
    return Results(
        search_url=url, match="candidates" if books else "no_results", books=books
    )


def search_books(query):
    url = search_url(query)
    now = time.monotonic()
    if url not in _results or now - _results[url][0] >= 120:
        result = parse(fetch(url), url)
        if len(_results) >= 32:
            _results.pop(next(iter(_results)))
        _results[url] = (time.monotonic(), result)
    return _results[url][1].model_copy(deep=True)


def check_availability(title, author=None):
    if not title.strip():
        raise CatalogError("Empty title")
    result = search_books(title + " " + (author or ""))
    if not result.books:
        return result

    def words(s):
        return re.findall(r"\w+", s.casefold())

    matches = [
        b
        for b in result.books
        if words(b.title.split(":")[0]) == words(title)
        or words(b.title) == words(title)
    ]
    if author:
        matches = [
            b for b in matches if set(words(author)) <= set(words(b.author or ""))
        ]
    result.match = "uncertain"
    if matches:
        result.books = matches
        result.match = "exact" if len(matches) == 1 else "ambiguous"
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True)
    search = commands.add_parser("search")
    search.add_argument("query")
    search.set_defaults(fn=search_books)
    check = commands.add_parser("check")
    check.add_argument("title")
    check.add_argument("--author")
    check.set_defaults(fn=check_availability)
    saved = commands.add_parser("parse", help="Read a saved list page offline")
    saved.add_argument("file", type=Path)
    saved.set_defaults(
        fn=lambda file: parse(file.read_text(encoding="utf-8"), file.resolve().as_uri())
    )
    args = vars(parser.parse_args())
    try:
        print(args.pop("fn")(**args).model_dump_json(indent=2))
    except (CatalogError, httpx.HTTPError, OSError) as exc:
        sys.exit(str(exc))
