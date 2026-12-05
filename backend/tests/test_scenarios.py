import json
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import get_args

import pytest

from server.scenarios import SCENARIOS, NetworkConditions, ScenarioName
from server.server import UDPServer, main


@contextmanager
def running_server(
    conditions: NetworkConditions | None = None, seed: int | None = None
) -> Iterator[UDPServer]:
    srv = UDPServer("127.0.0.1", 0, timeout=0.05, conditions=conditions, seed=seed)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv
    finally:
        srv.stop()
        thread.join(timeout=2)


@pytest.fixture
def client() -> Iterator[socket.socket]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(2)
    yield sock
    sock.close()


def ping(sequence: int) -> bytes:
    return json.dumps({"type": "PING", "sequence": sequence}).encode()


def test_presets_match_frontend_scenarios() -> None:
    assert set(SCENARIOS) == set(get_args(ScenarioName)) == {"stable", "variable", "loss"}
    assert SCENARIOS["stable"] == NetworkConditions(0.0, 5.0, 1.0)
    assert SCENARIOS["variable"] == NetworkConditions(0.05, 30.0, 25.0)
    assert SCENARIOS["loss"] == NetworkConditions(0.25, 10.0, 3.0)


def test_loss_is_deterministic_with_seed() -> None:
    conditions = SCENARIOS["loss"]
    first = UDPServer("127.0.0.1", 0, conditions=conditions, seed=42)
    second = UDPServer("127.0.0.1", 0, conditions=conditions, seed=42)
    try:
        a = [first.response_delay() for _ in range(400)]
        b = [second.response_delay() for _ in range(400)]
    finally:
        first.sock.close()
        second.sock.close()
    assert a == b
    dropped = sum(d is None for d in a)
    assert 0.15 < dropped / len(a) < 0.35
    assert all(d >= 0 for d in a if d is not None)


def test_no_conditions_never_drops_or_delays() -> None:
    srv = UDPServer("127.0.0.1", 0)
    try:
        assert all(srv.response_delay() == 0.0 for _ in range(100))
    finally:
        srv.sock.close()


def test_dropped_packet_gets_no_reply(client: socket.socket) -> None:
    with running_server(NetworkConditions(1.0, 0.0, 0.0), seed=1) as srv:
        client.settimeout(0.3)
        client.sendto(ping(1), srv.address)
        with pytest.raises(TimeoutError):
            client.recvfrom(1024)


def test_delay_is_applied(client: socket.socket) -> None:
    with running_server(NetworkConditions(0.0, 200.0, 0.0), seed=1) as srv:
        start = time.monotonic()
        client.sendto(ping(3), srv.address)
        data, _ = client.recvfrom(1024)
        elapsed = time.monotonic() - start
    assert json.loads(data) == {"type": "PONG", "sequence": 3}
    assert 0.18 <= elapsed < 1.0


def test_delay_does_not_block_other_packets(client: socket.socket) -> None:
    with running_server(NetworkConditions(0.0, 300.0, 0.0), seed=1) as srv:
        start = time.monotonic()
        for seq in range(3):
            client.sendto(ping(seq), srv.address)
        replies = {json.loads(client.recvfrom(1024)[0])["sequence"] for _ in range(3)}
        elapsed = time.monotonic() - start
    assert replies == {0, 1, 2}
    assert elapsed < 0.7  # sequencial levaria ~0,9 s


def test_without_conditions_replies_immediately(client: socket.socket) -> None:
    with running_server() as srv:
        start = time.monotonic()
        client.sendto(ping(9), srv.address)
        data, _ = client.recvfrom(1024)
        elapsed = time.monotonic() - start
    assert json.loads(data) == {"type": "PONG", "sequence": 9}
    assert elapsed < 0.1


def test_cli_rejects_unknown_scenario() -> None:
    with pytest.raises(SystemExit):
        main(["--scenario", "unknown"])
