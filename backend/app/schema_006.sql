-- Per-user, per-workspace encrypted API keys for cloud LLM providers.
CREATE TABLE provider_keys (
    user_id uuid NOT NULL,
    organization_id uuid NOT NULL,
    provider text NOT NULL CHECK (provider IN ('openai', 'gemini', 'mistral')),
    encrypted_key bytea NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (organization_id, user_id, provider),
    FOREIGN KEY (organization_id, user_id) REFERENCES organization_members ON DELETE CASCADE
);
