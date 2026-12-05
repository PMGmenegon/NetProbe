"""API HTTP do NetProbe: executa experimentos UDP reais para o frontend.

Uso: cd backend && uvicorn api.main:app --reload --port 8000
"""

import logging
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from api.schemas import ExperimentConfig, ExperimentResult, ProbeResult
from client.client import PingResult, UDPClient
from server.scenarios import SCENARIOS
from server.server import UDPServer

SERVER_THREAD_NAME = "netprobe-ephemeral-udp-server"
SERVER_RECV_TIMEOUT = 0.05
SERVER_JOIN_TIMEOUT = 2.0
CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]

logger = logging.getLogger("netprobe.api")


def get_seed() -> int | None:
    """Semente do sorteio de perda/atraso; sobrescrita nos testes via dependency_overrides."""
    return None


@contextmanager
def serving(server: UDPServer) -> Iterator[UDPServer]:
    """Roda o servidor numa thread e garante stop + join ao sair, mesmo com erro."""
    thread = threading.Thread(target=server.serve_forever, name=SERVER_THREAD_NAME, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.stop()
        thread.join(timeout=SERVER_JOIN_TIMEOUT)
        if thread.is_alive():
            logger.error("servidor UDP efêmero não encerrou em %.1f s", SERVER_JOIN_TIMEOUT)


def to_probe(result: PingResult) -> ProbeResult:
    return ProbeResult(
        sequence=result.sequence,
        sent_at=result.sent_at_utc,
        received_at=result.received_at_utc,
        rtt_ms=result.rtt_ms,
        status="timeout" if result.timed_out else "received",
    )


def run_experiment(config: ExperimentConfig, seed: int | None) -> ExperimentResult:
    """Mede por UDP real contra um servidor efêmero (config.host, porta 0) com o cenário."""
    started_at = datetime.now(timezone.utc)
    conditions = SCENARIOS[config.scenario]
    try:
        server = UDPServer(
            config.host, 0, timeout=SERVER_RECV_TIMEOUT, conditions=conditions, seed=seed
        )
    except OSError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"não foi possível abrir o servidor UDP em {config.host}: {exc}",
        ) from exc

    with serving(server), UDPClient(
        *server.address, timeout=config.timeout_ms / 1000
    ) as client:
        results = client.run(count=config.packet_count, interval=config.interval_ms / 1000)

    return ExperimentResult(
        id=str(uuid.uuid4()),
        started_at=started_at,
        config=config,
        probes=[to_probe(r) for r in results],
    )


router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/experiments", response_model=ExperimentResult)
def create_experiment(
    config: ExperimentConfig, seed: Annotated[int | None, Depends(get_seed)]
) -> ExperimentResult:
    return run_experiment(config, seed)


app = FastAPI(title="NetProbe API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(router)
