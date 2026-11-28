# Rustic Feathers® Journal RSS

Public RSS 2.0 feed: https://coldcansandchords-prog.github.io/rustic-feathers-journal-rss/feed.xml

Public health record: https://coldcansandchords-prog.github.io/rustic-feathers-journal-rss/status.json

Source: https://rusticfeathersoutdoors.com/blogs/journal.atom

## Pinterest connection
Connected November 28, 2026 to the public [Rustic Feathers Journal board](https://www.pinterest.com/rusticfeathers/rustic-feathers-journal/). Pinterest accepted the feed and persisted the saved URL and board after reloading Auto-publish settings. Initial Pins are processed by Pinterest; saving a feed does not mean its Pins are already published.

## Automatic updates
- Existing GitHub Pages hosting with an isolated public repository; no supplier-sync repository changes or Shopify credentials.
- Standard public GitHub-hosted Ubuntu runner, hourly at minute 17 (GitHub can delay scheduled jobs).
- Source Atom is retrieved automatically. Only published articles dated November 27, 2026 Central or later are included; the older 49 articles are not backfilled.
- Source currently exposes 30 latest entries. The feed follows that moving window; it is not a full historical archive.
- Canonical HTTPS article URL is both the link and stable GUID. Repeated refreshes do not invent new identifiers.
- One explicit media:content featured image per article; plain-text descriptions prevent an inline image gallery creating multiple feed entries.
- Featured image is taken from the article Open Graph metadata, limited to approved Shopify article asset hosts/paths, checked for actual image Content-Type and sufficient published dimensions. Missing-image shop-logo fallbacks are rejected.
- Successful public image checks are cached for 24 hours. New/changed articles are checked immediately.
- Build/tests must pass before deployment. On source/validation failures, the previous successful Pages deployment remains live.
- Cache/feed/status files contain only public article information. No API keys, tokens, private supplier data or product prices are needed.

## Images and blog publishing
Five recent guides lacking featured images were given matching existing approved product images with accurate alt text. All 54 published Journal articles then had an Article.image.
The existing Rustic Feathers Auto Blogs task was updated to require a verified appropriate featured image before publishing. Its Monday/Wednesday/Friday schedule was preserved; no duplicate task or blog article was created.

## Duplicate prevention and scope
Use only this single RSS connection for the Journal. Do not add the Atom source or another converter as an additional Pinterest feed. The November 27 launch cutoff avoids replaying older content, and canonical URL deduplication plus stable GUIDs prevents duplicate feed items. No manual test Pins were created. Pinterest controls final Pin processing; this does not claim an audit of every historical Pin on the account.
Instagram, the Shopify catalog connection, supplier sync, live theme, DNS, prices, inventory, SKUs and shipping settings are unchanged.

## Verify / maintain
Run `python3 -m unittest -v`, then `python3 build_feed.py`.
Inspect the actual workflow build/deploy jobs and live feed/status responses, not only an Actions badge.
For a one-time refresh use the existing workflow's Run workflow or Re-run jobs; do not create a second scheduled workflow.
If a new article blocks the build, correct that article's featured image through Shopify, then rerun this workflow. Do not weaken the image/claimed-domain checks or publish an empty replacement to hide a source failure.
Keep the repository public for standard free public runner/Pages hosting; do not enable paid/larger runners, caches, packages or subscriptions.
