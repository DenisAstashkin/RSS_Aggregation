-- Historical posts were explicitly private; publish them from the editor when intended.
ALTER TABLE posts ADD COLUMN IF NOT EXISTS published_at TIMESTAMPTZ;
ALTER TABLE posts ADD COLUMN IF NOT EXISTS moderation_hidden BOOLEAN NOT NULL DEFAULT FALSE;
CREATE TABLE IF NOT EXISTS global_hidden_rss (
    key VARCHAR(64) PRIMARY KEY,
    feed_url TEXT NOT NULL,
    external_id VARCHAR(512) NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_global_hidden_rss_external_id ON global_hidden_rss (external_id);

-- Existing moderator decisions apply to all copies of this feed entry.
-- Never elevate a reader's old personal hide to a university-wide decision.
INSERT INTO global_hidden_rss (key, feed_url, external_id)
SELECT DISTINCT encode(sha256(convert_to(char_length(s.url)::text || ':' || s.url || h.external_id, 'UTF8')), 'hex'),
       s.url, h.external_id
FROM hidden_news h JOIN users u ON u.id=h.user_id JOIN sources s ON s.id=h.source_id
WHERE u.role='admin'
ON CONFLICT (key) DO NOTHING;
