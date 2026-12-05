# NetProbe

Medição de desempenho de comunicação (latência, jitter e perda) com sockets UDP reais
(Python), API FastAPI e dashboard React.

## Arquitetura

```text
Frontend React/Vite (localhost:5173)
        │  HTTP/JSON: POST /api/experiments
        ▼
API FastAPI (localhost:8000, backend/api)
        │  UDPClient (backend/client)
        │  UDP: PING/PONG em JSON
        ▼
UDPServer efêmero (backend/server)
   em config.host:0, com as NetworkConditions do cenário
```

- HTTP é usado só entre frontend e API. A medição é sempre feita por UDP real
  (`socket.SOCK_DGRAM`).
- `backend/server`: servidor UDP com simulação opcional de perda e atraso.
- `backend/client`: cliente UDP, cálculo de RTT (`time.monotonic`) e métricas.
- `backend/api`: API HTTP que executa experimentos.
- `frontend`: dashboard (modo demonstração quando `VITE_API_URL` não está definida).

## Protocolo

Datagramas UTF-8 com JSON:

- cliente -> servidor: `{"type":"PING","sequence":N}`
- servidor -> cliente: `{"type":"PONG","sequence":N}`

Mensagens inválidas são registradas no log e ignoradas (sem resposta). O cliente
espera o PONG da mesma sequência até o timeout. PONGs de outras sequências são descartados.

Métricas: RTT mín/médio/máx dos pacotes recebidos, taxa de timeout e jitter, que é a
média de `|RTT[i] − RTT[i−1]|` entre RTTs recebidos consecutivos (os timeouts são
ignorados; `null` se houver menos de 2 RTTs).

## Cenários simulados

O servidor sorteia, para cada PING válido, se o pacote é descartado. Se não for,
responde após `max(0, gauss(atraso, jitter))` ms, sem bloquear o recebimento.

| Cenário    | Perda | Atraso médio | Jitter (desvio) |
|------------|-------|--------------|-----------------|
| `stable`   | 0%    | 5 ms         | 1 ms            |
| `variable` | 5%    | 30 ms        | 25 ms           |
| `loss`     | 25%   | 10 ms        | 3 ms            |

Sem `--scenario`, o servidor responde imediatamente, sem perda.

## API

- `GET /api/health` -> `{"status":"ok"}`
- `POST /api/experiments`: recebe `ExperimentConfig` e devolve `ExperimentResult`
  (formatos de `frontend/src/types.ts`, em camelCase).

Validação (422): `packetCount` 1–200, `intervalMs` 10–5000, `timeoutMs` 50–10000,
`port` 1–65535, `scenario` ∈ {stable, variable, loss} e
`packetCount × (intervalMs + timeoutMs) ≤ 60 s`.

Para cada experimento, a API sobe um `UDPServer` em uma thread, em `config.host`,
porta 0 (efêmera), com as condições do cenário. Em seguida roda o `UDPClient` contra
esse endereço e encerra o servidor no final (stop + join), mesmo em caso de erro.
**O campo `config.port` é validado, mas ignorado.** Se não for possível abrir o
socket em `config.host`, a resposta é 422.

Request:

```json
{
  "host": "127.0.0.1",
  "port": 5000,
  "packetCount": 3,
  "intervalMs": 100,
  "timeoutMs": 500,
  "scenario": "loss"
}
```

Response (200):

```json
{
  "id": "3f0c6a3e-7d1b-4a7e-9a7c-2f6f1d4b9e10",
  "startedAt": "2026-12-05T16:01:00.632329Z",
  "config": { "host": "127.0.0.1", "port": 5000, "packetCount": 3, "intervalMs": 100, "timeoutMs": 500, "scenario": "loss" },
  "probes": [
    { "sequence": 0, "sentAt": "2026-12-05T16:01:00.632796Z", "receivedAt": "2026-12-05T16:01:00.645001Z", "rttMs": 12.2, "status": "received" },
    { "sequence": 1, "sentAt": "2026-12-05T16:01:00.745311Z", "receivedAt": null, "rttMs": null, "status": "timeout" },
    { "sequence": 2, "sentAt": "2026-12-05T16:01:01.345872Z", "receivedAt": "2026-12-05T16:01:01.355130Z", "rttMs": 9.3, "status": "received" }
  ]
}
```

## Como rodar

Requisitos: Python 3.10+ (a CI usa 3.12) e Node 20+. Use um terminal para cada processo.

### Instalação

Linux/Mac:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cd ../frontend
npm ci
cp .env.example .env.local
```

Windows (PowerShell):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

cd ..\frontend
npm ci
Copy-Item .env.example .env.local
```

### Servidor UDP standalone (terminal 1)

Com o venv ativado, em `backend/` (mesmo comando no PowerShell):

```bash
python -m server.server --host 127.0.0.1 --port 5000 --scenario variable --seed 42
```

`--scenario` e `--seed` são opcionais. Use Ctrl+C para encerrar.

### Cliente CLI (terminal 2)

```bash
python -m client.client --host 127.0.0.1 --port 5000 --count 20 --interval 0.2 --timeout 1
```

Ao final, mostra enviados, recebidos, timeouts, RTT mín/máx/médio e jitter.

### API (terminal 3)

```bash
cd backend
uvicorn api.main:app --reload --port 8000
```

A API não precisa do servidor standalone: ela sobe o próprio servidor efêmero.

### Frontend (terminal 4)

```bash
cd frontend
npm run dev
```

Abra http://localhost:5173. Com `.env.local` contendo
`VITE_API_URL=http://localhost:8000/api`, o dashboard usa a API. Sem esse arquivo,
roda em modo demonstração. O botão de parar cancela a requisição no navegador, e a
medição já iniciada no backend termina normalmente.

## Testes

```bash
cd backend
ruff check .
mypy .
pytest -v

cd ../frontend
npm ci
npm run lint
npm run build
```

A CI (`.github/workflows/ci.yml`) roda os dois conjuntos em PRs para `main` e em pushes
para as branches de feature.
