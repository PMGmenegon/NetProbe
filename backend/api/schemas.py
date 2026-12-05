"""Contrato HTTP da API (espelha frontend/src/types.ts)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

from server.scenarios import ScenarioName

MAX_EXPERIMENT_MS = 60_000


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ExperimentConfig(CamelModel):
    host: str = Field(min_length=1)
    port: int = Field(ge=1, le=65535)  # ignorada: a API usa um servidor UDP efêmero
    packet_count: int = Field(ge=1, le=200)
    interval_ms: int = Field(ge=10, le=5000)
    timeout_ms: int = Field(ge=50, le=10000)
    scenario: ScenarioName

    @model_validator(mode="after")
    def check_duration(self) -> "ExperimentConfig":
        worst_case_ms = self.packet_count * (self.interval_ms + self.timeout_ms)
        if worst_case_ms > MAX_EXPERIMENT_MS:
            raise ValueError(
                f"duração máxima estimada de {worst_case_ms / 1000:.1f} s excede o limite de "
                f"{MAX_EXPERIMENT_MS // 1000} s (pacotes × (intervalo + timeout))"
            )
        return self


class ProbeResult(CamelModel):
    sequence: int
    sent_at: datetime
    received_at: datetime | None
    rtt_ms: float | None
    status: Literal["received", "timeout"]


class ExperimentResult(CamelModel):
    id: str
    started_at: datetime
    config: ExperimentConfig
    probes: list[ProbeResult]
