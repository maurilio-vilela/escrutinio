# Backlog de Execução

**Status:** concluído em 2026-10-28 · versão 1.0.0

## Progresso

| Tarefa | Status | Registro |
|---|---|---|
| T01 | ✅ concluída | [entregas/T01.md](entregas/T01.md) |
| T02 | ✅ concluída | [entregas/T02.md](entregas/T02.md) |
| T03 | ✅ concluída | [entregas/T03.md](entregas/T03.md) |
| T05 | ✅ concluída | [entregas/T05.md](entregas/T05.md) |
| T06 | ✅ concluída | [entregas/T06.md](entregas/T06.md) |
| T07 | ✅ concluída | [entregas/T07.md](entregas/T07.md) |
| T04 | ✅ concluída | [entregas/T04.md](entregas/T04.md) |
| T08 | ✅ concluída | [entregas/T08.md](entregas/T08.md) |
| T09 | ✅ concluída | [entregas/T09.md](entregas/T09.md) |
| T10 | ✅ concluída | [entregas/T10.md](entregas/T10.md) |
| T11 | ✅ concluída | [entregas/T11.md](entregas/T11.md) |
| T12 | ✅ concluída | [entregas/T12.md](entregas/T12.md) |
| T13 | ✅ concluída | [entregas/T13.md](entregas/T13.md) |
| T14 | ✅ concluída | [entregas/T14.md](entregas/T14.md) |
| T15 | ✅ concluída | [entregas/T15.md](entregas/T15.md) |
| T16 | ✅ concluída | [entregas/T16.md](entregas/T16.md) |
| T17 | ✅ concluída | [entregas/T17.md](entregas/T17.md) |
| T18 | ✅ concluída | [entregas/T18.md](entregas/T18.md) |
| T19 | ✅ concluída | [entregas/T19.md](entregas/T19.md) |
| T20 | ✅ concluída | [entregas/T20.md](entregas/T20.md) |
| T21 | ✅ concluída | [entregas/T21.md](entregas/T21.md) |
| T22 | ✅ concluída | [entregas/T22.md](entregas/T22.md) |
| T23 | ✅ concluída | [entregas/T23.md](entregas/T23.md) |
| T25 | ✅ concluída | [entregas/T25.md](entregas/T25.md) |
| T24 | ✅ concluída | [entregas/T24.md](entregas/T24.md) |
Convenção: cada tarefa indica a **persona** que assume o controle, o
entregável e o **critério de aceite** que o Tech Lead valida antes de
liberar a próxima. Uma tarefa por iteração.

Legenda de esforço: P (≤ 1 iteração curta) · M (1 iteração) · G (1 iteração longa, pode ser dividida).

---

## Época 0 — Fundação do projeto

| # | Tarefa | Persona | Esforço | Critério de aceite |
|---|---|---|---|---|
| T01 | Scaffold do monorepo: `backend/` (uv, pyproject, FastAPI mínimo, ruff, mypy, pytest), `frontend/` (Next.js 16 + TS + Tailwind + Recharts), `.gitignore`, `.env.example`, `README.md`, `git init` | Tech Lead | M | `make test` verde nos dois lados; `GET /health` responde; `npm run build` passa |
| T02 | Docker Compose (api + web), Makefile com alvos `setup/etl/stats/api/web/test/lint` | Tech Lead | P | `docker compose up` sobe api e web; Makefile documentado no README |
| T03 | CI local: pre-commit (ruff, prettier, eslint) e GitHub Actions opcional | Tech Lead | P | `pre-commit run --all-files` verde |

## Época 1 — Ingestão e preparação (ETL + DuckDB)

| # | Tarefa | Persona | Esforço | Critério de aceite |
|---|---|---|---|---|
| T04 | Downloader TSE: baixa `votacao_secao` e `detalhe_votacao_secao` 2026 por UF, com retry, checksum e cache em `data/raw/`; URL parametrizável | Eng. de Dados | M | Baixa 1 UF pequena (ex.: RR) e lista os arquivos; falha com mensagem clara se URL mudar |
| T05 | Gerador de fixtures sintéticas: ~2 UFs fictícias, ~3 mil seções, 2 turnos, com anomalias plantadas (repetições concentradas, deltas extremos, agregação) | Eng. de Dados + Estatístico | M | Fixtures reproduzíveis por seed; documento lista as anomalias plantadas e onde |
| T06 | Carga raw → DuckDB: leitura dos CSVs (Latin-1, `;`), filtro `CD_CARGO = 1`, tipagem, validação de schema, tabelas `raw_*` | Eng. de Dados | M | Carga da UF baixada + fixtures; contagens batem com o CSV; schema validado |
| T07 | Camada core e mart: `dim_secao`, `dim_votavel`, `fact_votos`, `fact_secao_turno`, `mart_secao_cruzada`, `mart_votos_wide`; relatório de reconciliação 1º×2º (seções só em um turno, aptos divergentes) | Eng. de Dados | G | JOIN por chave composta sem duplicidade; relatório de reconciliação gerado em `data/reports/` |

## Época 2 — Motor estatístico

| # | Tarefa | Persona | Esforço | Critério de aceite |
|---|---|---|---|---|
| T08 | `stats/common.py`: utilidades (z-score, p-values, MAD, faixas de comparecimento, grupos de referência com fallback zona→município→UF) + `docs/METODOLOGIA.md` v1 | Estatístico | M | Testes unitários com valores conhecidos; metodologia revisada pelo Tech Lead |
| T09 | Benford agrupado (1º e 2º dígitos) por município e UF; qui-quadrado, p-value, MAD, classificação; grava `res_benford` | Estatístico | M | Fixture uniforme reprovada, fixture log-normal aprovada; grupos com `n < N_MIN` marcados |
| T10 | Clusterização de repetições exatas: hipergeométrica condicionada por faixa de comparecimento, z-score, densidade; grava `res_repeticoes` | Estatístico | G | Anomalias plantadas em T05 aparecem no topo do ranking; distribuições aleatórias não geram falsos positivos acima de z=3 em mais de 0,3% dos casos |
| T11 | Deltas 1º×2º turno: métricas, z-score local, categoria `provavel_agregacao`; grava `res_deltas` | Estatístico | M | Deltas plantados detectados; casos de agregação classificados corretamente |
| T12 | `stats/runner.py`: executa os três módulos, versiona em `res_execucoes`, monta `RelatorioAnomalias` (contrato Pydantic) | Back-end | M | `make stats` roda ponta a ponta nas fixtures e na UF real; JSON validado pelo schema |

## Época 3 — API

| # | Tarefa | Persona | Esforço | Critério de aceite |
|---|---|---|---|---|
| T13 | Estrutura FastAPI: config, conexão DuckDB (read-only para consultas), `/health`, `/meta`, tratamento de erros, CORS | Back-end | P | OpenAPI gerado; testes de integração passando |
| T14 | Endpoints de consulta: `/benford`, `/repeticoes`, `/repeticoes/{id}/secoes`, `/deltas`, `/secoes/...` com filtros e paginação | Back-end | G | Todos os filtros cobertos por testes; resposta < 500 ms nas fixtures |
| T15 | Endpoints de jobs: `POST /jobs/etl`, `POST /jobs/stats`, `GET /jobs/{id}` com execução em background e log | Back-end | M | Job roda, status consultável, erro reportado |

## Época 4 — Laudo LLM

| # | Tarefa | Persona | Esforço | Critério de aceite |
|---|---|---|---|---|
| T16 | Prompt "Auditor Investigativo Neutro", cadeia LangChain (`ChatAnthropic`, temp 0), seleção de escopo (UF/município/cluster), validador de grounding | Eng. de IA | G | Laudo gerado para fixtures; validador reprova texto com número inventado (teste); nenhuma palavra conclusiva de fraude |
| T17 | Endpoints `POST /laudos`, `GET /laudos`, `GET /laudos/{id}`; persistência em `laudos` com JSON de entrada e status de validação | Back-end + Eng. de IA | M | Laudo persistido e recuperável; custo em tokens registrado |

## Época 5 — Front-end analítico

| # | Tarefa | Persona | Esforço | Critério de aceite |
|---|---|---|---|---|
| T18 | Layout base, navegação, tema claro/escuro, cliente de API tipado, página `/` com visão geral e ressalva metodológica | Front-end | M | Build passa; dados de `/meta` exibidos |
| T19 | Página `/benford`: filtros, gráfico observado × esperado, cards de estatísticas | Front-end | M | Gráfico coerente com a API nos dois dígitos |
| T20 | Página `/repeticoes`: tabela clusterizada virtualizada + drill-down de seções + mapa coroplético (Leaflet, de-para TSE→IBGE) | Front-end + Eng. de Dados | G | Top clusters navegáveis; mapa colore municípios por z-score |
| T21 | Página `/deltas`: tabela por métrica, dispersão delta × z, aba de prováveis agregações | Front-end | M | Filtros funcionam; agregações em aba separada |
| T22 | Página `/laudos`: lista, geração por escopo, visualização com badge de grounding e JSON lado a lado | Front-end | M | Fluxo completo gerar → ver laudo |

## Época 6 — Qualidade e entrega

| # | Tarefa | Persona | Esforço | Critério de aceite |
|---|---|---|---|---|
| T23 | Testes ponta a ponta (fixtures → ETL → stats → API → front) e smoke test no Docker | Tech Lead | M | Pipeline completo verde em um comando |
| T24 | Documentação final: README de uso, `METODOLOGIA.md` v2, limites e ressalvas, guia de atualização dos dados | Tech Lead + Estatístico | P | Novo usuário consegue rodar seguindo só o README |
| T25 | Desempenho com os 27 estados: tempos de ETL e stats, Parquet intermediário, ajustes de query | Eng. de Dados | M | ETL + stats completos em < 30 min em máquina local |

## Época 7 — Pedidos após a 1.0.0 (2026-10-29)

| # | Tarefa | Persona | Esforço | Critério de aceite |
|---|---|---|---|---|
| T26 | Partidos (consulta_cand), votos por região, comparativo 1º × 2º turno por seção e por candidato com balanço da origem dos votos, transferência estimada, repetições nacionais; tudo no laudo | Eng. de Dados + Estatístico + Back-end + Eng. de IA | G | Comparativo cobre todas as seções e bate com os totais oficiais; A7 detectada sem falsos positivos |
| T29 | Ordenação por coluna, busca de texto onde cabe, mensagens para o usuário final e layout mais largo | Front-end | M | Tabelas completas ordenam A–Z/Z–A; paginadas ordenam no servidor ou não ordenam; nenhuma instrução de operação no dashboard |
| T31 | Explicações "Como funciona" nas páginas de Dígitos e Laudos; laudos com milhar e magnitudes | Front-end + Eng. de IA | P | Explicações com números atuais da base; laudo real gerado e conferido |
| T32 | Laudo em PDF no formato ABNT (NBR 10719/14724/6023/6024/6027/6028) | Back-end + Eng. de IA + Front-end | M | PDF com capa, folha de rosto, resumo, sumário, seções numeradas, tabelas IBGE e referências |
| T33 | **Concluída:** Boletim de Urna 2026 (BU na Web), com horário de encerramento, biometria não habilitada e seções agregadas, testados com o método local do Escrutínio | Eng. de Dados + Estatístico + Back-end + Front-end | G | Ver resposta de 2026-10-29 sobre o relatório do X |
| T34 | Verificações automáticas de cada alarme com os dados públicos; laudo diz o que já foi conferido | Estatístico + Back-end + Eng. de IA + Front-end | M | Checagens por alarme, página Verificações, painéis na ficha e nas repetições, contrato 1.4 |
| T35 | Publicação em Docker Swarm: stack, segredo da chave, healthchecks, validação local | Tech Lead + Back-end | M | Stack local 1/1 saudável, filtros verdes via proxy, atualização sem queda do site |
| T36 | Análise por zona: empates, resultado idêntico, concentração de alarmes e zonas com o mesmo total; página e ficha da zona; laudo começa pela zona | Cientista de Dados + Back-end + Front-end + Eng. de IA | G | Esperado sem viés na base real; calibração conferida; A9 só pelo teste da zona; filtros e e2e verdes |
| T37 | Segurança para a publicação: rotas de operação, custo do laudo, proxy, cabeçalhos, Tunnel e segredos | Tech Lead + Back-end + Front-end | M | Ataques do relatório barrados na stack de produção; testes de segurança |
| T30 | Ordenação no servidor para as tabelas de alarmes (dígitos, repetições, variações) | Back-end + Front-end | P | Pendente: hoje elas seguem a ordem de raridade da API |
| T28 | Votos na lista do mapa; variação de cada finalista do 1º para o 2º turno por UF e município | Back-end + Front-end | P | Contagens conferem com `/votos/regioes`; painel no mapa de votos |
| T27 | Mapa de votos por partido (1º, 2º turno e diferença), página do comparativo com origem dos votos e exportação, página de repetições nacionais | Front-end | G | Mapas por UF e município; relatório filtrável e exportável; histograma nacional com picos |

---

## Ordem de execução proposta

T01 → T02 → T03 → T05 → T06 → T07 → T04 → T08 → T09 → T10 → T11 → T12 → T13 → T14 → T15 → T16 → T17 → T18 → T19 → T20 → T21 → T22 → T23 → T24 → T25

Observação: as fixtures (T05) vêm antes do download real (T04) para que
ETL e estatística sejam desenvolvidos e testados sem depender da
disponibilidade do portal do TSE. T04 entra logo em seguida para validar o
layout real do CSV de 2026.

## Parâmetros configuráveis (valores iniciais)

| Parâmetro | Padrão | Onde |
|---|---|---|
| `BENFORD_N_MIN` | 100 seções | `.env` |
| `REPETICOES_V_MIN` | 5 votos | `.env` |
| `REPETICOES_Z_MIN` | 3,0 | `.env` |
| `DELTAS_Z_MIN` | 3,0 | `.env` |
| `FAIXAS_COMPARECIMENTO` | decis por UF | `stats/common.py` |
| `LLM_MODEL` | `claude-opus-5-5` | `.env` |
| `LLM_EFFORT` | `medium` | `.env` |
