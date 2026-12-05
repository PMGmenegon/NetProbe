"""Cenários de rede simulados pelo servidor UDP do NetProbe."""

from dataclasses import dataclass
from typing import Literal

ScenarioName = Literal["stable", "variable", "loss"]


@dataclass(frozen=True)
class NetworkConditions:
    """Condições aplicadas a cada PING válido recebido pelo servidor."""

    loss_rate: float  # probabilidade de descarte (0–1)
    delay_ms: float  # atraso médio antes do PONG
    jitter_ms: float  # desvio-padrão do atraso


SCENARIOS: dict[ScenarioName, NetworkConditions] = {
    "stable": NetworkConditions(loss_rate=0.0, delay_ms=5.0, jitter_ms=1.0),
    "variable": NetworkConditions(loss_rate=0.05, delay_ms=30.0, jitter_ms=25.0),
    "loss": NetworkConditions(loss_rate=0.25, delay_ms=10.0, jitter_ms=3.0),
}
