# EduQuality AI – Phase 5A: Quality Standards Management

## Included changes
- Added authenticated CRUD APIs for quality frameworks, standards, criteria, and KPIs under `/api/v1/quality/`.
- Reused the existing CRUD factory and audit logging. Quality writes require the existing `framework.manage` permission (already seeded for `quality_officer` and `super_admin`).
- Added child-reference checks to avoid deleting quality records that are already used by assessments, evidence, compliance runs, or survey questions.
- Added the Arabic RTL quality management page at `/quality` and exposed it to users with `framework.manage` or `compliance.view`.
- Added API tests for quality-officer CRUD access and read-only student access.
- No database migration is included: the existing schema and permission are reused.
- No standards, KPIs, or official targets are pre-populated. Add only content approved by the faculty and backed by a documented source.

## Update on Windows
1. Back up the current project and database first.
2. Extract this ZIP into a separate temporary folder.
3. Copy/merge the included project files into the existing project, preserving folders. Keep your existing `.env` unchanged.
4. From the project root run `docker compose up -d --build`.
5. Check `docker compose ps` and `docker compose logs --tail=100 api web`.
6. Open `http://localhost:5173/` and sign in with a user that has `framework.manage`.

Do not run `docker compose down -v`; it deletes the PostgreSQL data volume.

## Validation status
- Python syntax compilation passed for backend application and test modules.
- Static checks confirmed the imported quality ORM model names exist and the router, frontend route, navigation, and API client are connected.
- Full pytest/database integration tests and frontend production build were not run in this environment because the database driver/dependencies were unavailable and package installation could not reach the package registry. Run the project's tests/build in the Docker/local environment after merging.
