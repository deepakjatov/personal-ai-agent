-- Upgrade existing Gmail connections without reauthorizing or decrypting them.
ALTER TABLE gmail_grants RENAME TO google_grants;
ALTER TABLE google_grants ADD COLUMN service text NOT NULL DEFAULT 'gmail';
ALTER TABLE google_grants ALTER COLUMN service DROP DEFAULT;
ALTER TABLE google_grants DROP CONSTRAINT gmail_grants_pkey;
ALTER TABLE google_grants ADD PRIMARY KEY (organization_id, user_id, service);
ALTER TABLE google_grants ADD CHECK (service IN ('gmail', 'drive'));

-- A NULL service is a login. Older session-bound flows were all Gmail.
ALTER TABLE oauth_flows ADD COLUMN service text;
UPDATE oauth_flows SET service='gmail' WHERE session_id IS NOT NULL;
ALTER TABLE oauth_flows ADD CHECK ((service IS NULL) = (session_id IS NULL));
ALTER TABLE oauth_flows ADD CHECK (service IN ('gmail', 'drive'));
