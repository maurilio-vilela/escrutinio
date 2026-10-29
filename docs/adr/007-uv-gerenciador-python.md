# ADR-007 — uv como gerenciador do ambiente Python

- **Status:** aceita
- **Data:** 2026-10-28
- **Tarefa:** T01

## Contexto

O Ubuntu 24.04 bloqueia `pip install` no Python do sistema (PEP 668). A
arquitetura previa `uv` para gerenciar dependências com lockfile.

## Decisão

Instalar o `uv` pelo instalador oficial da Astral em `~/.local/bin` e usar
`backend/pyproject.toml` + `backend/uv.lock`. O ambiente virtual fica em
`backend/.venv` (não versionado). O Makefile localiza o `uv` no PATH ou em
`~/.local/bin`.

## Consequências

- Instalação reprodutível com `uv sync`.
- Dependências de desenvolvimento ficam no grupo `dev` do `pyproject.toml`.
