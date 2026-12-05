# NetProbe Frontend

Dashboard React para configurar experimentos UDP, acompanhar pacotes e visualizar métricas de RTT, jitter e timeouts.

## Desenvolvimento

```bash
npm install
npm run dev
```

Sem configuração adicional, a interface executa uma demonstração local. Para usar a API (`cd backend && uvicorn api.main:app --reload --port 8000`), copie `.env.example` para `.env.local` (ignorado pelo Git) e reinicie o `npm run dev`:

```bash
VITE_API_URL=http://localhost:8000/api
```

Contrato: `POST /experiments`, recebendo a configuração do formulário e retornando um experimento com a lista `probes`. Os tipos estão em `src/types.ts`. A porta do formulário não é usada: para cada cenário a API abre um servidor UDP efêmero em porta automática. O botão de parar cancela a requisição HTTP no navegador; a medição já iniciada no backend termina normalmente.

## Verificação

```bash
npm run lint
npm run build
```
