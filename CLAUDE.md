# CLAUDE.md — NetProbe

## Identidade do projeto

NetProbe é um projeto acadêmico de Redes de Computadores que mede o desempenho
de comunicação (latência, perda) usando sockets UDP reais (`socket.SOCK_DGRAM`).

Tecnologias:

- Python: cliente e servidor UDP.
- FastAPI: API HTTP (apenas frontend <-> API).
- React + Vite + TypeScript: frontend.
- GitHub Actions: CI.
- Pytest, Mypy, Ruff: testes, tipos e qualidade.

Arquitetura: cliente e servidor falam UDP (protocolo PING/PONG em JSON).
HTTP será usado apenas entre frontend e API; nunca substitui o UDP.

```text
backend/server/   servidor UDP (protocol.py, server.py, scenarios.py)
backend/client/   cliente UDP (protocol.py, client.py, metrics.py)
backend/api/      API FastAPI (main.py, schemas.py)
backend/tests/    testes pytest
frontend/         dashboard React/Vite (src/types.ts define o contrato da API)
.github/workflows CI (jobs backend e frontend)
```

## Regras de desenvolvimento

- Nunca adicionar `Co-authored-by: Claude` ou qualquer trailer de coautoria de IA nos commits.
- Não adicionar Claude como coautor.
- Não modificar arquivos fora do escopo solicitado.
- Não sobrescrever implementações existentes sem analisá-las.
- Não adicionar dependências desnecessárias.
- Priorizar código simples, modular, legível e tipado.
- Não inventar resultados de testes.
- Não afirmar que uma funcionalidade funciona sem testá-la.
- Documentar alterações relevantes.

## Organização Git

Branches:

- `main`: código integrado.
- `fix/gitignore`: correções do .gitignore e de `frontend/src/lib`.
- `feature/udp-server`: servidor UDP e cenários de rede simulados.
- `feature/udp-client`: cliente UDP, timestamps e jitter.
- `feature/api`: API FastAPI.
- `feature/frontend-dashboard`: dashboard e integração com a API.

Não criar branch `develop`. Todos os PRs vão para `main`.

Conventional Commits, por exemplo:

- `feat(server): implement UDP server`
- `test(server): add UDP server tests`
- `ci: configure GitHub Actions`
- `docs: add project development guidelines`

## Qualidade

Antes de considerar qualquer implementação concluída, executar (em `backend/`):

1. `ruff check .`
2. `mypy .`
3. `pytest`

No frontend (em `frontend/`): `npm ci`, `npm run lint` e `npm run build`.

Não ignorar falhas para obter artificialmente um resultado verde.
