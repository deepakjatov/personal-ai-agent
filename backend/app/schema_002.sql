-- Removing access revokes sessions and Gmail grants. Retain a member's private
-- chat history so that an owner cannot erase it by removing a membership.
ALTER TABLE workspaces DROP CONSTRAINT workspaces_organization_id_user_id_fkey;
ALTER TABLE workspaces ADD FOREIGN KEY (organization_id) REFERENCES organizations ON DELETE CASCADE;
ALTER TABLE workspaces ADD FOREIGN KEY (user_id) REFERENCES users ON DELETE CASCADE;
