"""Make the audit log append-only: the database refuses to change or delete its rows

Revision ID: 0006
Revises: 0005

A trigger is a small function the database runs by itself on certain actions.
These ones run before any UPDATE, DELETE or TRUNCATE on audit_events, and stop it
with an error. So even a bug in our code cannot rewrite history.

Limits, worth knowing: a database superuser can still remove the trigger. Real
deployments also give the app a database account that may only INSERT and SELECT
on this table.
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION refuse_audit_change() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events is append-only: % is not allowed', TG_OP;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_events_no_update_or_delete
        BEFORE UPDATE OR DELETE ON audit_events
        FOR EACH ROW EXECUTE FUNCTION refuse_audit_change()
        """
    )
    # TRUNCATE empties a whole table at once, so it needs its own trigger
    op.execute(
        """
        CREATE TRIGGER audit_events_no_truncate
        BEFORE TRUNCATE ON audit_events
        FOR EACH STATEMENT EXECUTE FUNCTION refuse_audit_change()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER audit_events_no_truncate ON audit_events")
    op.execute("DROP TRIGGER audit_events_no_update_or_delete ON audit_events")
    op.execute("DROP FUNCTION refuse_audit_change()")
