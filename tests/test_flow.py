from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_app


def steps(client, run_id):
    return [e["step"] for e in client.get(f"/runs/{run_id}").json()["audit"]]


def test_alert_pauses_with_proposal(start_run):
    run = start_run()
    assert run["status"] == "awaiting_approval"
    assert run["server"] == "SERVER1"
    assert run["proposal"] == {
        "action": "restart_service",
        "service": "docker",
        "reason": "docker is using 30% CPU on SERVER1",
    }


def test_server_field_is_used(start_run):
    run = start_run(alert="High CPU", server="server1")
    assert run["server"] == "SERVER1"
    assert run["status"] == "awaiting_approval"


def test_approve_calls_restart_and_audits(client, start_run):
    run = start_run()
    with patch("app.graph.restart_service", return_value={"status": "restarted"}) as fake_restart:
        resp = client.post(f"/runs/{run['run_id']}/decision", json={"approved": True, "approver": "sreenu"})

    assert resp.status_code == 200
    assert resp.json()["status"] == "completed"
    fake_restart.assert_called_once_with("SERVER1", "docker")

    audit = client.get(f"/runs/{run['run_id']}").json()["audit"]
    assert [e["step"] for e in audit] == [
        "alert_received",
        "tool_requested", "tool_result",
        "tool_requested", "tool_result",
        "action_proposed",
        "approved",
        "action_executed",
    ]
    approval = audit[6]
    assert approval["actor"] == "sreenu"


def test_reject_closes_without_restart(client, start_run):
    run = start_run()
    with patch("app.graph.restart_service") as fake_restart:
        resp = client.post(
            f"/runs/{run['run_id']}/decision",
            json={"approved": False, "approver": "sreenu", "comment": "not now"},
        )

    assert resp.json()["status"] == "rejected"
    assert resp.json()["result"] is None
    fake_restart.assert_not_called()
    assert steps(client, run["run_id"])[-2:] == ["rejected", "run_closed"]


def test_unknown_server_fails_without_approval(client, start_run):
    run = start_run(alert="High CPU")
    assert run["status"] == "failed"
    assert run["proposal"] is None
    assert steps(client, run["run_id"])[-1] == "proposal_invalid"


def test_paused_run_survives_restart(tmp_path):
    first_app = TestClient(create_app(data_dir=str(tmp_path)))
    run = first_app.post("/alerts", json={"alert": "High CPU on server SERVER1"}).json()

    restarted_app = TestClient(create_app(data_dir=str(tmp_path)))  # new app, same database files
    resp = restarted_app.post(f"/runs/{run['run_id']}/decision", json={"approved": True, "approver": "sreenu"})
    assert resp.json()["status"] == "completed"