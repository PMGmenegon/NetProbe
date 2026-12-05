import threading
import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

import api.main
from api.main import SERVER_THREAD_NAME, app, get_seed
from client.client import UDPClient
from server.server import UDPServer


@pytest.fixture
def http() -> Iterator[TestClient]:
    app.dependency_overrides[get_seed] = lambda: 1234
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def config(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "host": "127.0.0.1",
        "port": 5000,
        "packetCount": 3,
        "intervalMs": 10,
        "timeoutMs": 500,
        "scenario": "stable",
    }
    body.update(overrides)
    return body


def server_threads_alive() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == SERVER_THREAD_NAME]


def test_health(http: TestClient) -> None:
    response = http.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_stable_experiment_contract(http: TestClient) -> None:
    response = http.post("/api/experiments", json=config())
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"id", "startedAt", "config", "probes"}
    assert uuid.UUID(body["id"]).version == 4
    assert datetime.fromisoformat(body["startedAt"]).tzinfo is not None
    assert body["config"] == config()
    assert [p["sequence"] for p in body["probes"]] == [0, 1, 2]
    for probe in body["probes"]:
        assert set(probe) == {"sequence", "sentAt", "receivedAt", "rttMs", "status"}
        assert probe["status"] == "received"
        assert probe["rttMs"] > 0
        sent = datetime.fromisoformat(probe["sentAt"])
        received = datetime.fromisoformat(probe["receivedAt"])
        assert sent.tzinfo is not None and sent <= received


def test_loss_scenario_produces_timeouts(http: TestClient) -> None:
    body = config(scenario="loss", packetCount=20, timeoutMs=100)
    probes = http.post("/api/experiments", json=body).json()["probes"]
    timeouts = [p for p in probes if p["status"] == "timeout"]
    assert timeouts
    assert all(p["rttMs"] is None and p["receivedAt"] is None for p in timeouts)
    assert len(timeouts) < len(probes)


def test_seed_makes_loss_reproducible(http: TestClient) -> None:
    body = config(scenario="loss", packetCount=20, timeoutMs=100)
    first = [p["status"] for p in http.post("/api/experiments", json=body).json()["probes"]]
    second = [p["status"] for p in http.post("/api/experiments", json=body).json()["probes"]]
    assert first == second


@pytest.mark.parametrize(
    "overrides",
    [
        {"packetCount": 0},
        {"packetCount": 201},
        {"intervalMs": 9},
        {"intervalMs": 5001},
        {"timeoutMs": 49},
        {"timeoutMs": 10001},
        {"port": 0},
        {"port": 65536},
        {"scenario": "unknown"},
    ],
)
def test_validation_rejects_out_of_range(http: TestClient, overrides: dict[str, Any]) -> None:
    assert http.post("/api/experiments", json=config(**overrides)).status_code == 422


def test_validation_rejects_experiment_longer_than_60s(http: TestClient) -> None:
    response = http.post(
        "/api/experiments", json=config(packetCount=100, intervalMs=500, timeoutMs=200)
    )
    assert response.status_code == 422
    assert "60 s" in response.text


def test_unbindable_host_returns_422(http: TestClient) -> None:
    response = http.post("/api/experiments", json=config(host="203.0.113.1"))
    assert response.status_code == 422
    assert "servidor UDP" in response.json()["detail"]


def test_config_port_is_ignored(http: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    ports: list[int] = []

    class RecordingServer(UDPServer):
        def __init__(self, host: str, port: int, *args: Any, **kwargs: Any) -> None:
            ports.append(port)
            super().__init__(host, port, *args, **kwargs)

    monkeypatch.setattr(api.main, "UDPServer", RecordingServer)
    assert http.post("/api/experiments", json=config(port=5000)).status_code == 200
    assert ports == [0]


def test_ephemeral_server_is_stopped(http: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[UDPServer] = []

    class RecordingServer(UDPServer):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            created.append(self)

    monkeypatch.setattr(api.main, "UDPServer", RecordingServer)
    body = http.post("/api/experiments", json=config()).json()
    assert len(created) == 1
    assert all(p["status"] == "received" for p in body["probes"])
    assert created[0].sock.fileno() == -1
    assert not server_threads_alive()


def test_ephemeral_server_is_stopped_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[UDPServer] = []

    class RecordingServer(UDPServer):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            created.append(self)

    def failing_run(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("falha simulada")

    monkeypatch.setattr(api.main, "UDPServer", RecordingServer)
    monkeypatch.setattr(UDPClient, "run", failing_run)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.post("/api/experiments", json=config()).status_code == 500
    assert created[0].sock.fileno() == -1
    assert not server_threads_alive()


def test_cors_allows_vite_dev_server(http: TestClient) -> None:
    response = http.options(
        "/api/experiments",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_seed_is_not_part_of_public_contract() -> None:
    schema = app.openapi()
    operation = schema["paths"]["/api/experiments"]["post"]
    assert "parameters" not in operation
    assert "seed" not in str(schema["components"]["schemas"]["ExperimentConfig"])
