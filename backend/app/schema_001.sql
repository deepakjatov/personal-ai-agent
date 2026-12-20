CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL,
    name text NOT NULL,
    avatar text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE auth_accounts (
    provider text NOT NULL,
    provider_user_id text NOT NULL,
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    PRIMARY KEY(provider, provider_user_id),
    UNIQUE(user_id, provider)
);
CREATE TABLE organizations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL,
    owner_id uuid NOT NULL REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE organization_members (
    organization_id uuid NOT NULL REFERENCES organizations ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    role text NOT NULL CHECK (role IN ('owner', 'admin', 'member')),
    PRIMARY KEY(organization_id, user_id)
);
CREATE INDEX member_lookup ON organization_members(user_id);
CREATE TABLE subscriptions (
    organization_id uuid PRIMARY KEY REFERENCES organizations ON DELETE CASCADE,
    plan text NOT NULL DEFAULT 'free',
    status text NOT NULL DEFAULT 'active'
);
CREATE TABLE sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    token_hash text UNIQUE NOT NULL,
    user_id uuid NOT NULL,
    organization_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    FOREIGN KEY(organization_id, user_id) REFERENCES organization_members ON DELETE CASCADE
);
CREATE INDEX session_expiry ON sessions(expires_at);
CREATE TABLE oauth_flows (
    state_hash text PRIMARY KEY,
    browser_hash text NOT NULL,
    nonce text NOT NULL,
    verifier text NOT NULL,
    session_id uuid REFERENCES sessions ON DELETE CASCADE,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '10 minutes'
);
CREATE TABLE workspaces (
    user_id uuid NOT NULL,
    organization_id uuid NOT NULL,
    version bigint NOT NULL DEFAULT 0,
    document jsonb NOT NULL DEFAULT '{}',
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(organization_id, user_id),
    FOREIGN KEY(organization_id, user_id) REFERENCES organization_members ON DELETE CASCADE
);
CREATE TABLE gmail_grants (
    user_id uuid NOT NULL,
    organization_id uuid NOT NULL,
    encrypted_token bytea NOT NULL,
    PRIMARY KEY(organization_id, user_id),
    FOREIGN KEY(organization_id, user_id) REFERENCES organization_members ON DELETE CASCADE
);
CREATE TABLE auth_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    event text NOT NULL,
    user_id uuid REFERENCES users ON DELETE SET NULL,
    organization_id uuid REFERENCES organizations ON DELETE SET NULL
);
CREATE TABLE request_limits (
    subject text PRIMARY KEY,
    requests integer NOT NULL,
    resets_at timestamptz NOT NULL
);
