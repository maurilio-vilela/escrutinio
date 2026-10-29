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
| `GET /filtros/candidatos` | Votáveis por turno, com partido, nome de urna e coligação | `turno` |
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
| `GET /votos/regioes` | Votos de cada candidato nos dois turnos por UF ou por município da UF: share, vencedor, margem e diferenças | `uf` |
| `GET /votos/variacao-finalistas` | Variação de cada finalista do 1º para o 2º turno por UF ou município: diferenças de votos e de share, em quantas regiões cresceu ou caiu (e quais) e em quantas ganhou mais votos que o adversário | `uf` |
| `GET /comparativo/secoes` | Comparativo por seção: 1º, 2º turno e diferença de aptos, comparecimento, abstenções, válidos, brancos, nulos e de cada candidato, com o balanço das fontes | `uf`, `municipio`, `zona`, `situacao`, `ordenar` (`secao`, métrica ou nº do candidato), `direcao` (`abs`, `desc`, `asc`) |
| `GET /comparativo/secoes.csv` | O mesmo recorte, completo, em CSV (`;`, UTF-8 com BOM) | os mesmos |
| `GET /comparativo/resumo` | Totais do recorte; `delta` = total do 2º − total do 1º (todas as seções) | `uf`, `municipio`, `zona`, `situacao` |
| `GET /comparativo/origem-votos` | De onde vieram os votos acrescidos: balanço exato e transferência estimada por candidato | `uf`, `municipio`, `zona` |
| `GET /repeticoes-nacionais` | Valores de votos testados no Brasil (alarmes primeiro) | `turno`, `candidato`, `apenas_anomalias` |
| `GET /repeticoes-nacionais/histograma` | Histograma nacional completo de um candidato num turno, com esperado e teste | `turno`, `candidato` |
| `GET /repeticoes-nacionais/secoes` | Seções com exatamente `valor` votos para o candidato | `turno`, `candidato`, `valor`, `uf` |
| `GET /urnas/resumo` | Horário de encerramento, efeito das seções tardias, biometria, seções extremas e agregação oficial | — |
| `GET /urnas/biometria/secoes` | Seções com liberação sem biometria fora do padrão | `uf` |
| `GET /verificacoes` | Alarmes com as checagens automáticas | `modulo`, `resumo`, `uf`, `alarme_id` |
| `GET /verificacoes/resumo` | Alarmes por módulo e resultado | — |
| `GET /verificacoes/secao/{uf}/{municipio}/{zona}/{secao}` | Checagens de qualquer seção | — |
| `GET /zonas/resumo` | Quantas zonas têm cada alarme, testes somados e zonas com o mesmo total no Brasil | — |
| `GET /zonas` | Zonas em ordem de prioridade, com alarmes da zona e das seções | `uf`, `apenas_alarmes`, `ordem` (`prioridade`, `secoes_com_alarme`, `n_secoes`, `uf`) |
| `GET /zonas/{uf}/{zona}` | Ficha da zona: testes por turno e critério, valores mais repetidos, repetições por valor e todas as seções com os votos dos finalistas e quantas outras repetem cada número | — |
| `GET /zonas/totais/grupos` | Grupos de zonas do Brasil com o mesmo total de um finalista | `turno`, `candidato` |
| `GET /relatorio` | Contrato `RelatorioAnomalias` do escopo | `nivel`, `uf`, `municipio`, `zona`, `top` |

## Processamento

| Rota | Descrição |
|---|---|
| `POST /jobs` | Corpo `{"tipo": "download\|etl\|stats\|pipeline", "origem": "tse\|fixtures"}`; 202, ou 409 se já houver job |
| `GET /jobs` | Histórico (memória da API) |
| `GET /jobs/{id}` | Status, etapa, erro e últimas 40 linhas do log |

## Laudos

- `GET /laudos/{id}/pdf`: laudo em PDF, relatório técnico-científico ABNT (NBR 10719 e 14724; ver ADR-014).

| Rota | Descrição |
|---|---|
| `POST /laudos` | Corpo `{"nivel": "brasil\|uf\|municipio\|zona", "uf", "municipio", "zona", "top"}`; 202 com o id; 503 sem `ANTHROPIC_API_KEY` |
| `GET /laudos` | Lista (sem texto) |
| `GET /laudos/{id}` | Laudo completo: texto, grounding, tokens e o JSON exato enviado ao modelo |
| `GET /laudos/{id}/markdown` | Markdown com cabeçalho de procedência |

## Tempos na base real de 2026

Entre 27 ms e 132 ms por requisição (499 mil seções, máquina local).
