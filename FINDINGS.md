# Access and reliability

## Arlington

On 2026-12-12 the [catalog robots file](https://libcat.arlingtonva.us/robots.txt) returned HTTP 200. It explicitly disallowed ChatGPT-User, OAI-SearchBot and GPTBot across the site. The general groups include a 20-second crawl delay and exclude /API/, multiple AJAX routes and some grouped-work URLs. General search permission does not override those exclusions. Investigation stopped at robots.txt on this host. No catalog searches, API probes or browser automation were attempted from this agent. Other site-specific terms and the reported v26.11.00 deployment could not be independently verified.

## JSON access

The [generated SearchAPI documentation](https://github.com/Aspen-Discovery/aspen-discovery/blob/HEAD/documentation/API/phpDocumentor/SearchAPI.html) describes search. The [reference TypeScript client](https://github.com/ecmulli/aspen-catalog-mcp/blob/HEAD/src/aspen-client.ts) uses searchLite with IP approval or a token pair.

In [upstream source reviewed](https://github.com/Aspen-Discovery/aspen-discovery/tree/991b4c314fe34648e8e67e2c617884eca3b6d065/code/web), services/API/SearchAPI.php dispatches search methods through handleAPIRequestAuto. sys/API/APIMethodConfiguration.php defaults public functions to public access unless overridden. services/API/AbstractAPI.php checks IPAddress::allowAPIAccessForClientIP() for calls without credentials. An approved IP can therefore support credential-free search. There is no basis to assume unrestricted anonymous access at Arlington. Seek library approval for API use before a future integration.

## Rendering

In code/web/interface/themes/responsive, RecordDrivers/GroupedWork/result.tpl includes GroupedWork/allManifestations.tpl. The vertical layout can render per-variation statusIndicator.tpl and copySummary.tpl on the server. The horizontal layout can include initial format status while hiding counts and leaving variation containers empty. Show Editions and Where is it? use JavaScript. The active Arlington layout remains unverified. The parser reads only initial markup and recognized English copy messages from sys/Grouping/StatusInformation.php. A displayed available count alone gives no total. Direct links are limited to recognized catalog record paths. Group summaries cannot establish availability for individual underlying editions. Branch displays may be truncated, and catalog data can lag circulation changes.

## Validation

All four named title and author pairs in the README were exercised offline by substituting metadata into a shared synthetic upstream-style fixture. The invented Quartz Marmalade title used an explicit empty page. The tests cover matching, independent print and digital states, provider links, counts, ambiguous results, caching, policy denial, pacing and unexpected markup. No fixture represents Arlington inventory. Live comparison remains outstanding for all five cases. A permitted snapshot of actual search HTML would allow checking selectors and reported values against the site's layout.
