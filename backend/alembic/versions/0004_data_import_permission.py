"""Permission for importing students / courses / enrollments from Excel"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        INSERT INTO permissions (code, name, module)
        VALUES ('data.import', 'Import students, courses and enrollments from Excel', 'data')
        ON CONFLICT (code) DO NOTHING
    """)
    op.execute("""
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code = 'data.import'
        WHERE r.code IN ('super_admin', 'quality_officer') AND r.university_id IS NULL
        ON CONFLICT (role_id, permission_id) DO NOTHING
    """)


def downgrade() -> None:
    op.execute("DELETE FROM role_permissions WHERE permission_id IN (SELECT id FROM permissions WHERE code = 'data.import')")
    op.execute("DELETE FROM permissions WHERE code = 'data.import'")
