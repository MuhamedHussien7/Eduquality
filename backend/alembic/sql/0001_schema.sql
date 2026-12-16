-- =====================================================================
-- EduQuality AI  |  PostgreSQL schema  |  72 tables
-- Run order matters (foreign keys). Run the whole file in one go.
-- =====================================================================

-- ---------------------------------------------------------------------
-- PHASE 1: Organization & Academic Calendar
-- ---------------------------------------------------------------------
CREATE TABLE universities (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        varchar(200) NOT NULL,
    code        varchar(50)  NOT NULL UNIQUE,
    country     varchar(100),
    city        varchar(100),
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE faculties (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    name          varchar(200) NOT NULL,
    code          varchar(50)  NOT NULL,
    description   text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (university_id, code)
);

CREATE TABLE departments (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    faculty_id  bigint NOT NULL REFERENCES faculties(id) ON DELETE CASCADE,
    name        varchar(200) NOT NULL,
    code        varchar(50)  NOT NULL,
    description text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (faculty_id, code)
);

CREATE TABLE programs (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    department_id  bigint NOT NULL REFERENCES departments(id) ON DELETE CASCADE,
    name           varchar(200) NOT NULL,
    code           varchar(50)  NOT NULL,
    degree_type    varchar(50),
    duration_years int CHECK (duration_years > 0),
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (department_id, code)
);

CREATE TABLE academic_years (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    name          varchar(50) NOT NULL,          -- e.g. 2025/2026
    start_date    date NOT NULL,
    end_date      date NOT NULL,
    is_current    boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (university_id, name),
    CHECK (end_date > start_date)
);
-- only one current academic year per university
CREATE UNIQUE INDEX uq_academic_years_current
    ON academic_years (university_id) WHERE is_current;

CREATE TABLE semesters (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    academic_year_id bigint NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    name             varchar(50) NOT NULL,       -- Fall / Spring / Summer
    start_date       date NOT NULL,
    end_date         date NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (academic_year_id, name),
    CHECK (end_date > start_date)
);

-- ---------------------------------------------------------------------
-- PHASE 2: Users, Roles & Access
-- ---------------------------------------------------------------------
CREATE TABLE users (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         varchar(255) NOT NULL,
    password_hash varchar(255) NOT NULL,
    first_name    varchar(100) NOT NULL,
    last_name     varchar(100) NOT NULL,
    phone         varchar(30),
    is_active     boolean NOT NULL DEFAULT true,
    is_verified   boolean NOT NULL DEFAULT false,
    last_login    timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_users_email ON users (lower(email));

-- university_id NULL = system-wide role (dean, quality_officer, student ...)
CREATE TABLE roles (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id bigint REFERENCES universities(id) ON DELETE CASCADE,
    name          varchar(100) NOT NULL,
    description   text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    code          varchar(50) NOT NULL,
    scope_level   varchar(30) NOT NULL DEFAULT 'university'
        CHECK (scope_level IN ('university','faculty','department','program','course','self')),
    is_system     boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX uq_roles_code ON roles (COALESCE(university_id, 0), code);

CREATE TABLE permissions (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        varchar(100) NOT NULL UNIQUE,    -- e.g. survey.create
    name        varchar(150) NOT NULL,
    module      varchar(100) NOT NULL,
    description text
);

CREATE TABLE user_roles (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id       bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role_id       bigint NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    university_id bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    assigned_at   timestamptz NOT NULL DEFAULT now(),
    assigned_by   bigint REFERENCES users(id) ON DELETE SET NULL,
    faculty_id    bigint REFERENCES faculties(id) ON DELETE CASCADE,
    department_id bigint REFERENCES departments(id) ON DELETE CASCADE,
    program_id    bigint REFERENCES programs(id) ON DELETE CASCADE
);
-- same role can't be assigned twice on the same scope
CREATE UNIQUE INDEX uq_user_roles_scope ON user_roles (
    user_id, role_id,
    COALESCE(faculty_id, 0), COALESCE(department_id, 0), COALESCE(program_id, 0)
);

CREATE TABLE role_permissions (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    role_id       bigint NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    permission_id bigint NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
    UNIQUE (role_id, permission_id)
);

CREATE TABLE audit_logs (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id bigint REFERENCES universities(id) ON DELETE SET NULL,
    user_id       bigint REFERENCES users(id) ON DELETE SET NULL,
    action        varchar(100) NOT NULL,
    entity_type   varchar(100),
    entity_id     bigint,                        -- polymorphic: intentionally NO foreign key
    details       text,
    ip_address    varchar(50),
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE notifications (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id     bigint REFERENCES universities(id) ON DELETE CASCADE,
    user_id           bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title             varchar(200) NOT NULL,
    message           text,
    notification_type varchar(100),
    is_read           boolean NOT NULL DEFAULT false,
    created_at        timestamptz NOT NULL DEFAULT now(),
    read_at           timestamptz
);

-- ---------------------------------------------------------------------
-- PHASE 3: Chatbot & RAG Knowledge Base
-- ---------------------------------------------------------------------
CREATE TABLE chat_sessions (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id   bigint REFERENCES universities(id) ON DELETE CASCADE,
    user_id         bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title           varchar(200),
    started_at      timestamptz NOT NULL DEFAULT now(),
    last_message_at timestamptz
);

CREATE TABLE chat_messages (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chat_session_id bigint NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    sender_type     varchar(30) NOT NULL CHECK (sender_type IN ('user','assistant','system')),
    message_text    text NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE knowledge_documents (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id   bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    uploaded_by     bigint REFERENCES users(id) ON DELETE SET NULL,
    title           varchar(200) NOT NULL,
    description     text,
    file_url        varchar(500) NOT NULL,
    language        varchar(20),
    document_status varchar(30) NOT NULL DEFAULT 'uploaded'
        CHECK (document_status IN ('uploaded','processing','indexed','failed')),
    uploaded_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE document_chunks (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id         bigint NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    chunk_index         int NOT NULL,
    chunk_text          text NOT NULL,
    embedding_reference varchar(500),            -- id/key inside FAISS or Chroma
    created_at          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (document_id, chunk_index)
);

-- ---------------------------------------------------------------------
-- PHASE 4: Students & Courses (LMS core)
-- ---------------------------------------------------------------------
CREATE TABLE students (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         bigint NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    university_id   bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    program_id      bigint REFERENCES programs(id) ON DELETE SET NULL,
    student_code    varchar(50) NOT NULL,
    enrollment_date date,
    current_level   int,
    academic_status varchar(30) NOT NULL DEFAULT 'active',
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (university_id, student_code)
);

CREATE TABLE courses (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    department_id bigint REFERENCES departments(id) ON DELETE SET NULL,
    course_code   varchar(50) NOT NULL,
    name          varchar(200) NOT NULL,
    description   text,
    credit_hours  int,
    is_active     boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (university_id, course_code)
);

CREATE TABLE course_sections (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    course_id     bigint NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    semester_id   bigint NOT NULL REFERENCES semesters(id) ON DELETE CASCADE,
    section_code  varchar(50) NOT NULL,
    capacity      int,
    delivery_mode varchar(30),                   -- onsite / online / hybrid
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (course_id, semester_id, section_code)
);

CREATE TABLE enrollments (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    student_id        bigint NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    course_section_id bigint NOT NULL REFERENCES course_sections(id) ON DELETE CASCADE,
    enrollment_date   date,
    enrollment_status varchar(30) NOT NULL DEFAULT 'enrolled',
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (student_id, course_section_id)
);

CREATE TABLE student_requests (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    student_id   bigint NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    request_type varchar(100) NOT NULL,
    subject      varchar(200),
    description  text,
    status       varchar(30) NOT NULL DEFAULT 'open',
    assigned_to  bigint REFERENCES users(id) ON DELETE SET NULL,
    submitted_at timestamptz,
    resolved_at  timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE academic_records (
    id                     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    student_id             bigint NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    semester_id            bigint NOT NULL REFERENCES semesters(id) ON DELETE CASCADE,
    gpa                    decimal(4,2) CHECK (gpa BETWEEN 0 AND 5),
    earned_credit_hours    int,
    attempted_credit_hours int,
    academic_standing      varchar(50),
    created_at             timestamptz NOT NULL DEFAULT now(),
    updated_at             timestamptz NOT NULL DEFAULT now(),
    UNIQUE (student_id, semester_id)
);

CREATE TABLE faculty_members (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id           bigint NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    university_id     bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    department_id     bigint REFERENCES departments(id) ON DELETE SET NULL,
    employee_code     varchar(50) NOT NULL,
    academic_title    varchar(100),
    specialization    varchar(150),
    employment_status varchar(30) NOT NULL DEFAULT 'active',
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (university_id, employee_code)
);

CREATE TABLE instructor_assignments (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    faculty_member_id bigint NOT NULL REFERENCES faculty_members(id) ON DELETE CASCADE,
    course_section_id bigint NOT NULL REFERENCES course_sections(id) ON DELETE CASCADE,
    assignment_role   varchar(50) NOT NULL DEFAULT 'instructor',   -- instructor / TA
    assigned_at       timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (faculty_member_id, course_section_id, assignment_role)
);

CREATE TABLE attendance_sessions (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    course_section_id bigint NOT NULL REFERENCES course_sections(id) ON DELETE CASCADE,
    session_date      date NOT NULL,
    start_time        time,
    end_time          time,
    session_type      varchar(50),
    topic             varchar(200),
    created_by        bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE attendance_records (
    id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    attendance_session_id bigint NOT NULL REFERENCES attendance_sessions(id) ON DELETE CASCADE,
    student_id            bigint NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    attendance_status     varchar(30) NOT NULL
        CHECK (attendance_status IN ('present','absent','late','excused')),
    notes                 text,
    recorded_at           timestamptz NOT NULL DEFAULT now(),
    recorded_by           bigint REFERENCES users(id) ON DELETE SET NULL,
    UNIQUE (attendance_session_id, student_id)
);

CREATE TABLE assessments (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    course_section_id bigint NOT NULL REFERENCES course_sections(id) ON DELETE CASCADE,
    title             varchar(200) NOT NULL,
    assessment_type   varchar(50),               -- quiz / midterm / final / project
    total_marks       decimal(7,2) NOT NULL CHECK (total_marks > 0),
    weight_percentage decimal(5,2) CHECK (weight_percentage BETWEEN 0 AND 100),
    assessment_date   date,
    created_by        bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE grades (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assessment_id  bigint NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    student_id     bigint NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    marks_obtained decimal(7,2) CHECK (marks_obtained >= 0),
    feedback       text,
    graded_by      bigint REFERENCES users(id) ON DELETE SET NULL,
    graded_at      timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (assessment_id, student_id)
);

CREATE TABLE assignments (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    course_section_id bigint NOT NULL REFERENCES course_sections(id) ON DELETE CASCADE,
    title             varchar(200) NOT NULL,
    description       text,
    max_marks         decimal(7,2),
    due_date          timestamptz,
    created_by        bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE submissions (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assignment_id     bigint NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
    student_id        bigint NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    submission_file   varchar(500),
    submission_text   text,
    submitted_at      timestamptz,
    submission_status varchar(30) NOT NULL DEFAULT 'submitted',
    marks_obtained    decimal(7,2),
    feedback          text,
    UNIQUE (assignment_id, student_id)
);

CREATE TABLE course_materials (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    course_section_id bigint NOT NULL REFERENCES course_sections(id) ON DELETE CASCADE,
    title             varchar(200) NOT NULL,
    description       text,
    file_url          varchar(500),
    material_type     varchar(50),
    uploaded_by       bigint REFERENCES users(id) ON DELETE SET NULL,
    uploaded_at       timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- PHASE 5: Quality Framework & Evidence
-- ---------------------------------------------------------------------
CREATE TABLE quality_frameworks (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    name          varchar(200) NOT NULL,
    description   text,
    version       varchar(50),
    is_active     boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE standards (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    framework_id bigint NOT NULL REFERENCES quality_frameworks(id) ON DELETE CASCADE,
    code         varchar(50) NOT NULL,
    name         varchar(200) NOT NULL,
    description  text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (framework_id, code)
);

CREATE TABLE criteria (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    standard_id bigint NOT NULL REFERENCES standards(id) ON DELETE CASCADE,
    code        varchar(50) NOT NULL,
    name        varchar(200) NOT NULL,
    description text,
    weight      decimal(5,2) CHECK (weight >= 0),
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (standard_id, code)
);

CREATE TABLE kpis (
    id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    criteria_id           bigint NOT NULL REFERENCES criteria(id) ON DELETE CASCADE,
    name                  varchar(200) NOT NULL,
    description           text,
    formula               text,
    unit                  varchar(50),
    target_value          decimal(12,2),
    measurement_frequency varchar(50),
    created_at            timestamptz NOT NULL DEFAULT now(),
    updated_at            timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE kpi_values (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kpi_id           bigint NOT NULL REFERENCES kpis(id) ON DELETE CASCADE,
    semester_id      bigint REFERENCES semesters(id) ON DELETE SET NULL,
    measured_value   decimal(12,2) NOT NULL,
    measurement_date date,
    data_source      varchar(200),
    notes            text,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE evidence (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id     bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    criteria_id       bigint REFERENCES criteria(id) ON DELETE SET NULL,
    kpi_id            bigint REFERENCES kpis(id) ON DELETE SET NULL,
    title             varchar(200) NOT NULL,
    description       text,
    file_url          varchar(500),
    evidence_type     varchar(50),
    uploaded_by       bigint REFERENCES users(id) ON DELETE SET NULL,
    uploaded_at       timestamptz NOT NULL DEFAULT now(),
    review_status     varchar(30) NOT NULL DEFAULT 'pending'
        CHECK (review_status IN ('pending','approved','rejected','needs_revision')),
    faculty_id        bigint REFERENCES faculties(id) ON DELETE SET NULL,
    department_id     bigint REFERENCES departments(id) ON DELETE SET NULL,
    program_id        bigint REFERENCES programs(id) ON DELETE SET NULL,
    semester_id       bigint REFERENCES semesters(id) ON DELETE SET NULL,
    course_section_id bigint REFERENCES course_sections(id) ON DELETE SET NULL,
    document_id       bigint REFERENCES knowledge_documents(id) ON DELETE SET NULL
);

CREATE TABLE quality_assessments (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id     bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    criteria_id       bigint NOT NULL REFERENCES criteria(id) ON DELETE CASCADE,
    semester_id       bigint REFERENCES semesters(id) ON DELETE SET NULL,
    assessed_by       bigint REFERENCES users(id) ON DELETE SET NULL,
    score             decimal(5,2) CHECK (score BETWEEN 0 AND 100),
    assessment_status varchar(30) NOT NULL DEFAULT 'draft',
    findings          text,
    assessment_date   date,
    created_at        timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- PHASE 5b (NEW): Evidence requirements  (what the admin uploads once)
-- ---------------------------------------------------------------------
CREATE TABLE evidence_requirements (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id      bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    criteria_id        bigint NOT NULL REFERENCES criteria(id) ON DELETE CASCADE,
    kpi_id             bigint REFERENCES kpis(id) ON DELETE SET NULL,
    code               varchar(50) NOT NULL,
    title              varchar(250) NOT NULL,
    description        text,
    evidence_type      varchar(50),
    is_mandatory       boolean NOT NULL DEFAULT true,
    accepted_formats   varchar(100),                 -- pdf,docx,xlsx
    required_frequency varchar(30),                  -- per_semester / yearly / once
    max_age_months     int CHECK (max_age_months > 0),
    scope_level        varchar(30) NOT NULL DEFAULT 'program'
        CHECK (scope_level IN ('university','faculty','department','program','course')),
    ai_hints           jsonb,                        -- keywords/synonyms for the AI matcher
    is_active          boolean NOT NULL DEFAULT true,
    created_by         bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (university_id, code)
);

CREATE TABLE evidence_requirement_links (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    evidence_id    bigint NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,
    requirement_id bigint NOT NULL REFERENCES evidence_requirements(id) ON DELETE CASCADE,
    link_source    varchar(20) NOT NULL DEFAULT 'manual'
        CHECK (link_source IN ('manual','ai')),
    ai_confidence  decimal(6,5) CHECK (ai_confidence BETWEEN 0 AND 1),
    ai_reasoning   text,
    review_status  varchar(20) NOT NULL DEFAULT 'pending'
        CHECK (review_status IN ('pending','confirmed','rejected')),
    reviewed_by    bigint REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at    timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (evidence_id, requirement_id)
);

-- ---------------------------------------------------------------------
-- PHASE 6: AI Models, Feedback & Prediction
-- ---------------------------------------------------------------------
CREATE TABLE model_versions (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_name         varchar(150) NOT NULL,
    model_type         varchar(100) NOT NULL,        -- sentiment / topic / risk / embedding
    version            varchar(50) NOT NULL,
    framework          varchar(100),
    evaluation_metrics text,
    model_file_url     varchar(500),
    is_active          boolean NOT NULL DEFAULT false,
    created_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (model_name, version)
);

-- survey_answer_id / survey_id FKs are added later (ALTER) because the survey tables don't exist yet
CREATE TABLE feedback (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id     bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    student_id        bigint REFERENCES students(id) ON DELETE SET NULL,   -- NULL when anonymous
    course_section_id bigint REFERENCES course_sections(id) ON DELETE SET NULL,
    comment           text NOT NULL,
    language          varchar(20),
    feedback_category varchar(100),
    is_anonymous      boolean NOT NULL DEFAULT false,
    submitted_at      timestamptz NOT NULL DEFAULT now(),
    survey_answer_id  bigint,
    survey_id         bigint
);

CREATE TABLE sentiment_results (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    feedback_id      bigint NOT NULL REFERENCES feedback(id) ON DELETE CASCADE,
    model_version_id bigint NOT NULL REFERENCES model_versions(id),
    sentiment_label  varchar(50) NOT NULL,           -- positive / neutral / negative
    confidence       decimal(6,5) CHECK (confidence BETWEEN 0 AND 1),
    analyzed_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE topic_results (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    feedback_id      bigint NOT NULL REFERENCES feedback(id) ON DELETE CASCADE,
    model_version_id bigint NOT NULL REFERENCES model_versions(id),
    topic_label      varchar(150) NOT NULL,
    confidence       decimal(6,5) CHECK (confidence BETWEEN 0 AND 1),
    analyzed_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE risk_predictions (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    student_id           bigint NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    semester_id          bigint NOT NULL REFERENCES semesters(id) ON DELETE CASCADE,
    model_version_id     bigint NOT NULL REFERENCES model_versions(id),
    risk_level           varchar(30) NOT NULL CHECK (risk_level IN ('low','medium','high')),
    risk_probability     decimal(6,5) CHECK (risk_probability BETWEEN 0 AND 1),
    contributing_factors text,
    generated_at         timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE recommendations (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    student_id          bigint NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    risk_prediction_id  bigint REFERENCES risk_predictions(id) ON DELETE SET NULL,
    model_version_id    bigint REFERENCES model_versions(id),
    recommendation_type varchar(100),
    title               varchar(200) NOT NULL,
    description         text,
    status              varchar(30) NOT NULL DEFAULT 'new',
    created_at          timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- PHASE 7 (NEW): Report templates  (must exist before survey_templates)
-- ---------------------------------------------------------------------
CREATE TABLE report_templates (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    name          varchar(200) NOT NULL,
    report_kind   varchar(30) NOT NULL
        CHECK (report_kind IN ('survey_analysis','compliance','improvement','custom')),
    description   text,
    language      varchar(20),
    output_format varchar(20) NOT NULL DEFAULT 'pdf'
        CHECK (output_format IN ('pdf','docx','html','xlsx')),
    is_active     boolean NOT NULL DEFAULT true,
    created_by    bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE report_template_sections (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    template_id   bigint NOT NULL REFERENCES report_templates(id) ON DELETE CASCADE,
    title         varchar(200) NOT NULL,
    section_type  varchar(30) NOT NULL,              -- summary / table / chart / text / gaps
    config        jsonb,
    display_order int NOT NULL DEFAULT 0,
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- PHASE 8 (NEW): Survey Templates & Bulk Generation
-- ---------------------------------------------------------------------
CREATE TABLE survey_templates (
    id                        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id             bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    name                      varchar(200) NOT NULL,
    description               text,
    survey_type               varchar(50) NOT NULL DEFAULT 'course_evaluation',
    target_audience           varchar(30) NOT NULL DEFAULT 'students'
        CHECK (target_audience IN ('students','faculty','staff','graduates','employers')),
    title_pattern             varchar(300),   -- e.g. 'Evaluation of {course_name} - {semester} {year}'
    intro_pattern             text,
    language                  varchar(20),
    is_anonymous_default      boolean NOT NULL DEFAULT true,
    -- satisfaction bands (percent): below low_below = dissatisfied, from excellent_from = excellent
    satisfaction_thresholds   jsonb NOT NULL DEFAULT '{"low_below":70,"excellent_from":80}',
    default_report_template_id bigint REFERENCES report_templates(id) ON DELETE SET NULL,
    version                   int NOT NULL DEFAULT 1,
    is_active                 boolean NOT NULL DEFAULT true,
    created_by                bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at                timestamptz NOT NULL DEFAULT now(),
    updated_at                timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE survey_template_sections (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    template_id   bigint NOT NULL REFERENCES survey_templates(id) ON DELETE CASCADE,
    title         varchar(200) NOT NULL,
    description   text,
    display_order int NOT NULL DEFAULT 0
);

CREATE TABLE survey_template_questions (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    template_id   bigint NOT NULL REFERENCES survey_templates(id) ON DELETE CASCADE,
    section_id    bigint REFERENCES survey_template_sections(id) ON DELETE SET NULL,
    question_text text NOT NULL,
    question_type varchar(30) NOT NULL
        CHECK (question_type IN ('likert','single_choice','multi_choice','text','number','yes_no')),
    is_required   boolean NOT NULL DEFAULT true,
    scale_min     int,
    scale_max     int,
    display_order int NOT NULL DEFAULT 0,
    criteria_id   bigint REFERENCES criteria(id) ON DELETE SET NULL,   -- link to quality standard
    kpi_id        bigint REFERENCES kpis(id) ON DELETE SET NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    CHECK (scale_max IS NULL OR scale_min IS NULL OR scale_max > scale_min)
);

CREATE TABLE survey_question_options (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_id   bigint NOT NULL REFERENCES survey_template_questions(id) ON DELETE CASCADE,
    option_text   varchar(300) NOT NULL,
    option_value  decimal(6,2),
    display_order int NOT NULL DEFAULT 0
);

CREATE TABLE semester_survey_cycles (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    semester_id   bigint NOT NULL REFERENCES semesters(id) ON DELETE CASCADE,
    template_id   bigint NOT NULL REFERENCES survey_templates(id),
    open_date     date,
    close_date    date,
    status        varchar(30) NOT NULL DEFAULT 'planned'
        CHECK (status IN ('planned','open','closed','analyzed')),
    created_by    bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (semester_id, template_id),
    CHECK (close_date IS NULL OR open_date IS NULL OR close_date >= open_date)
);

CREATE TABLE schedule_uploads (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    semester_id   bigint NOT NULL REFERENCES semesters(id) ON DELETE CASCADE,
    program_id    bigint REFERENCES programs(id) ON DELETE SET NULL,
    department_id bigint REFERENCES departments(id) ON DELETE SET NULL,
    level         int,
    file_url      varchar(500) NOT NULL,
    parse_status  varchar(30) NOT NULL DEFAULT 'pending'
        CHECK (parse_status IN ('pending','parsing','parsed','failed')),
    uploaded_by   bigint REFERENCES users(id) ON DELETE SET NULL,
    uploaded_at   timestamptz NOT NULL DEFAULT now(),
    parsed_at     timestamptz
);

CREATE TABLE schedule_entries (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    schedule_upload_id bigint NOT NULL REFERENCES schedule_uploads(id) ON DELETE CASCADE,
    course_section_id  bigint REFERENCES course_sections(id) ON DELETE SET NULL,  -- filled after matching
    raw_course_code    varchar(50),
    raw_course_name    varchar(200),
    raw_instructor     varchar(200),
    day_of_week        smallint CHECK (day_of_week BETWEEN 0 AND 6),
    start_time         time,
    end_time           time,
    room               varchar(100),
    match_status       varchar(20) NOT NULL DEFAULT 'unmatched'
        CHECK (match_status IN ('unmatched','matched','ambiguous','manual')),
    match_confidence   decimal(6,5) CHECK (match_confidence BETWEEN 0 AND 1)
);

CREATE TABLE survey_generation_batches (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id      bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    semester_id        bigint NOT NULL REFERENCES semesters(id) ON DELETE CASCADE,
    template_id        bigint NOT NULL REFERENCES survey_templates(id),
    schedule_upload_id bigint REFERENCES schedule_uploads(id) ON DELETE SET NULL,
    cycle_id           bigint REFERENCES semester_survey_cycles(id) ON DELETE SET NULL,
    source_type        varchar(30) NOT NULL DEFAULT 'schedule'
        CHECK (source_type IN ('schedule','manual','courses_list')),
    output_mode        varchar(20) NOT NULL DEFAULT 'internal'
        CHECK (output_mode IN ('internal','external','both')),
    external_provider  varchar(30)
        CHECK (external_provider IN ('ms_forms','google_forms','other')),
    open_at            timestamptz,
    close_at           timestamptz,
    status             varchar(30) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','running','completed','partial','failed')),
    total_expected     int NOT NULL DEFAULT 0,
    total_created      int NOT NULL DEFAULT 0,
    error_log          text,
    requested_by       bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at         timestamptz NOT NULL DEFAULT now(),
    completed_at       timestamptz
);

-- ---------------------------------------------------------------------
-- PHASE 9 (NEW): Surveys & Responses
-- ---------------------------------------------------------------------
CREATE TABLE surveys (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id       bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    template_id         bigint REFERENCES survey_templates(id) ON DELETE SET NULL,
    template_version    int,
    semester_id         bigint REFERENCES semesters(id) ON DELETE SET NULL,
    course_section_id   bigint REFERENCES course_sections(id) ON DELETE SET NULL,
    program_id          bigint REFERENCES programs(id) ON DELETE SET NULL,
    generation_batch_id bigint REFERENCES survey_generation_batches(id) ON DELETE SET NULL,
    title               varchar(300) NOT NULL,
    description         text,
    is_anonymous        boolean NOT NULL DEFAULT true,
    status              varchar(20) NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','scheduled','open','closed','archived')),
    open_at             timestamptz,
    close_at            timestamptz,
    public_token        varchar(100) UNIQUE,
    external_provider   varchar(30)
        CHECK (external_provider IN ('ms_forms','google_forms','other')),
    external_form_url   varchar(500),
    external_form_id    varchar(200),
    created_by          bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

-- Snapshot of template questions at generation time
CREATE TABLE survey_questions (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    survey_id            bigint NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
    template_question_id bigint REFERENCES survey_template_questions(id) ON DELETE SET NULL,
    section_title        varchar(200),
    question_text        text NOT NULL,
    question_type        varchar(30) NOT NULL,
    is_required          boolean NOT NULL DEFAULT true,
    scale_min            int,
    scale_max            int,
    display_order        int NOT NULL DEFAULT 0,
    criteria_id          bigint REFERENCES criteria(id) ON DELETE SET NULL,
    kpi_id               bigint REFERENCES kpis(id) ON DELETE SET NULL
);

CREATE TABLE survey_question_snapshot_options (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_id   bigint NOT NULL REFERENCES survey_questions(id) ON DELETE CASCADE,
    option_text   varchar(300) NOT NULL,
    option_value  decimal(6,2),
    display_order int NOT NULL DEFAULT 0
);

CREATE TABLE survey_recipients (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    survey_id     bigint NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
    student_id    bigint REFERENCES students(id) ON DELETE CASCADE,
    user_id       bigint REFERENCES users(id) ON DELETE CASCADE,
    invited_at    timestamptz,
    reminded_at   timestamptz,
    has_responded boolean NOT NULL DEFAULT false,
    CHECK (student_id IS NOT NULL OR user_id IS NOT NULL)
);
CREATE UNIQUE INDEX uq_survey_recipient_student ON survey_recipients (survey_id, student_id) WHERE student_id IS NOT NULL;
CREATE UNIQUE INDEX uq_survey_recipient_user    ON survey_recipients (survey_id, user_id)    WHERE user_id IS NOT NULL;

-- Anonymous survey: student_id stays NULL, respondent_hash prevents double submit
CREATE TABLE survey_responses (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    survey_id       bigint NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
    student_id      bigint REFERENCES students(id) ON DELETE SET NULL,
    respondent_hash varchar(128),
    source          varchar(20) NOT NULL DEFAULT 'internal'
        CHECK (source IN ('internal','ms_forms','google_forms','csv','excel')),
    language        varchar(20),
    submitted_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_response_student ON survey_responses (survey_id, student_id)      WHERE student_id IS NOT NULL;
CREATE UNIQUE INDEX uq_response_hash    ON survey_responses (survey_id, respondent_hash) WHERE respondent_hash IS NOT NULL;

CREATE TABLE survey_answers (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    response_id        bigint NOT NULL REFERENCES survey_responses(id) ON DELETE CASCADE,
    question_id        bigint NOT NULL REFERENCES survey_questions(id) ON DELETE CASCADE,
    selected_option_id bigint REFERENCES survey_question_snapshot_options(id) ON DELETE SET NULL,
    answer_numeric     decimal(8,2),
    answer_text        text,
    created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_survey_answers_resp_q ON survey_answers (response_id, question_id);

CREATE TABLE survey_external_sources (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id  bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    survey_id      bigint REFERENCES surveys(id) ON DELETE CASCADE,
    source_type    varchar(30) NOT NULL
        CHECK (source_type IN ('ms_forms_export','google_sheet','google_form','csv','excel','link')),
    source_url     varchar(1000),
    file_url       varchar(500),
    column_mapping jsonb,                          -- sheet column -> survey_question id
    import_status  varchar(30) NOT NULL DEFAULT 'pending'
        CHECK (import_status IN ('pending','importing','imported','failed')),
    rows_imported  int NOT NULL DEFAULT 0,
    error_log      text,
    added_by       bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    last_synced_at timestamptz
);

-- feedback links (deferred because surveys didn't exist when feedback was created)
ALTER TABLE feedback
    ADD CONSTRAINT fk_feedback_survey_answer FOREIGN KEY (survey_answer_id)
        REFERENCES survey_answers(id) ON DELETE SET NULL,
    ADD CONSTRAINT fk_feedback_survey FOREIGN KEY (survey_id)
        REFERENCES surveys(id) ON DELETE SET NULL;

-- ---------------------------------------------------------------------
-- PHASE 10 (NEW): Survey Analysis
-- ---------------------------------------------------------------------
CREATE TABLE survey_analysis_runs (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id     bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    survey_id         bigint REFERENCES surveys(id) ON DELETE CASCADE,
    semester_id       bigint REFERENCES semesters(id) ON DELETE SET NULL,
    scope_type        varchar(30) NOT NULL DEFAULT 'survey'
        CHECK (scope_type IN ('survey','course','department','faculty','program','semester')),
    model_version_id  bigint REFERENCES model_versions(id),
    status            varchar(30) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','running','completed','failed')),
    enrolled_count    int,                         -- students registered in the course
    response_count    int,
    response_rate     decimal(5,2),
    overall_score     decimal(5,2),
    executive_summary text,
    open_ended_summary jsonb,                      -- per open question: themes, counts, sample comments
    started_at        timestamptz,
    finished_at       timestamptz,
    requested_by      bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE survey_question_stats (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    analysis_run_id bigint NOT NULL REFERENCES survey_analysis_runs(id) ON DELETE CASCADE,
    question_id     bigint NOT NULL REFERENCES survey_questions(id) ON DELETE CASCADE,
    response_count  int,
    mean_score      decimal(6,3),
    std_dev         decimal(6,3),
    positive_pct    decimal(5,2),
    neutral_pct     decimal(5,2),
    negative_pct    decimal(5,2),
    satisfaction_pct decimal(5,2),                 -- mean_score * 20 (5-point scale)
    rating_band     varchar(20) CHECK (rating_band IN ('low','satisfied','excellent')),
    distribution    jsonb,                         -- counts per option

    meets_target    boolean,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (analysis_run_id, question_id)
);

-- ---------------------------------------------------------------------
-- PHASE 11 (NEW): Compliance / Gap Check
-- ---------------------------------------------------------------------
CREATE TABLE compliance_check_runs (
    id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id         bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    framework_id          bigint NOT NULL REFERENCES quality_frameworks(id),
    scope_type            varchar(20) NOT NULL DEFAULT 'framework'
        CHECK (scope_type IN ('framework','standard','criteria','kpi')),
    standard_id           bigint REFERENCES standards(id) ON DELETE SET NULL,
    criteria_id           bigint REFERENCES criteria(id) ON DELETE SET NULL,
    kpi_id                bigint REFERENCES kpis(id) ON DELETE SET NULL,
    faculty_id            bigint REFERENCES faculties(id) ON DELETE SET NULL,
    department_id         bigint REFERENCES departments(id) ON DELETE SET NULL,
    program_id            bigint REFERENCES programs(id) ON DELETE SET NULL,
    semester_id           bigint REFERENCES semesters(id) ON DELETE SET NULL,
    total_requirements    int NOT NULL DEFAULT 0,
    met_count             int NOT NULL DEFAULT 0,
    partial_count         int NOT NULL DEFAULT 0,
    missing_count         int NOT NULL DEFAULT 0,
    expired_count         int NOT NULL DEFAULT 0,
    compliance_percentage decimal(5,2) CHECK (compliance_percentage BETWEEN 0 AND 100),
    status                varchar(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','running','completed','failed')),
    requested_by          bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at            timestamptz NOT NULL DEFAULT now(),
    completed_at          timestamptz
);

CREATE TABLE compliance_check_items (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id           bigint NOT NULL REFERENCES compliance_check_runs(id) ON DELETE CASCADE,
    requirement_id   bigint NOT NULL REFERENCES evidence_requirements(id) ON DELETE CASCADE,
    status           varchar(20) NOT NULL
        CHECK (status IN ('met','partial','missing','expired')),
    evidence_id      bigint REFERENCES evidence(id) ON DELETE SET NULL,
    ai_confidence    decimal(6,5) CHECK (ai_confidence BETWEEN 0 AND 1),
    gap_description  text,
    suggested_action text,
    kpi_value_id     bigint REFERENCES kpi_values(id) ON DELETE SET NULL,
    kpi_meets_target boolean,
    created_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, requirement_id)
);

-- ---------------------------------------------------------------------
-- Generated reports (needs both analysis runs and compliance runs)
-- ---------------------------------------------------------------------
CREATE TABLE generated_reports (
    id                      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id           bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    report_template_id      bigint REFERENCES report_templates(id) ON DELETE SET NULL,
    report_kind             varchar(30) NOT NULL
        CHECK (report_kind IN ('survey_analysis','compliance','improvement','custom')),
    survey_analysis_run_id  bigint REFERENCES survey_analysis_runs(id) ON DELETE SET NULL,
    compliance_check_run_id bigint REFERENCES compliance_check_runs(id) ON DELETE SET NULL,
    title                   varchar(300) NOT NULL,
    content                 jsonb,
    file_url                varchar(500),
    output_format           varchar(20) NOT NULL DEFAULT 'pdf',
    status                  varchar(20) NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','in_review','approved','rejected','published')),
    generated_by            bigint REFERENCES users(id) ON DELETE SET NULL,
    approved_by             bigint REFERENCES users(id) ON DELETE SET NULL,
    generated_at            timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- PHASE 12: Improvement Plans
-- ---------------------------------------------------------------------
CREATE TABLE improvement_plans (
    id                      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id           bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    quality_assessment_id   bigint REFERENCES quality_assessments(id) ON DELETE SET NULL,
    title                   varchar(200) NOT NULL,
    description             text,
    objective               text,
    start_date              date,
    end_date                date,
    status                  varchar(30) NOT NULL DEFAULT 'draft',
    created_by              bigint REFERENCES users(id) ON DELETE SET NULL,
    created_at              timestamptz NOT NULL DEFAULT now(),
    updated_at              timestamptz NOT NULL DEFAULT now(),
    compliance_check_run_id bigint REFERENCES compliance_check_runs(id) ON DELETE SET NULL,
    survey_analysis_run_id  bigint REFERENCES survey_analysis_runs(id) ON DELETE SET NULL,
    CHECK (end_date IS NULL OR start_date IS NULL OR end_date >= start_date)
);

CREATE TABLE improvement_actions (
    id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    improvement_plan_id   bigint NOT NULL REFERENCES improvement_plans(id) ON DELETE CASCADE,
    title                 varchar(200) NOT NULL,
    description           text,
    assigned_to           bigint REFERENCES users(id) ON DELETE SET NULL,
    due_date              date,
    status                varchar(30) NOT NULL DEFAULT 'todo',
    completion_percentage decimal(5,2) NOT NULL DEFAULT 0 CHECK (completion_percentage BETWEEN 0 AND 100),
    created_at            timestamptz NOT NULL DEFAULT now(),
    updated_at            timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE action_followups (
    id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    improvement_action_id bigint NOT NULL REFERENCES improvement_actions(id) ON DELETE CASCADE,
    created_by            bigint REFERENCES users(id) ON DELETE SET NULL,
    followup_date         date NOT NULL DEFAULT CURRENT_DATE,
    progress_percentage   decimal(5,2) CHECK (progress_percentage BETWEEN 0 AND 100),
    notes                 text,
    next_steps            text,
    created_at            timestamptz NOT NULL DEFAULT now()
);

-- =====================================================================
-- POST-PROCESSING
-- =====================================================================

-- 1) auto-update updated_at on every table that has the column
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DO $$
DECLARE t text;
BEGIN
    FOR t IN
        SELECT table_name FROM information_schema.columns
        WHERE table_schema = 'public' AND column_name = 'updated_at'
    LOOP
        EXECUTE format(
            'CREATE TRIGGER trg_%I_updated_at BEFORE UPDATE ON %I
             FOR EACH ROW EXECUTE FUNCTION set_updated_at()', t, t);
    END LOOP;
END $$;

-- 2) index every single-column foreign key that has no index yet
DO $$
DECLARE r record;
BEGIN
    FOR r IN
        SELECT c.conrelid::regclass AS tbl, a.attname AS col, c.conname
        FROM pg_constraint c
        JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
        WHERE c.contype = 'f' AND array_length(c.conkey, 1) = 1
          AND NOT EXISTS (
              SELECT 1 FROM pg_index i
              WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1]
          )
    LOOP
        EXECUTE format('CREATE INDEX %I ON %s (%I)',
                       'idx_' || replace(r.tbl::text, '.', '_') || '_' || r.col, r.tbl, r.col);
    END LOOP;
END $$;

-- 3) useful search / reporting indexes
CREATE INDEX idx_audit_logs_entity ON audit_logs (entity_type, entity_id);
CREATE INDEX idx_audit_logs_created ON audit_logs (created_at DESC);
CREATE INDEX idx_notifications_unread ON notifications (user_id) WHERE NOT is_read;
CREATE INDEX idx_evidence_review ON evidence (review_status);
CREATE INDEX idx_surveys_status ON surveys (status, close_at);
CREATE INDEX idx_compliance_items_status ON compliance_check_items (run_id, status);
