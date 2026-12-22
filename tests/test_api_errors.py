def test_unknown_run_is_404(client):
    resp = client.post("/runs/does-not-exist/decision", json={"approved": True, "approver": "x"})
    assert resp.status_code == 404


def test_second_decision_is_409(client, start_run):
    run = start_run()
    client.post(f"/runs/{run['run_id']}/decision", json={"approved": False, "approver": "sreenu"})
    resp = client.post(f"/runs/{run['run_id']}/decision", json={"approved": True, "approver": "sreenu"})
    assert resp.status_code == 409


def test_empty_alert_is_422(client):
    assert client.post("/alerts", json={"alert": ""}).status_code == 422


def test_decision_without_approver_is_422(client, start_run):
    run = start_run()
    resp = client.post(f"/runs/{run['run_id']}/decision", json={"approved": True})
    assert resp.status_code == 422


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}