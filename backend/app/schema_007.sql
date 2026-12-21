-- Allow Groq API keys in per-user, per-workspace provider_keys.
ALTER TABLE provider_keys DROP CONSTRAINT IF EXISTS provider_keys_provider_check;
ALTER TABLE provider_keys ADD CONSTRAINT provider_keys_provider_check
    CHECK (provider IN ('openai', 'gemini', 'mistral', 'groq'));
