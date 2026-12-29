from fastapi.testclient import TestClient

from app.main import app


def test_api_flow():
    with TestClient(app) as c:
        assert c.get("/health").json() == {"status": "ok"}
        r = c.post("/api/runs", json={"task": "Summarize my inbox", "shield": True,
                                      "inbox": ["email3"]})
        assert r.status_code == 200
        run = r.json()
        assert run["summary"]["decisions"].get("BLOCK") == 1
        assert c.get(f"/api/runs/{run['run_id']}").status_code == 200
        assert len(c.get("/api/runs").json()) >= 1
        assert len(c.get("/api/policy").json()["rules"]) >= 2
        assert c.get("/api/runs/nope").status_code == 404
        assert c.post("/api/runs", json={"task": "x", "inbox": ["../etc"]}).status_code == 422
