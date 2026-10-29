# Atualização dos dados

O TSE republica os arquivos quando corrige boletins ou totalizações. Este guia
mostra como reprocessar e como conferir o que mudou.

## Reprocessar

```bash
make dados
```

1. `make download` consulta o CDN do TSE. Se tamanho e data (`Last-Modified`)
   forem iguais aos do manifesto local, nada é baixado. Para forçar:
   `cd backend && uv run python scripts/download_tse.py --forcar`.
2. `make etl` extrai os CSVs (só se o zip for mais novo que o CSV extraído),
   carrega e modela num **arquivo novo** do DuckDB e troca o banco de forma
   atômica. Os resultados estatísticos antigos são descartados; o histórico
   de execuções é preservado.
3. `make stats` roda os três módulos e grava uma nova execução.

Com a API rodando, o mesmo pode ser feito por `POST /jobs` com
`{"tipo": "pipeline", "origem": "tse"}`. Durante o processamento, as rotas de
dados respondem 503.

## Conferir o que mudou

| Onde | O que olhar |
|---|---|
| `data/raw/2026/manifesto_download.json` | SHA-256 e `Last-Modified` de cada arquivo |
| Faixa de procedência do dashboard | Hash do arquivo e id da execução exibidos |
| `data/reports/reconciliacao_tse.md` | Seções, situações de reconciliação, consistência |
| `res_execucoes` (DuckDB) | Histórico de execuções com parâmetros, hashes, tempos e contagens |

Para comparar contagens entre execuções:

```bash
cd backend && uv run python -c "
import duckdb
c = duckdb.connect('../data/eleicoes2026.duckdb', read_only=True)
print(c.sql('SELECT id, sha256_arquivos, anomalias FROM res_execucoes ORDER BY concluida_em'))"
```

## Outro ano ou outra URL

`ELEICOES_ANO` e `ELEICOES_TSE_URL_BASE` no `.env`. O layout esperado está em
`backend/app/etl/layout.py`; a carga valida as colunas obrigatórias e falha com
a lista das ausentes. Colunas opcionais ausentes viram nulas.

## Mapas

As malhas do IBGE ficam em cache em `data/geo/`. Para baixá-las de novo, apague
a pasta; elas são buscadas na primeira visita a cada mapa.
