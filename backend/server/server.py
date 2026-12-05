"""Servidor UDP do NetProbe.

Uso: python -m server.server --host 127.0.0.1 --port 5000 [--scenario loss] [--seed 42]
"""

import argparse
import logging
import random
import socket
import threading
from collections.abc import Sequence

from server.protocol import ProtocolError, build_pong, parse_ping
from server.scenarios import SCENARIOS, NetworkConditions

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5000
BUFFER_SIZE = 65535
RECV_TIMEOUT = 0.5

logger = logging.getLogger("netprobe.server")


class UDPServer:
    """Servidor que responde PING com PONG, opcionalmente simulando perda e atraso."""

    def __init__(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout: float = RECV_TIMEOUT,
        conditions: NetworkConditions | None = None,
        seed: int | None = None,
    ) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, port))
        self.sock.settimeout(timeout)
        self.conditions = conditions
        self._rng = random.Random(seed)
        self._stop = threading.Event()
        self._timers: set[threading.Timer] = set()
        self._timers_lock = threading.Lock()

    @property
    def address(self) -> tuple[str, int]:
        host, port = self.sock.getsockname()[:2]
        return str(host), int(port)

    def stop(self) -> None:
        """Solicita o encerramento do laço principal."""
        self._stop.set()

    def response_delay(self) -> float | None:
        """Sorteia o destino de um PING: None = descartado, senão atraso em segundos."""
        if self.conditions is None:
            return 0.0
        if self._rng.random() < self.conditions.loss_rate:
            return None
        delay_ms = self._rng.gauss(self.conditions.delay_ms, self.conditions.jitter_ms)
        return max(0.0, delay_ms) / 1000

    def handle_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        """Processa um datagrama; mensagens inválidas são apenas registradas."""
        try:
            sequence = parse_ping(data)
        except ProtocolError as exc:
            logger.warning("mensagem inválida de %s:%d: %s", addr[0], addr[1], exc)
            return
        if self.conditions is None:
            self._send_pong(sequence, addr)
            return
        delay = self.response_delay()
        if delay is None:
            logger.info("PING seq=%d de %s:%d descartado (perda simulada)", sequence, *addr)
            return
        self._schedule_pong(sequence, addr, delay)

    def _send_pong(self, sequence: int, addr: tuple[str, int]) -> None:
        try:
            self.sock.sendto(build_pong(sequence), addr)
        except OSError as exc:  # socket fechado durante o encerramento
            logger.debug("PONG seq=%d não enviado: %s", sequence, exc)
            return
        logger.info("PING seq=%d de %s:%d -> PONG", sequence, addr[0], addr[1])

    def _schedule_pong(self, sequence: int, addr: tuple[str, int], delay: float) -> None:
        """Envia o PONG após `delay` segundos sem bloquear o recebimento."""

        def fire() -> None:
            with self._timers_lock:
                self._timers.discard(timer)
            self._send_pong(sequence, addr)

        timer = threading.Timer(delay, fire)
        timer.daemon = True
        with self._timers_lock:
            self._timers.add(timer)
        timer.start()
        logger.debug("PONG seq=%d agendado para daqui a %.1f ms", sequence, delay * 1000)

    def _cancel_pending(self) -> None:
        with self._timers_lock:
            timers = list(self._timers)
            self._timers.clear()
        for timer in timers:
            timer.cancel()

    def serve_forever(self) -> None:
        """Aguarda datagramas até stop() ser chamado ou Ctrl+C."""
        host, port = self.address
        logger.info("servidor UDP escutando em %s:%d (Ctrl+C para encerrar)", host, port)
        try:
            while not self._stop.is_set():
                try:
                    data, addr = self.sock.recvfrom(BUFFER_SIZE)
                except TimeoutError:
                    continue
                except ConnectionResetError:  # ICMP no Windows; ignorar
                    continue
                self.handle_datagram(data, (str(addr[0]), int(addr[1])))
        except KeyboardInterrupt:
            logger.info("encerrando por Ctrl+C")
        finally:
            self._cancel_pending()
            self.sock.close()
            logger.info("socket fechado")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Servidor UDP NetProbe")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--scenario",
        choices=sorted(SCENARIOS),
        help="simula perda e atraso (sem a opção, responde imediatamente)",
    )
    parser.add_argument("--seed", type=int, help="semente do sorteio de perda/atraso")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    conditions = SCENARIOS[args.scenario] if args.scenario else None
    if conditions is not None:
        logger.info("cenário %s: %s", args.scenario, conditions)
    UDPServer(args.host, args.port, conditions=conditions, seed=args.seed).serve_forever()


if __name__ == "__main__":
    main()
