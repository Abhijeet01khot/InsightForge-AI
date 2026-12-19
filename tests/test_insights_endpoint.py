import pytest
import re
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main
from app.database import Base


@pytest.mark.parametrize("available", [True, False])
def test_interpretation_round_trip(tmp_path, monkeypatch, available):
    engine = create_engine(f"sqlite:///{tmp_path / 'analysis.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(main, "SessionLocal", sessionmaker(engine))
    explanation = "The dataset contains two rows."

    def interpret(analysis):
        assert analysis["row_count"] == 2
        if available:
            return explanation
        raise TimeoutError("Provider unavailable")

    monkeypatch.setattr(main, "generate_insights_interpretation", interpret)
    files = {"file": ("example.csv", b"Item,Count\na,1\nb,2\n", "text/csv")}
    with TestClient(main.app) as client:
        main.auth_attempts.clear()
        assert client.post("/api/upload", files=files).status_code == 401
        client.post("/account/register", data={"username": "analyst", "password": "test-only-password"}).raise_for_status()
        upload = client.post("/api/upload", files=files)
        upload.raise_for_status()
        dataset_id = upload.json()["dataset_id"]
        response = client.post("/api/insights", files=files, data={"dataset_id": dataset_id, "include_ai": "true"})
        response.raise_for_status()
        result = response.json()
        assert result["analysis"]["row_count"] == 2
        assert result["ai_interpretation"] == (explanation if available else None)
        history = client.get(f"/api/datasets/{dataset_id}/history")
        history.raise_for_status()
        saved = history.json()["analysis_runs"][0]["insights"]
        assert saved == {**result["analysis"], "ai_interpretation": result["ai_interpretation"],
                         "validation_status": "verified" if available else "unavailable"}
        run_id = history.json()["analysis_runs"][0]["id"]
        report = client.get(f"/api/datasets/{dataset_id}/runs/{run_id}/report.pdf")
        assert report.headers["content-type"] == "application/pdf"
        assert report.content.startswith(b"%PDF-")
        assert client.get(f"/api/datasets/{dataset_id+1}/runs/{run_id}/report.pdf").status_code == 404
        client.post("/logout").raise_for_status()
        assert client.get(f"/api/datasets/{dataset_id}/history").status_code == 401
        client.post("/account/register", data={"username": "second", "password": "another-test-password"}).raise_for_status()
        assert client.get(f"/api/datasets/{dataset_id}/history").status_code == 404
        assert client.get(f"/api/datasets/{dataset_id}/runs/{run_id}/report.pdf").status_code == 404
        assert client.post("/api/insights", files=files, data={"dataset_id": dataset_id}).status_code == 404
        assert client.post(f"/datasets/{dataset_id}/delete").status_code == 404
        client.post("/logout")
        credentials = {"username": "analyst", "password": "test-only-password"}
        client.post("/account/login", data=credentials).raise_for_status()
        recovery = client.post("/account-recovery/code", data=credentials)
        code = re.search(r"<code>([\w-]+)</code>", recovery.text).group(1)
        reset = {"username": "analyst", "password": "new-test-only-password", "code": code}
        client.post("/account-recovery/reset", data=reset).raise_for_status()
        assert client.post("/account-recovery/reset", data=reset).status_code == 403
        assert client.post("/account/login", data=credentials).status_code == 401
        client.post("/account/login", data=reset).raise_for_status()
        client.post(f"/datasets/{dataset_id}/delete").raise_for_status()
        assert client.get(f"/api/datasets/{dataset_id}/history").status_code == 404
    engine.dispose()
