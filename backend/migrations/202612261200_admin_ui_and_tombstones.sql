-- Evolve the existing schema in place. No old posts or news are deleted by migration.
ALTER TABLE posts ADD COLUMN IF NOT EXISTS cover_data_url TEXT;
ALTER TABLE posts ADD COLUMN IF NOT EXISTS moderation_hidden_at TIMESTAMPTZ;
UPDATE posts SET moderation_hidden_at=updated_at WHERE moderation_hidden AND moderation_hidden_at IS NULL;
ALTER TABLE sources ADD COLUMN IF NOT EXISTS description TEXT NOT NULL DEFAULT '';
ALTER TABLE sources ADD COLUMN IF NOT EXISTS last_poll_failed BOOLEAN NOT NULL DEFAULT FALSE;
UPDATE sources SET last_poll_failed=TRUE,status='active' WHERE status='error';
ALTER TABLE global_hidden_rss ADD COLUMN IF NOT EXISTS hidden_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
ALTER TABLE global_hidden_rss ADD COLUMN IF NOT EXISTS link TEXT;
UPDATE global_hidden_rss g SET link=n.link FROM (
    SELECT s.url, i.external_id, MIN(i.link) AS link
    FROM news_items i JOIN sources s ON s.id=i.source_id WHERE i.link<>'' GROUP BY s.url,i.external_id
) n WHERE g.feed_url=n.url AND g.external_id=n.external_id AND g.link IS NULL;
UPDATE global_hidden_rss g SET hidden_at=h.hidden_at FROM (
    SELECT s.url, n.external_id, MIN(n.hidden_at) AS hidden_at
    FROM hidden_news n JOIN users u ON u.id=n.user_id JOIN sources s ON s.id=n.source_id
    WHERE u.role='admin' GROUP BY s.url,n.external_id
) h WHERE g.feed_url=h.url AND g.external_id=h.external_id AND h.hidden_at<g.hidden_at;
CREATE TABLE IF NOT EXISTS deleted_rss (key VARCHAR(64) PRIMARY KEY);
