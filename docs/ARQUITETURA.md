# Arquitetura — Auditoria Estatística das Eleições Presidenciais 2026

**Status:** implementada, versão 1.0.0 (2026-10-28). Este documento é a
arquitetura aprovada no início; as mudanças feitas durante a execução estão
resumidas na seção 0 e detalhadas nas ADRs 006 a 011.
**Data:** 2026-10-28
**Tech Lead / Arquiteto:** Agente Principal

---

## 0. O que mudou durante a execução

| Tema | Plano v0.1 | Implementado | Registro |
|---|---|---|---|
| Front-end | Next.js 15 | Next.js 16 (vulnerabilidades do 15) | ADR-006 |
| Arquivos do TSE | Um por UF | Presidente vem em arquivo nacional `_BR` | T04 |
| Reconciliação | Agregação = seção ausente | Em 2026 aparece como seção não instalada; tolerância de aptos calibrada | T06, T07 |
| Benford | MAD como critério de alarme | Benford informativo; último dígito com expectativa suave gera alarme | ADR-009 |
| Repetições | Hipergeométrica nacional | Beta-binomial da zona **e** vizinhança de valores; nacional como contexto | ADR-008 |
| Deltas | p da normal | Nulo empírico t (amostra sistemática) | ADR-010 |
| Significância | 1% | Taxa de falsas descobertas de 5% em todos os módulos | ADR-010 |
| LLM | Sonnet, temperatura 0 | Opus 5.5, sem temperatura (rejeitada pela API), esforço configurável | ADR-011 |
| Laudos | Tabela no DuckDB | SQLite separado (a API só lê o DuckDB) | T17 |
| Mapa | Leaflet | SVG com d3-geo projetado no servidor, malhas do IBGE | T20 |

## 1. Propósito

Aplicação web para auditoria estatística e análise forense dos dados consolidados
do TSE (Votação por Seção Eleitoral, 1º e 2º turnos de 2026, cargo Presidente).
O sistema cruza as bases, calcula indicadores de anomalia e produz um laudo
textual neutro.

### Regra de ouro

> **100% da matemática (Z-score, p-value, variância, qui-quadrado, MAD) é
> calculada no back-end em Python + DuckDB.** O LLM nunca recebe dados brutos
> nem executa cálculos. Ele recebe um JSON com resultados prontos e atua apenas
> como redator do laudo.

Essa regra é imposta em três camadas (ver §7):
1. o módulo LLM só enxerga a saída do motor estatístico (schema fechado);
2. o prompt proíbe cálculo e inferência numérica;
3. um validador de *grounding* rejeita laudos cujos números não existam no JSON de entrada.

### Postura analítica

Anomalia estatística **não é** evidência de fraude. Toda saída do sistema
(API, dashboard e laudo) carrega essa ressalva e apresenta as explicações
benignas conhecidas (agregação de seções, tamanho de seção, migração de
eleitores, características socioeconômicas regionais). O sistema aponta
*onde olhar*, não *o que concluir*.

---

## 2. Equipe virtual (personas)

| Persona | Responsabilidade | Entregáveis principais |
|---|---|---|
| **Tech Lead / Arquiteto** | Decisões de arquitetura, integração, revisão, controle de qualidade entre tarefas | Este documento, ADRs, revisão de cada entrega |
| **Engenheiro de Dados** | Download, ETL, modelagem no DuckDB, chaves compostas, reconciliação 1º×2º turno | `backend/app/etl/*`, schema DuckDB, relatório de reconciliação |
| **Cientista de Dados / Estatístico** | Benford, clusterização de repetições, deltas entre turnos, escolha dos testes e limiares | `backend/app/stats/*`, notas metodológicas, testes unitários com casos sintéticos |
| **Desenvolvedor Back-end** | API FastAPI, schemas Pydantic, paginação, jobs de processamento, persistência de resultados | `backend/app/api/*`, `backend/app/schemas/*` |
| **Engenheiro de IA** | Prompt do "Auditor Investigativo Neutro", cadeia LangChain, validador de grounding | `backend/app/llm/*` |
| **Desenvolvedor Front-end** | Dashboard Next.js (App Router), gráficos Recharts, tabelas, mapa, tela de laudo | `frontend/*` |

Cada tarefa do backlog anuncia qual persona assume o controle. O Tech Lead
revisa e valida antes de liberar a próxima.

---

## 3. Stack

| Camada | Tecnologia | Motivo |
|---|---|---|
| Linguagem analítica | Python 3.12 | Já instalado; ecossistema SciPy/Pandas |
| Banco analítico | DuckDB (arquivo local `data/eleicoes2026.duckdb`) | Colunar, embutido, lê CSV/Parquet nativamente, JOINs em dezenas de milhões de linhas em segundos, zero infraestrutura |
| Estatística | `scipy.stats`, `numpy`, `pandas` | Qui-quadrado, hipergeométrica, z-scores, MAD |
| API | FastAPI + Pydantic v2 + Uvicorn | Tipagem forte, OpenAPI automático, async |
| LLM | LangChain + `langchain-anthropic` (modelo padrão `claude-opus-5-5`, configurável por env; ver ADR-011) | Saída estruturada, troca de provedor sem reescrever a cadeia |
| Front-end | Next.js 16 (App Router; ver ADR-006) + TypeScript + Tailwind CSS + Recharts | Exigido pelo brief; SSR para tabelas grandes, gráficos declarativos |
| Mapas | Leaflet + GeoJSON de municípios (IBGE), com de-para TSE→IBGE | Mapa coroplético/térmico sem dependência de serviço pago |
| Gerência de deps | `uv` (Python) e `npm` (Node 24) | Rápido e reprodutível (`uv.lock`, `package-lock.json`) |
| Qualidade | `ruff`, `mypy`, `pytest`; `eslint`, `prettier`, `vitest` | Padrão de mercado |
| Infra local | Docker Compose (api + web), Makefile | Um comando sobe tudo |

Postgres **não** é usado nesta fase: o DuckDB cobre o analítico e os resultados
são persistidos no próprio arquivo DuckDB. Se houver multiusuário/escrita
concorrente no futuro, resultados e laudos migram para Postgres (ADR futura).

---

## 4. Estrutura do repositório

```
eleicoes2026/
├── README.md
├── Makefile                      # make setup | etl | stats | api | web | test
├── docker-compose.yml
├── .env.example
├── docs/
│   ├── ARQUITETURA.md            # este documento
│   ├── BACKLOG.md
│   ├── METODOLOGIA.md            # notas estatísticas (produzido na Época 2)
│   └── adr/                      # decisões de arquitetura numeradas
├── backend/
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py               # FastAPI app factory
│   │   ├── core/                 # config (pydantic-settings), logging
│   │   ├── db/                   # conexão DuckDB, DDL, migrations simples
│   │   ├── etl/                  # download, carga raw, marts
│   │   ├── stats/                # benford.py, repeticoes.py, deltas.py, common.py, runner.py
│   │   ├── llm/                  # prompts.py, chain.py, grounding.py
│   │   ├── schemas/              # Pydantic (entrada/saída da API e contrato do LLM)
│   │   └── api/routers/          # meta, benford, repeticoes, deltas, laudos, jobs
│   ├── tests/                    # pytest; fixtures sintéticas em tests/fixtures/
│   └── scripts/                  # CLIs: download_tse.py, run_etl.py, run_stats.py
├── frontend/
│   ├── package.json
│   ├── app/                      # App Router: /, /benford, /repeticoes, /deltas, /laudos
│   ├── components/               # gráficos, tabelas, mapa, layout
│   └── lib/                      # cliente da API tipado, formatadores
└── data/                         # gitignored
    ├── raw/                      # zips/CSVs do TSE
    ├── parquet/                  # CSV convertido (opcional, acelera recargas)
    └── eleicoes2026.duckdb
```

---

## 5. Dados de entrada (TSE)

Fonte: Portal de Dados Abertos do TSE, conjunto "Resultados — 2026".

| Arquivo (por UF) | Uso | Colunas-chave |
|---|---|---|
| `votacao_secao_2026_{UF}.csv` | Votos por votável em cada seção | `NR_TURNO, SG_UF, CD_MUNICIPIO, NM_MUNICIPIO, NR_ZONA, NR_SECAO, CD_CARGO, NR_VOTAVEL, NM_VOTAVEL, QT_VOTOS, NR_LOCAL_VOTACAO` |
| `detalhe_votacao_secao_2026_{UF}.csv` | Aptos, comparecimento, abstenção, brancos, nulos por seção | `QT_APTOS, QT_COMPARECIMENTO, QT_ABSTENCOES, QT_VOTOS_NOMINAIS, QT_VOTOS_BRANCOS, QT_VOTOS_NULOS, QT_VOTOS_LEGENDA` |
| `eleitorado_local_votacao_2026.csv` (opcional, Época 5) | Coordenadas dos locais de votação para o mapa | `NR_LATITUDE, NR_LONGITUDE, NR_LOCAL_VOTACAO` |

Convenções do TSE a tratar no ETL: separador `;`, codificação Latin-1,
`CD_CARGO = 1` (Presidente), `NR_VOTAVEL 95` = branco, `96` = nulo,
valores `-1`/`#NULO#` como ausentes.

**Risco conhecido — seções agregadas:** o TSE pode agregar seções pequenas em
outra seção do mesmo local, e a agregação pode mudar entre turnos. Isso gera
"0 votos → 300 votos" sem qualquer irregularidade. O ETL produz um relatório de
reconciliação e marca seções presentes em apenas um turno ou com `QT_APTOS`
divergente entre turnos; o motor de deltas trata esses casos separadamente.

**Modo fixture:** todo o pipeline roda também sobre um conjunto sintético
pequeno (gerado por script, com anomalias plantadas) para desenvolvimento e
testes sem depender do download.

---

## 6. Modelo de dados (DuckDB)

> Implementado nas T06 e T07. A referência atualizada, com as tabelas reais e
> as regras de reconciliação, está em [MODELO_DADOS.md](MODELO_DADOS.md).

Chave composta de seção: `(sg_uf, cd_municipio, nr_zona, nr_secao)`.

### Camada raw (espelho do CSV, tipado)
- `raw_votacao_secao`
- `raw_detalhe_votacao_secao`

### Camada core
- `dim_secao` — uma linha por seção: chave composta, `nm_municipio`, `nr_local_votacao`, flags `presente_t1`, `presente_t2`, `aptos_t1`, `aptos_t2`, `flag_agregacao_suspeita`.
- `dim_votavel` — candidatos, branco, nulo, por turno.
- `fact_votos` — `(turno, chave_secao, nr_votavel) → qt_votos`.
- `fact_secao_turno` — `(turno, chave_secao) → qt_aptos, qt_comparecimento, qt_abstencoes, qt_validos, qt_brancos, qt_nulos, taxa_abstencao, taxa_brancos_nulos`.

### Camada mart
- `mart_secao_cruzada` — JOIN 1º×2º por chave composta; colunas lado a lado (aptos, comparecimento, abstenção, válidos, votos por candidato finalista) e deltas absolutos e relativos.
- `mart_votos_wide` — uma linha por `(turno, seção)` com uma coluna por candidato.

### Camada de resultados (saída do motor estatístico)
- `res_benford` — `(turno, nivel [UF|municipio], chave_grupo, candidato, digito [1|2], n_obs, freq_obs[], freq_esp[], chi2, p_value, mad, classificacao_mad)`.
- `res_repeticoes` — `(turno, candidato, qt_votos, nr_zona, n_obs_zona, n_esp_zona, z_score, p_value_hipergeom, n_total_brasil, densidade)`.
- `res_deltas` — `(chave_secao, metrica, valor_t1, valor_t2, delta, z_score_local, p_value, grupo_referencia, flag_agregacao)`.
- `res_execucoes` — metadados de cada rodada (versão do código, parâmetros, timestamps, hash do dado).
- `laudos` — `(id, escopo, json_entrada, texto, modelo, tokens, validacao_grounding, criado_em)`.

---

## 7. Motor estatístico (resumo metodológico)

Detalhamento completo sairá em `docs/METODOLOGIA.md` na Época 2.

### 7.1 Lei de Benford agrupada

> Revisado pela ADR-009: Benford (1º e 2º dígitos) é exibido como informação e
> o teste do último dígito com expectativa suave é o que gera anomalia.
- Unidade de observação: `qt_votos` do candidato em cada seção.
- Agrupamento: **município** e **UF** (nunca a seção isolada). Grupos com
  `n < N_MIN` (padrão 100 seções) são reportados como "amostra insuficiente".
- Testes: 1º dígito e 2º dígito; estatísticas qui-quadrado + p-value e
  **MAD (Nigrini)** com faixas de conformidade. O MAD é a métrica principal
  porque o qui-quadrado rejeita tudo quando `n` é grande.
- Ressalva metodológica embutida: o 1º dígito é pouco confiável para votos por
  seção (tamanhos de seção são limitados, ~200–400 eleitores); o 2º dígito é o
  indicador defensável. O laudo recebe essa ressalva como campo do JSON.

### 7.2 Clusterização de repetições exatas

> Refinado pela ADR-008: o modelo principal passou a ser a expectativa local
> (beta-binomial por zona); a hipergeométrica nacional ficou como contexto.
> Metodologia vigente em [METODOLOGIA.md](METODOLOGIA.md).
- Para cada `(turno, candidato, qt_votos = v)`: conta-se quantas seções no
  Brasil têm exatamente `v` votos (`K`) e quantas dessas caem em cada zona.
- Hipótese nula: as `K` seções se distribuem entre zonas proporcionalmente ao
  número de seções de cada zona **dentro da mesma faixa de comparecimento**
  (seções de tamanho parecido naturalmente repetem valores parecidos).
- Estatística: p-value pela distribuição hipergeométrica
  (`scipy.stats.hypergeom.sf`) e z-score `(obs − esp)/√var`.
- Saída: ranking de `(zona, candidato, v)` por z-score, com densidade
  (`obs/n_secoes_zona`) e lista das seções envolvidas.
- Valores triviais (`v ≤ V_MIN`, padrão 5) são ignorados.

### 7.3 Deltas 1º × 2º turno
- Sobre `mart_secao_cruzada`, para cada métrica (taxa de abstenção, taxa de
  brancos+nulos, válidos/aptos, share de cada finalista):
  `delta = valor_t2 − valor_t1`.
- O z-score é **local**: cada delta é comparado à distribuição dos deltas das
  demais seções da mesma zona (fallback: município, depois UF). Oscilação de
  abstenção acima de `Z_MIN` (padrão 3) desvios é sinalizada.
- Casos "0 → N" ou `aptos` divergente são classificados como
  `provavel_agregacao` e exibidos em lista própria, não como anomalia.

### 7.4 Contrato de saída para o LLM
Um único Pydantic model `RelatorioAnomalias` com: escopo, parâmetros usados,
listas tipadas de anomalias (cada uma com estatística, p-value, z-score,
tamanho de amostra, grupo de referência e explicações benignas aplicáveis) e
ressalvas metodológicas. Esse é **o único** objeto que o módulo LLM aceita.

---

## 8. Módulo de laudo (LLM)

- Cadeia LangChain com `ChatAnthropic` (modelo e esforço por env). Sem
  `temperature`, que a API passou a rejeitar (ADR-011).
- Prompt de sistema: "Auditor Investigativo Neutro". Regras: não calcular, não
  extrapolar, não usar as palavras "fraude"/"manipulação" como conclusão,
  explicar o grau de raridade em linguagem acessível, citar sempre o grupo de
  referência e as explicações benignas, terminar com "próximos passos de
  verificação".
- **Validador de grounding:** extrai todos os números do texto gerado e
  verifica que cada um existe no JSON de entrada (com tolerância de
  arredondamento). Laudo reprovado é regenerado uma vez; se falhar de novo,
  é salvo com `validacao_grounding = reprovado` e o front exibe aviso.
- Resultado persistido em `data/laudos.sqlite3` (arquivo separado do DuckDB,
  ver T17) com o JSON exato usado, para auditoria do próprio laudo.

---

## 9. API (FastAPI)

| Rota | Função |
|---|---|
| `GET /health`, `GET /meta` | Saúde, versão, última execução, parâmetros |
| `GET /benford?turno&nivel&uf&municipio&candidato&digito` | Curva observada × esperada + estatísticas |
| `GET /repeticoes?turno&candidato&uf&min_z&page` | Clusters ranqueados por z-score |
| `GET /repeticoes/{id}/secoes` | Seções que compõem um cluster |
| `GET /deltas?metrica&uf&zona&min_z&page` | Deltas anômalos e lista de prováveis agregações |
| `GET /secoes/{uf}/{municipio}/{zona}/{secao}` | Ficha completa de uma seção nos dois turnos |
| `POST /jobs/etl`, `POST /jobs/stats`, `GET /jobs/{id}` | Disparo e acompanhamento das rodadas (background tasks) |
| `POST /laudos`, `GET /laudos/{id}`, `GET /laudos` | Geração e consulta de laudos |

Paginação por cursor, filtros validados por Pydantic, CORS restrito ao front.

---

## 10. Front-end (Next.js App Router)

| Rota | Conteúdo |
|---|---|
| `/` | Visão geral: status dos dados, contadores de anomalias por módulo, ressalva metodológica |
| `/benford` | Seletor turno/nível/UF/município/candidato/dígito; gráfico de barras observado × esperado (Recharts); cards de qui-quadrado, p-value, MAD e classificação |
| `/repeticoes` | Tabela clusterizada ordenável/filtrável; mapa coroplético por município com intensidade de z-score; drill-down para as seções |
| `/deltas` | Tabela de deltas anômalos por métrica; gráfico de dispersão delta × z; aba separada de prováveis agregações |
| `/laudos` | Lista de laudos; tela de geração (escolhe escopo), visualização do texto com badge de validação de grounding e o JSON de entrada ao lado |

Design: Tailwind, tema claro/escuro, tabelas com virtualização para milhares
de linhas, estados de carregamento e vazio em todas as telas.

---

## 11. Decisões de arquitetura registradas (ADRs)

- **ADR-001** DuckDB em vez de Postgres para a fase analítica.
- **ADR-002** Toda estatística no back-end; LLM sem acesso a dados brutos; validador de grounding obrigatório.
- **ADR-003** Benford apenas em agregados (município/UF), com MAD como métrica principal e ressalva sobre 1º dígito.
- **ADR-004** Z-scores de deltas e repetições sempre relativos a um grupo de referência local (zona → município → UF).
- **ADR-005** Seções agregadas tratadas como categoria própria, não como anomalia.
- **ADR-006** Next.js 16 em vez de 15 (vulnerabilidades no PostCSS do Next 15).
- **ADR-007** `uv` como gerenciador do ambiente Python.
- **ADR-011** Laudo com Claude Opus 5.5, sem parâmetros de amostragem.
- **ADR-010** Nulo empírico t nos deltas; FDR de 5% em todos os módulos.
- **ADR-009** Benford informativo; último dígito com expectativa suave gera anomalia.
- **ADR-008** Expectativa local (beta-binomial) como modelo principal de repetições.

---

## 12. Riscos e mitigação

| Risco | Mitigação |
|---|---|
| Layout do CSV 2026 diferente do esperado | Validação de schema na carga; mapeamento de colunas em arquivo de configuração |
| Dados ainda não publicados ou URL diferente | Modo fixture sintético; downloader com URL parametrizada e verificação de checksum |
| Falsos positivos por agregação de seções | Reconciliação no ETL + categoria `provavel_agregacao` |
| Qui-quadrado rejeitando tudo em `n` grande | MAD como métrica principal; p-values reportados com `n` |
| LLM "inventar" números | Validador de grounding + temperatura 0 + schema fechado |
| Volume (dezenas de milhões de linhas) | DuckDB colunar; conversão para Parquet; índices lógicos por chave composta |
| Leitura indevida dos resultados como prova de fraude | Ressalvas obrigatórias em API, UI e laudo; linguagem neutra |
