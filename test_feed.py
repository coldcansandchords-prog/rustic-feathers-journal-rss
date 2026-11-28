from datetime import datetime, timezone
import unittest
import xml.etree.ElementTree as ET
from build_feed import entries, canonical, article_image, render, MEDIA

NOW = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
START = datetime(2026, 11, 27, tzinfo=timezone.utc)
URL = 'https://rusticfeathersoutdoors.com/blogs/journal/example'


class FeedTests(unittest.TestCase):
    def source(self, links=(URL,), published='2026-11-27T12:00:00Z'):
        return ('<feed xmlns="http://www.w3.org/2005/Atom">' + ''.join(
            f'<entry><title>Birds &amp; Baths</title><published>{published}</published><link href="{u}"/><summary>&lt;p&gt;Choose &amp;amp; compare.&lt;/p&gt;</summary></entry>' for u in links) + '</feed>').encode()

    def test_duplicates_canonicalized(self):
        rows = entries(self.source((URL, URL+'?utm_source=pin')), START, NOW)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['guid'], URL)

    def test_future_and_historical_not_backfilled(self):
        self.assertEqual(entries(self.source(published='2026-12-01T12:00:00Z'), START, NOW), [])
        self.assertEqual(entries(self.source(published='2026-11-01T12:00:00Z'), START, NOW), [])

    def test_rejects_other_domains_and_non_articles(self):
        for bad in ('https://example.com/blogs/journal/example', 'https://rusticfeathersoutdoors.com/products/x'):
            with self.assertRaises(ValueError): canonical(bad)

    def test_rejects_missing_image_logo_and_canonical_mismatch(self):
        head = f'<link rel="canonical" href="{URL}"><meta property="og:image:width" content="600"><meta property="og:image:height" content="600">'
        for extra in ('', '<meta property="og:image" content="https://rusticfeathersoutdoors.com/cdn/shop/files/logo.png">'):
            with self.assertRaises(ValueError): article_image(head+extra, URL)
        good = head+'<meta property="og:image:secure_url" content="https://cdn.shopify.com/s/files/1/articles/bath.jpg?v=1&amp;width=600">'
        self.assertIn('&width=600', article_image(good, URL)['url'])
        with self.assertRaises(ValueError): article_image(good, URL+'-different')

    def test_xml_roundtrip_one_image_stable_guid_date(self):
        row = entries(self.source(), START, NOW)[0]
        row['image'] = {'url':'https://cdn.shopify.com/s/files/1/articles/test.jpg?v=1&width=600','type':'image/jpeg','width':600,'height':600}
        first, second = render([row]), render([row])
        self.assertEqual(first, second)
        item = ET.fromstring(first).find('./channel/item')
        self.assertEqual(item.findtext('title'), 'Birds & Baths')
        self.assertEqual(item.findtext('description'), 'Choose & compare.')
        self.assertEqual(item.findtext('guid'), URL)
        self.assertEqual(item.findtext('pubDate'), 'Fri, 27 Nov 2026 12:00:00 GMT')
        self.assertEqual(len(item.findall(f'{{{MEDIA}}}content')), 1)
        self.assertNotIn(b'<img', first)


if __name__ == '__main__': unittest.main()
