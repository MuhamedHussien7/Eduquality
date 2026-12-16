
-- =====================================================================
-- SEED: Course evaluation survey template (Beni-Suef Univ. - Faculty of Computers & AI)
-- 5 sections / 17 Likert questions + 3 open questions
-- Satisfaction % = mean score (1..5) x 20
--   < 70  : dissatisfied | 70-80 : satisfied | >= 80 : practice consistently achieved
-- =====================================================================

INSERT INTO universities (name, code, country, city)
VALUES ('Beni-Suef University', 'BSU', 'Egypt', 'Beni Suef')
ON CONFLICT (code) DO NOTHING;

WITH tpl AS (
    INSERT INTO survey_templates
        (university_id, name, description, survey_type, target_audience,
         title_pattern, intro_pattern, language, is_anonymous_default)
    SELECT id,
           'استبانة تقييم مقرر دراسي',
           'استبانة الطلاب لتقييم المقررات: 17 سؤالا محدد الإجابة (مقياس ليكرت) و3 أسئلة مفتوحة',
           'course_evaluation', 'students',
           'استبانة مقرر {course_name} ({course_code}) - الفصل الدراسي {semester} - العام الجامعي {academic_year}',
           'عزيزي الطالب، رأيك يساعدنا على تطوير المقرر. الاستبانة مجهولة الهوية ولن تؤثر على درجاتك.',
           'ar', true
    FROM universities WHERE code = 'BSU'
    RETURNING id
),
sec AS (
    INSERT INTO survey_template_sections (template_id, title, display_order)
    SELECT tpl.id, v.title, v.ord
    FROM tpl, (VALUES
        (1, 'تقييم أهداف ومحتوى ومكونات المقرر'),
        (2, 'تقييم عضو/أعضاء هيئة التدريس'),
        (3, 'أسئلة خاصة بما حدث خلال المقرر'),
        (4, 'أساليب التقييم (الامتحانات والتقييمات)'),
        (5, 'التقويم العام للمقرر'),
        (6, 'أسئلة مفتوحة')
    ) AS v(ord, title)
    RETURNING id, template_id, display_order
),
q AS (
    INSERT INTO survey_template_questions
        (template_id, section_id, question_text, question_type, is_required,
         scale_min, scale_max, display_order)
    SELECT s.template_id, s.id, v.txt, v.typ, (v.typ = 'likert'),
           CASE WHEN v.typ = 'likert' THEN 1 END,
           CASE WHEN v.typ = 'likert' THEN 5 END,
           v.ord
    FROM sec s
    JOIN (VALUES
        (1, 1,  'الأهداف الأساسية للمقرر (المعلومات والمهارات التي صمم لتنميتها) واضحة', 'likert'),
        (1, 2,  'متطلبات النجاح في المقرر (الواجبات، الأنشطة والتقييم) واضحة بالنسبة لي', 'likert'),
        (1, 3,  'مصادر مساعدتي (ساعات مكتبية، وسائل تواصل، ومصادر تعلم) واضحة ومتاحة', 'likert'),
        (1, 4,  'كل ما تم تقديمه في المقرر حديث ومفيد (المحتوى النظري/العملي، المراجع، التطبيقات)', 'likert'),
        (2, 5,  'يلتزم عضو هيئة التدريس بتدريس المقرر كاملا (يلتزم بالجدول، الوقت،...)', 'likert'),
        (2, 6,  'لدى عضو هيئة التدريس إلمام كامل بمحتوى المقرر الذي يقدمه', 'likert'),
        (2, 7,  'عضو هيئة التدريس موجود للمساعدة خلال الساعات المكتبية', 'likert'),
        (2, 8,  'أستاذ المادة مهتم بتقدمي الدراسي ويشجعني على إلقاء الأسئلة وتطوير أفكاري', 'likert'),
        (3, 9,  'تم استخدام التكنولوجيا في التدريس بشكل فعال لدعم تعليمي في هذا المقرر', 'likert'),
        (3, 10, 'ساعد ما طُلب مني (الأنشطة، المهام،...) في تطوير معرفتي ومهاراتي', 'likert'),
        (3, 11, 'ساعدني هذا المقرر في تحسين قدرتي على التفكير وحل المشكلات', 'likert'),
        (3, 12, 'ساعدني هذا المقرر على تحسين مهارات الاتصال بفاعلية والعمل في فريق', 'likert'),
        (4, 13, 'يتم توضيح طرق التقييم/الامتحان وتوزيع الدرجات في بداية المقرر', 'likert'),
        (4, 14, 'يُقيَّم الطلاب بوسائل متنوعة (أعمال فصلية - امتحان عملي/نظري/شفهي،...)', 'likert'),
        (4, 15, 'كان تصحيح واجباتي واختباراتي عادلا وتم إعلان الدرجات في وقت معقول', 'likert'),
        (4, 16, 'يدرب أستاذ المادة الطلاب على نماذج للأسئلة ويعطي تغذية راجعة عن النتائج', 'likert'),
        (5, 17, 'أشعر بالرضا بشكل عام عن مستوى جودة هذا المقرر', 'likert'),
        (6, 18, 'ما الذي أعجبك بشكل كبير في هذا المقرر؟', 'text'),
        (6, 19, 'ما الذي لم يعجبك بشكل كبير في هذا المقرر؟', 'text'),
        (6, 20, 'ما الاقتراحات التي لديك لتحسين هذا المقرر؟', 'text')
    ) AS v(sec_ord, ord, txt, typ) ON v.sec_ord = s.display_order
    RETURNING id, question_type
)
INSERT INTO survey_question_options (question_id, option_text, option_value, display_order)
SELECT q.id, o.txt, o.val, o.ord
FROM q
CROSS JOIN (VALUES
    ('أوافق بشدة',       5, 1),
    ('أوافق',            4, 2),
    ('صحيح إلى حد ما',   3, 3),
    ('لا أوافق',         2, 4),
    ('لا أوافق بشدة',    1, 5)
) AS o(txt, val, ord)
WHERE q.question_type = 'likert';

