<p><img src="frontend/public/logo.svg" alt="" width="56" height="56"></p>

# Escrutínio — Auditoria das eleições presidenciais 2026

*Escrutínio* é a apuração dos votos e, também, o exame minucioso de algo:
este sistema faz o segundo sobre o primeiro.

Aplicação local para auditoria estatística dos dados abertos do TSE de
**votação por seção** da eleição presidencial de 2026 (1º e 2º turnos). Ela
procura padrões raros nas 499 mil seções, mostra onde estão num dashboard e
redige um laudo neutro com um modelo de linguagem.

> **Regra de ouro.** Toda a matemática (z-scores, p-values, q-values, valores
> esperados) é feita no back-end, em Python e DuckDB. O modelo de linguagem só
> redige; cada número do laudo é conferido automaticamente contra o relatório.
>
> **Ressalva.** Anomalia estatística indica onde olhar, não o que concluir. Não
> é, por si só, evidência de fraude ou irregularidade.

## O que o sistema analisa

| Módulo | Pergunta | Detalhes |
|---|---|---|
| Dígitos | O último dígito dos votos de um candidato num município foge do esperado? (A curva de Benford do 1º e do 2º dígito é exibida como informação.) | [Metodologia](docs/METODOLOGIA.md) |
| Repetições | Uma zona tem mais seções do que o esperado com **exatamente** o mesmo número de votos para um candidato? | idem |
| Variações entre turnos | A abstenção, os brancos e nulos ou os votos de um finalista mudaram, entre os turnos, muito mais do que nas seções vizinhas? | idem |
| Repetições no Brasil | Algum número exato de votos aparece, para um candidato e um turno, em mais seções do país do que a forma da distribuição permite? | [ADR-012](docs/adr/012-repeticoes-nacionais.md) |
| Comparativo entre turnos (descritivo) | Em cada seção, quanto mudaram abstenções, brancos, nulos e os votos de cada candidato? De onde vieram os votos acrescidos a cada finalista? Exporta CSV com todas as seções. | [ADR-013](docs/adr/013-origem-dos-votos-regressao-ecologica.md) |
| Mapa de votos (descritivo) | Como cada candidato e partido votou por UF e município, nos dois turnos, e quanto ganhou do 1º para o 2º? | — |

## Requisitos

- Linux ou macOS com 4 GB de RAM livres (a base nacional usa até 2 GB)
- Python 3.12+ e [uv](https://docs.astral.sh/uv/)
- Node.js 24+ e npm
- Opcional: Docker com Compose; chave da API da Anthropic para os laudos

## Começando

```bash
git clone <este repositório> && cd eleicoes2026
cp .env.example .env          # ajuste se quiser (portas, limiares, chave da API)
make setup                    # instala dependências do back-end e do front-end
make hooks                    # opcional: verificações automáticas antes de cada commit
```

### Com os dados reais do TSE

```bash
make dados    # baixa ~476 MB do TSE (com cache), carrega no DuckDB e roda a estatística (~2 min)
make api      # terminal 1: API em http://localhost:8000 (documentação em /docs)
make web      # terminal 2: dashboard em http://localhost:3000
```

### Sem baixar nada: dados sintéticos

```bash
make pipeline-fixtures   # gera dados com anomalias plantadas, carrega e analisa (~5 s)
make api-fixtures        # terminal 1: API servindo o banco sintético
make web                 # terminal 2: dashboard (mostra uma faixa amarela de dados sintéticos)
```

O gabarito das anomalias plantadas está em [docs/FIXTURES.md](docs/FIXTURES.md).

### Portas ocupadas

```bash
make api API_PORT=8010
make web API_PORT=8010 WEB_PORT=3010
```

### Com Docker

```bash
make dados                           # o banco é gerado no host e montado no container
make up                              # API em :8000 e dashboard em :3000
make up API_PORT=8010 WEB_PORT=3010  # portas alternativas
make down
```

## Laudos

Defina `ANTHROPIC_API_KEY` no `.env` e reinicie a API. Gere pela página
**Laudos** do dashboard ou pela linha de comando:

```bash
make laudo                            # Brasil
make laudo ARGS="--nivel uf --uf SP"  # uma UF (também: municipio, zona)
```

O modelo padrão é o Claude Opus 5.5 com esforço `medium` (configurável).
Cada laudo guarda o JSON exato enviado ao modelo e o resultado da verificação
de números.

## Comandos

| Comando | O que faz |
|---|---|
| `make help` | Lista todos os alvos |
| `make dados` | Download (com cache) + ETL + estatística, dados reais |
| `make download` / `make etl` / `make stats` | Cada etapa separada |
| `make pipeline-fixtures` | Fixtures + ETL + estatística, dados sintéticos |
| `make api` / `make api-fixtures` / `make web` | Servidores de desenvolvimento |
| `make up` / `make down` / `make logs` | Docker |
| `make stack-build` / `make stack-deploy` / `make stack-ps` / `make stack-rm` | Docker Swarm (publicação; ver [docs/DEPLOY.md](docs/DEPLOY.md)) |
| `make laudo` | Laudo pela linha de comando |
| `make test` | Testes do back-end (pytest) e do front-end (Vitest) |
| `make lint` | Lint, formatação e tipos |
| `make e2e` | Ponta a ponta: fixtures → ETL → estatística → API → dashboard em produção |
| `make check` | Todos os hooks do pre-commit |

Processamentos também podem ser disparados pela API (`POST /jobs`); veja
[docs/API.md](docs/API.md).

## Estrutura

```
backend/
  app/etl/        download do TSE, carga raw, modelagem core/mart, fixtures
  app/stats/      dígitos, repetições, deltas, utilidades, runner
  app/llm/        prompt, cadeia LangChain, validador de grounding, repositório de laudos
  app/api/        rotas FastAPI
  app/geo.py      malhas do IBGE e correspondência TSE → IBGE
  scripts/        CLIs usadas pelo Makefile e pelos jobs
frontend/
  app/            páginas (App Router)
  components/     régua de raridade, gráficos, mapa, interface
  lib/            cliente da API, tipos, formatação
data/             dados e banco (não versionado)
docs/             documentação
scripts/e2e.sh    teste ponta a ponta
```

## Documentação

| Documento | Conteúdo |
|---|---|
| [Metodologia](docs/METODOLOGIA.md) | Testes, critérios de alarme, limites e explicações benignas |
| [Modelo de dados](docs/MODELO_DADOS.md) | Tabelas do DuckDB e reconciliação entre turnos |
| [Atualização dos dados](docs/ATUALIZACAO_DADOS.md) | Como reprocessar quando o TSE republicar |
| [API](docs/API.md) | Rotas, filtros, paginação |
| [Design](docs/DESIGN.md) | Cores, tipografia, régua de raridade |
| [Arquitetura](docs/ARQUITETURA.md) | Visão geral e decisões |
| [Decisões (ADRs)](docs/adr/) | Por que cada escolha foi feita |
| [Backlog](docs/BACKLOG.md) e [entregas](docs/entregas/) | O que foi feito em cada tarefa e como foi validado |
| [Changelog](docs/CHANGELOG.md) | Versões |
| [Fixtures](docs/FIXTURES.md) | Dados sintéticos e gabarito |

## Limites

Leia a seção "Limites" da [metodologia](docs/METODOLOGIA.md) antes de usar os
resultados. Em resumo: o sistema controla a taxa de falsas descobertas em 5%
por módulo, não detecta manipulações discretas em zonas grandes, e não
substitui a verificação dos boletins de urna.
