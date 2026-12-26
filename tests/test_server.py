import importlib
from fastapi.testclient import TestClient
from tests.synth import make_coin


def test_server_limits_and_flow(tmp_path, monkeypatch):
    make_coin(str(tmp_path / "d"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "d"))
    monkeypatch.setenv("RESULTS_DIR", str(tmp_path / "r"))
    monkeypatch.setenv("PER_IP_PER_HOUR", "3")
    import app.server as s
    s = importlib.reload(s)

    class Fake:
        def __init__(self): self.messages = self
        def create(self, **kw):
            from types import SimpleNamespace as NS
            return NS(stop_reason="end_turn", content=[NS(type="text", text="hello")])
    s._client = Fake()
    c = TestClient(s.app)
    assert c.get("/health").json()["coins"] == 1
    assert c.get("/").status_code == 200
    r = c.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 200 and r.json()["reply"] == "hello"
    assert c.post("/api/chat", json={"message": "x" * 2000}).status_code == 400
    assert c.post("/api/chat", json={"message": " "}).status_code == 400
    assert c.get("/api/run/../../etc").status_code in (400, 404)
    assert c.get("/api/run/zzzz").status_code == 404
    for _ in range(3):
        last = c.post("/api/chat", json={"message": "hi"})
    assert last.status_code == 429
