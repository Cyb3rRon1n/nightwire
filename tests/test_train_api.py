from fastapi.testclient import TestClient

from tools.train.api import create_app


class FakeTrainer:
    def __init__(self):
        self.calls = []

    def status(self):
        return {"state": "idle"}

    async def start(self, mode, minutes, focus=None):
        self.calls.append(("start", mode, minutes, focus))
        return {"ok": mode == "pictures", "why": "" if mode == "pictures" else "busy"}

    def pause(self):
        self.calls.append(("pause",))

    async def resume(self):
        self.calls.append(("resume",))
        return {"ok": True}

    async def stop(self):
        self.calls.append(("stop",))


def test_the_api_drives_the_trainer_and_refuses_bad_input():
    t = FakeTrainer()
    c = TestClient(create_app(t))
    assert c.get("/train/api/status").json() == {"state": "idle"}
    assert c.post("/train/api/start", json={"mode": "pictures", "minutes": 30}).status_code == 200
    assert c.post("/train/api/start", json={"mode": "game", "minutes": 30}).status_code == 409
    assert c.post("/train/api/start", json={"mode": "pictures", "minutes": 45}).status_code == 422
    assert c.post("/train/api/start", json={"mode": "lasers", "minutes": 30}).status_code == 422
    for action in ("pause", "resume", "stop"):
        assert c.post(f"/train/api/{action}").status_code == 200
    assert [x[0] for x in t.calls] == ["start", "start", "pause", "resume", "stop"]


def test_history_and_coverage_come_from_the_train_folder(tmp_path):
    import json
    (tmp_path / "runs.jsonl").write_text(json.dumps({"run": "r1", "pass_rate": 0.5}) + "\n")
    (tmp_path / "coverage.json").write_text(json.dumps({"personas": {"terse": 2}}))
    c = TestClient(create_app(FakeTrainer(), tmp_path))
    assert c.get("/train/api/history").json() == [{"run": "r1", "pass_rate": 0.5}]
    assert c.get("/train/api/coverage").json() == {"personas": {"terse": 2}}
    assert TestClient(create_app(FakeTrainer())).get("/train/api/history").json() == []
