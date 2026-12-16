"""Seed the course evaluation survey template"""
from pathlib import Path

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0003_seed_survey_template.sql"


def upgrade() -> None:
    # exec_driver_sql sends the file as-is (no :bind or %-format parsing)
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8").replace("%", "%%"))


def downgrade() -> None:
    op.execute("DELETE FROM survey_templates WHERE name = 'استبانة تقييم مقرر دراسي'")
