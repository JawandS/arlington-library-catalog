# Arlington catalog proof of concept

Python 3.12+ on Linux or macOS with [uv](https://docs.astral.sh/uv/). The CLI prints JSON. Start offline.

```sh
uv sync --locked
uv run pytest -q
uv run python catalog.py parse fixtures/work.html
uv run python catalog.py parse fixtures/none.html
```

For an independent local user where automated public searches are permitted, the live commands are

```sh
uv run python catalog.py search "The Will of the Many James Islington"
uv run python catalog.py check "The Will of the Many" --author "James Islington"
uv run python catalog.py check "How Minds Change" --author "David McRaney"
uv run python catalog.py check "Material World" --author "Ed Conway"
uv run python catalog.py check "The Name of the Wind" --author "Patrick Rothfuss"
uv run python catalog.py check "Quartz Marmalade Almanac ZYX932734"
```

Read [the findings](FINDINGS.md) before use. Do not run live commands on behalf of a prohibited agent. Stop on a challenge or denial. The standalone client checks robots.txt for APLBookLookup. It cannot determine whether the caller is separately restricted. It makes no API, AJAX, account or detail requests. A first search normally waits 20 seconds after robots.txt. HTTPX uses 12-second network operation timeouts without retries or redirect following. A POSIX lock and next-request timestamp under ~/.cache/apl-book-lookup coordinate processes, with a minimum 20-second interval or longer robots delay. Robots rules expire after 15 minutes. Up to 32 successful searches are cached in memory for two minutes per process.

## Python

```python
from catalog import search_books, check_availability

results = search_books("How Minds Change")
matches = check_availability("How Minds Change", author="David McRaney")
print(matches.model_dump_json(indent=2))
```

Both functions return Pydantic Results. Search returns first-page candidates. Check matches a normalized title or its portion before a colon and requires every supplied author word regardless of order. An exact match means one candidate passed this heuristic on that page. Ambiguous preserves multiple matches. Uncertain returns the original candidates for review. Only an explicit empty-results heading produces no_results. Transport and parsing failures exit nonzero.

Each work has its own catalog_url and editions. Each edition entry represents a displayed format or provider row, which can group multiple editions. Use label and status_text to review restrictions. Null counts and empty lists mean no recognized evidence. No missing count implies zero. Locations are displayed shelf labels and can include departments. An empty editions list means no recognized rows. No print information is reused for digital results. A search_url from offline parsing points to the input file.

To compare with a permitted public page, use the same query, list view and local scope. Compare each work, provider, status and count at the same time. The parse command accepts saved UTF-8 HTML for repeatable comparisons. Avoid sharing pages containing personal information.
