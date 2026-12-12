from pathlib import Path

import httpx
import pytest

import catalog as c

fixtures = Path(__file__).parent / "fixtures"
work = (fixtures / "work.html").read_text()


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    c._results.clear()
    monkeypatch.setattr(
        httpx.Client, "get", lambda *args: pytest.fail("unexpected network")
    )


@pytest.mark.parametrize(
    "title,author",
    [
        ("The Will of the Many", "James Islington"),
        ("How Minds Change", "David McRaney"),
        ("Material World", "Ed Conway"),
        ("The Name of the Wind", "Patrick Rothfuss"),
    ],
)
def test_title(monkeypatch, title, author):
    requests = []

    def fetch(url):
        requests.append(url)
        return work.replace("TITLE", title + ": a subtitle").replace(
            "AUTHOR", ", ".join(reversed(author.split()))
        )

    monkeypatch.setattr(c, "fetch", fetch)
    result = c.check_availability(title, author)
    assert result.match == "exact"
    assert c.search_books(title + " " + author).match == "candidates"
    assert requests == [
        c.BASE
        + "/Union/Search?view=list&lookfor="
        + (title + " " + author).replace(" ", "+")
        + "&searchIndex=Keyword&searchSource=local"
    ]
    paper, over, hoop, audio = result.books[0].editions
    assert (
        paper.branch_locations == ["Central"]
        and paper.available_copies == 2
        and paper.total_copies is None
    )
    assert paper.availability == "available" and paper.format == "physical"
    assert over.format == "ebook" and over.digital_provider == "OverDrive"
    assert (
        over.availability == "unavailable"
        and over.waitlist_count == 7
        and over.total_copies == 3
    )
    assert over.edition_urls == [c.BASE + "/OverDrive/mock"]
    assert hoop.availability == "unknown" and hoop.available_copies is None
    assert audio.format == "audiobook" and audio.availability == "available"


def test_none(monkeypatch):
    monkeypatch.setattr(c, "fetch", lambda _: (fixtures / "none.html").read_text())
    assert (
        c.check_availability("Quartz Marmalade Almanac ZYX932734").match == "no_results"
    )


def test_candidates(monkeypatch):
    monkeypatch.setattr(c, "fetch", lambda _: work + work.replace("AUTHOR", "Else"))
    assert c.check_availability("TITLE").match == "ambiguous"
    assert c.check_availability("TITLE", "Else").match == "exact"
    assert c.check_availability("Other").match == "uncertain"


def test_unknown_page():
    with pytest.raises(c.CatalogError):
        c.parse("<title>Just a moment...</title>", "url")


def test_denied(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "CACHE", tmp_path)
    (tmp_path / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nUser-agent: *\nDisallow: /Union/"
    )
    with pytest.raises(c.CatalogError, match="disallowed"):
        c.search_books("test")


def test_transport(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "CACHE", tmp_path)
    waits = []
    monkeypatch.setattr(c.time, "sleep", waits.append)

    def get(self, url):
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            text="User-agent: *\nCrawl-delay: 25"
            if url.endswith("robots.txt")
            else work,
        )

    monkeypatch.setattr(httpx.Client, "get", get)
    assert c.search_books("book").books
    assert max(waits) > 24
