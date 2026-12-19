"""Survey intro text: use the faculty's official wording (same as the original Microsoft Form)."""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

OLD = "عزيزي الطالب، رأيك يساعدنا على تطوير المقرر. الاستبانة مجهولة الهوية ولن تؤثر على درجاتك."

# Paragraphs are separated by a blank line; **text** is shown in bold on the student page.
NEW = (
    "عزيزي طالب كلية الحاسبات والذكاء الاصطناعي – جامعة بني سويف،\n\n"
    "نرجو منك التكرّم باستكمال **هذا الاستبيان** من خلال الإجابة على الأسئلة التالية، وذلك بهدف تحسين جودة "
    "المقرّر الدراسي اعتمادًا على التغذية الراجعة التي تزوّدنا بها. نؤكد لك أن جميع الإجابات ستُعامل بسرية "
    "تامة، حيث تُجمع استجاباتك مع استجابات الآخرين من خلال آلية لا تتيح التعرف على هوية أي مشارك. وسيُستخدم "
    "ملخّص الآراء في التخطيط لتطوير وتحسين جودة المقررات الدراسية.\n\n"
    "شكرًا لتعاونك ومساهمتك القيّمة. 💐"
)


def _swap(old, new):
    bind = op.get_bind()
    bind.exec_driver_sql("UPDATE survey_templates SET intro_pattern = %s WHERE intro_pattern = %s", (new, old))
    # surveys that were already generated keep a copy of the text: update those too
    bind.exec_driver_sql("UPDATE surveys SET description = %s WHERE description = %s", (new, old))


def upgrade() -> None:
    _swap(OLD, NEW)


def downgrade() -> None:
    _swap(NEW, OLD)
