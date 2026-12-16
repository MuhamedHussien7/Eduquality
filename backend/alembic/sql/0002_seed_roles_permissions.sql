
-- =====================================================================
-- SEED: system roles + permissions (university_id NULL = available to all universities)
-- =====================================================================
INSERT INTO roles (university_id, name, code, scope_level, is_system, description) VALUES
 (NULL, 'Super Admin',        'super_admin',     'university', true, 'Full system administration'),
 (NULL, 'Dean',               'dean',            'faculty',    true, 'Faculty dean: views and approves all faculty reports'),
 (NULL, 'Vice Dean',          'vice_dean',       'faculty',    true, 'Vice dean: students affairs / postgraduate / community service'),
 (NULL, 'Head of Department', 'dept_head',       'department', true, 'Department head'),
 (NULL, 'Quality Officer',    'quality_officer', 'faculty',    true, 'Runs compliance checks, generates and analyzes surveys'),
 (NULL, 'Faculty Member',     'faculty_member',  'course',     true, 'Instructor: uploads course evidence, sees own survey results'),
 (NULL, 'Student',            'student',         'self',       true, 'Answers surveys, sees own recommendations');

INSERT INTO permissions (code, name, module) VALUES
 ('org.manage',              'Manage organization structure',      'organization'),
 ('user.manage',             'Manage users and roles',             'access'),
 ('framework.manage',        'Manage standards, criteria, KPIs',   'quality'),
 ('requirement.manage',      'Manage evidence requirements',       'quality'),
 ('evidence.upload',         'Upload evidence',                    'quality'),
 ('evidence.review',         'Review / approve evidence',          'quality'),
 ('compliance.run',          'Run compliance / gap check',         'compliance'),
 ('compliance.view',         'View compliance reports',            'compliance'),
 ('survey_template.manage',  'Manage survey templates',            'survey'),
 ('survey.generate',         'Bulk-generate surveys from schedule','survey'),
 ('survey.respond',          'Answer surveys',                     'survey'),
 ('survey.analyze',          'Run survey analysis',                'survey'),
 ('survey.view_results',     'View survey results',                'survey'),
 ('report.generate',         'Generate reports',                   'reports'),
 ('report.approve',          'Approve reports',                    'reports'),
 ('plan.manage',             'Manage improvement plans',           'improvement'),
 ('plan.view',               'View improvement plans',             'improvement'),
 ('chatbot.use',             'Use QA chatbot',                     'chatbot'),
 ('prediction.view',         'View risk predictions',              'ai');

-- role -> permission matrix
INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r CROSS JOIN permissions p WHERE r.code = 'super_admin';

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code IN
 ('compliance.view','survey.view_results','report.approve','plan.view','plan.manage','chatbot.use','prediction.view')
WHERE r.code = 'dean';

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code IN
 ('compliance.view','survey.view_results','report.approve','plan.view','chatbot.use','prediction.view')
WHERE r.code = 'vice_dean';

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code IN
 ('compliance.view','survey.view_results','plan.view','plan.manage','evidence.review','chatbot.use','prediction.view')
WHERE r.code = 'dept_head';

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code IN
 ('framework.manage','requirement.manage','evidence.upload','evidence.review','compliance.run','compliance.view',
  'survey_template.manage','survey.generate','survey.analyze','survey.view_results','report.generate',
  'plan.manage','plan.view','chatbot.use')
WHERE r.code = 'quality_officer';

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code IN
 ('evidence.upload','survey.view_results','plan.view','chatbot.use')
WHERE r.code = 'faculty_member';

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r JOIN permissions p ON p.code IN ('survey.respond','chatbot.use')
WHERE r.code = 'student';
