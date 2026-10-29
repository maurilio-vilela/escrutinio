# eleicoes2026 — Auditoria Estatística das Eleições Presidenciais 2026

Aplicação web para auditoria estatística e análise forense dos dados de
**votação por seção** do TSE (cargo Presidente, 1º e 2º turnos de 2026).

> **Regra de ouro:** toda a matemática (z-score, p-value, variância, Benford)
> é calculada no back-end em Python + DuckDB. O LLM apenas redige o laudo a
> partir de resultados já calculados.
>
> **Ressalva:** anomalias estatísticas indicam onde olhar, não o que concluir.
> Elas não constituem, por si só, evidência de fraude.

## Stack

- **Back-end:** Python 3.12, FastAPI, DuckDB, SciPy, Pandas (gerenciado com `uv`)
- **Front-end:** Next.js 16 (App Router), TypeScript, Tailwind CSS 4, Recharts
- **Laudo:** LangChain + Claude (Época 4)

## Pré-requisitos

- Python 3.12+ e [uv](https://docs.astral.sh/uv/)
- Node.js 24+ e npm

## Início rápido

```bash
cp .env.example .env
make setup      # instala dependências
make api        # terminal 1: API em http://localhost:8000/docs
make web        # terminal 2: dashboard em http://localhost:3000
make test       # testes do back-end e do front-end
make lint       # lint, formatação e tipos
make hooks      # ativa as verificações automáticas antes de cada commit
```

Se as portas 8000 ou 3000 já estiverem ocupadas na sua máquina, troque-as:

```bash
make api API_PORT=8010
make web API_PORT=8010 WEB_PORT=3010
```

## Dados

```bash
make dados          # baixa os arquivos do TSE (~476 MB, com cache) e roda o ETL
make etl-fixtures   # alternativa sem download: dados sintéticos com anomalias plantadas
```

Os relatórios de reconciliação ficam em `data/reports/`. Detalhes em
[docs/MODELO_DADOS.md](docs/MODELO_DADOS.md) e [docs/FIXTURES.md](docs/FIXTURES.md).

## Rodando com Docker

```bash
make up                              # API em :8000 e dashboard em :3000
make up API_PORT=8010 WEB_PORT=3010  # portas alternativas
make down
```

A pasta `data/` é montada no container da API, então o banco gerado
localmente é reaproveitado.

## Estrutura

```
backend/    API FastAPI, ETL, motor estatístico, módulo LLM
frontend/   Dashboard Next.js
data/       Bases do TSE e banco DuckDB (não versionado)
docs/       Arquitetura, backlog, ADRs, entregas e changelog
```

## Documentação

- [Arquitetura](docs/ARQUITETURA.md)
- [API](docs/API.md)
- [Metodologia estatística](docs/METODOLOGIA.md)
- [Backlog e status](docs/BACKLOG.md)
- [Decisões de arquitetura (ADRs)](docs/adr/)
- [Registro de entregas por tarefa](docs/entregas/)
- [Changelog](docs/CHANGELOG.md)

## Fluxo de trabalho

Cada tarefa do backlog é desenvolvida em uma branch `tNN-descricao`,
validada pelos critérios de aceite e integrada na `main` com merge `--no-ff`.
Cada entrega gera um registro em `docs/entregas/TNN.md`.
