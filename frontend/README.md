# Front-end — eleicoes2026

Dashboard Next.js 16 (App Router) + TypeScript + Tailwind CSS 4 + Recharts.
Ver `../docs/ARQUITETURA.md`, seção 10.

```bash
npm install
npm run dev          # http://localhost:3000 (espera a API em NEXT_PUBLIC_API_URL)
npm test             # vitest
npm run lint         # eslint
npm run typecheck    # tsc
npm run format:check # prettier
npm run build        # build de produção
```

Variáveis de ambiente: `API_URL` (lida em tempo de execução pelo servidor Next) e
`NEXT_PUBLIC_API_URL` (fixada no build, usada no navegador). Padrão `http://localhost:8000`.
