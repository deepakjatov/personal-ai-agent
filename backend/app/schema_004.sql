-- Per-user, per-workspace Streamable HTTP MCP server configurations.
CREATE TABLE mcp_servers (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL,
    organization_id uuid NOT NULL,
    name text NOT NULL,
    url text NOT NULL,
    encrypted_token bytea,
    enabled boolean NOT NULL DEFAULT true,
    enabled_tools jsonb NOT NULL DEFAULT '[]'::jsonb,
    cached_tools jsonb NOT NULL DEFAULT '[]'::jsonb,
    last_error text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (organization_id, user_id, name),
    FOREIGN KEY (organization_id, user_id) REFERENCES organization_members ON DELETE CASCADE
);
