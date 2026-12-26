-- Extend legacy global hide decisions to all already known aliases of an article.
-- Existing deployments may have applied the two previous migrations; keep those
-- scripts immutable. Only currently globally hidden identities seed this closure:
-- restored groups and ordinary readers' personal hidden_news never seed it.
WITH RECURSIVE
hidden_feeds AS (
    SELECT DISTINCT feed_url FROM global_hidden_rss
),
identities AS (
    SELECT s.url AS feed_url, i.external_id, i.link
    FROM news_items i JOIN sources s ON s.id = i.source_id
    JOIN hidden_feeds h ON h.feed_url = s.url
    UNION
    SELECT feed_url, external_id, link FROM global_hidden_rss
),
edges AS (
    SELECT feed_url, 'guid'::text AS from_kind, external_id::text AS from_value,
           'link'::text AS to_kind, link AS to_value
    FROM identities WHERE link IS NOT NULL AND link <> ''
    UNION
    SELECT feed_url, 'link', link, 'guid', external_id::text
    FROM identities WHERE link IS NOT NULL AND link <> ''
),
seeds AS (
    SELECT feed_url, 'guid'::text AS kind, external_id::text AS value, hidden_at
    FROM global_hidden_rss
    UNION
    SELECT feed_url, 'link', link, hidden_at
    FROM global_hidden_rss WHERE link IS NOT NULL AND link <> ''
),
reachable(feed_url, kind, value, hidden_at) AS (
    SELECT feed_url, kind, value, hidden_at FROM seeds
    UNION
    SELECT e.feed_url, e.to_kind, e.to_value, r.hidden_at
    FROM reachable r JOIN edges e
      ON e.feed_url = r.feed_url AND e.from_kind = r.kind AND e.from_value = r.value
),
earliest AS (
    SELECT feed_url, kind, value, MIN(hidden_at) AS hidden_at
    FROM reachable GROUP BY feed_url, kind, value
),
guid_rows AS (
    SELECT encode(sha256(convert_to(char_length(r.feed_url)::text || ':' || r.feed_url || r.value, 'UTF8')), 'hex') AS key,
           r.feed_url, r.value AS external_id,
           (SELECT MIN(NULLIF(i.link, '')) FROM identities i
            WHERE i.feed_url = r.feed_url AND i.external_id = r.value) AS link,
           r.hidden_at
    FROM earliest r WHERE r.kind = 'guid'
),
link_rows AS (
    SELECT encode(sha256(convert_to('link:' || char_length(r.feed_url)::text || ':' || r.feed_url || r.value, 'UTF8')), 'hex') AS key,
           r.feed_url,
           (SELECT MIN(i.external_id) FROM identities i
            WHERE i.feed_url = r.feed_url AND i.link = r.value) AS external_id,
           r.value AS link, r.hidden_at
    FROM earliest r WHERE r.kind = 'link'
)
INSERT INTO global_hidden_rss AS existing (key, feed_url, external_id, link, hidden_at)
SELECT key, feed_url, external_id, link, hidden_at FROM guid_rows
UNION ALL
SELECT key, feed_url, external_id, link, hidden_at FROM link_rows
ON CONFLICT (key) DO UPDATE SET
    hidden_at = LEAST(existing.hidden_at, EXCLUDED.hidden_at),
    link = COALESCE(existing.link, EXCLUDED.link);
