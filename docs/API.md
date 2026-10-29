# API — referência rápida

Documentação interativa completa em `http://localhost:8000/docs` (OpenAPI).
Todas as rotas de dados são somente leitura. Durante um processamento (job ou
CLI escrevendo no banco) elas respondem **503**; sem estatística executada,
**409**.

## Paginação

Listas devolvem `{ itens, total, proximo_cursor }`. Para a próxima página, envie
`cursor=<proximo_cursor>`. `limite` vai de 1 a 500 (padrão 50).

## Rotas

| Rota | Descrição | Filtros principais |
|---|---|---|
| `GET /health` | Saúde | — |
| `GET /meta` | Fonte dos dados, cargas (SHA-256), reconciliação, última execução | — |
| `GET /filtros/candidatos` | Votáveis por turno | `turno` |
| `GET /filtros/ufs` | UFs com contagens | — |
| `GET /filtros/municipios` | Municípios | `uf` |
| `GET /filtros/zonas` | Zonas com município principal | `uf` |
| `GET /benford` | Testes de dígitos com curvas observada e esperada | `turno`, `nivel`, `teste`, `uf`, `municipio`, `candidato`, `apenas_anomalias`, `apenas_testaveis` |
| `GET /repeticoes` | Clusters de valores repetidos (padrão: só anomalias) | `turno`, `candidato`, `uf`, `zona`, `municipio`, `apenas_anomalias`, `min_obs` |
| `GET /repeticoes/{id}` | Cluster e suas seções | id `turno-candidato-UF-zona-votos` |
| `GET /deltas` | Variações entre turnos (padrão: só anomalias) | `metrica`, `tipo`, `uf`, `municipio`, `zona`, `apenas_anomalias`, `min_abs_z` |
| `GET /deltas/metricas` | Métricas, unidades, contagens e parâmetros do nulo empírico | — |
| `GET /agregacoes` | Seções de provável agregação / não instaladas | `uf`, `municipio` |
| `GET /secoes/{uf}/{municipio}/{zona}/{secao}` | Ficha da seção: turnos, votos, anomalias | — |
| `GET /mapa/ufs` | Anomalias por UF | — |
| `GET /mapa/municipios` | Anomalias por município | `uf`, `apenas_com_anomalia` |
| `GET /geo/ufs` | Malha das UFs (IBGE) | — |
| `GET /geo/municipios` | Malha dos municípios com o código TSE correspondente | `uf` |
| `GET /relatorio` | Contrato `RelatorioAnomalias` do escopo | `nivel`, `uf`, `municipio`, `zona`, `top` |

## Processamento

| Rota | Descrição |
|---|---|
| `POST /jobs` | Corpo `{"tipo": "download\|etl\|stats\|pipeline", "origem": "tse\|fixtures"}`; 202, ou 409 se já houver job |
| `GET /jobs` | Histórico (memória da API) |
| `GET /jobs/{id}` | Status, etapa, erro e últimas 40 linhas do log |

## Laudos

| Rota | Descrição |
|---|---|
| `POST /laudos` | Corpo `{"nivel": "brasil\|uf\|municipio\|zona", "uf", "municipio", "zona", "top"}`; 202 com o id; 503 sem `ANTHROPIC_API_KEY` |
| `GET /laudos` | Lista (sem texto) |
| `GET /laudos/{id}` | Laudo completo: texto, grounding, tokens e o JSON exato enviado ao modelo |
| `GET /laudos/{id}/markdown` | Markdown com cabeçalho de procedência |

## Tempos na base real de 2026

Entre 27 ms e 132 ms por requisição (499 mil seções, máquina local).
