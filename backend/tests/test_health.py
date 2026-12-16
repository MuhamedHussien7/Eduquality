from sqlalchemy import text

from app.core.database import SessionLocal


def test_health_reports_database_and_72_tables(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["database"] == "up"
    assert body["tables"] == 72


def test_seeded_roles_and_template_exist():
    with SessionLocal() as db:
        roles = db.execute(text("SELECT count(*) FROM roles WHERE is_system")).scalar_one()
        questions = db.execute(text("SELECT count(*) FROM survey_template_questions")).scalar_one()
    assert roles == 7
    assert questions == 20


def test_universities_endpoint_uses_orm(client):
    r = client.get("/api/v1/universities")
    assert r.status_code == 200
    codes = [u["code"] for u in r.json()]
    assert "BSU" in codes  # created by the survey template seed
