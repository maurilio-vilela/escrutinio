# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [Não lançado]

### Adicionado
- T03: pre-commit com higiene de arquivos, bloqueio de arquivos grandes,
  ruff, mypy, Prettier, ESLint e tsc; alvos `make hooks` e `make check`.
- T02: Dockerfiles da API e do dashboard, `docker-compose.yml` com
  healthcheck e alvos `up`, `down`, `logs`, `ps` no Makefile.
- T01: scaffold do monorepo com back-end FastAPI (`/health`, `/meta`),
  configuração por ambiente, testes, ruff e mypy estrito.
- T01: front-end Next.js 16 com Tailwind 4, Recharts, Vitest, Prettier,
  cliente de API tipado e página inicial de status.
- T01: Makefile, `.env.example`, README, ADR-006 e ADR-007.
- Documento de arquitetura e backlog aprovados (v0.1).
