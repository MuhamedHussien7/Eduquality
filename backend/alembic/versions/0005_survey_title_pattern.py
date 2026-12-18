"""Survey title: the semester name already says 'الفصل ...', so drop the duplicated word."""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

OLD = "استبانة مقرر {course_name} ({course_code}) - الفصل الدراسي {semester} - العام الجامعي {academic_year}"
NEW = "استبانة مقرر {course_name} ({course_code}) - {semester} - العام الجامعي {academic_year}"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        "UPDATE survey_templates SET title_pattern = %s WHERE title_pattern = %s", (NEW, OLD))


def downgrade() -> None:
    op.get_bind().exec_driver_sql(
        "UPDATE survey_templates SET title_pattern = %s WHERE title_pattern = %s", (OLD, NEW))
