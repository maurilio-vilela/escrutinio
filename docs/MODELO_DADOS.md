# Modelo de dados (DuckDB)

Chave composta de seção em todas as tabelas:
`(sg_uf, cd_municipio, nr_zona, nr_secao)`. O número da zona é único dentro da
UF e o da seção é único dentro da zona.

Bancos:
- dados reais: `data/eleicoes2026.duckdb` (`make etl`)
- dados sintéticos: `data/fixtures/2026/eleicoes2026_fixtures.duckdb` (`make etl-fixtures`)

## Camada raw (T06)

| Tabela | Grão | Origem |
|---|---|---|
| `raw_votacao_secao` | turno × seção × votável (só votos > 0) | `votacao_secao_2026_BR.csv`, `CD_CARGO = 1` |
| `raw_detalhe_votacao_secao` | turno × seção | `detalhe_votacao_secao_2026_BR.csv`, `CD_CARGO = 1` |
| `raw_candidatura` | candidatura a Presidente | `consulta_cand_2026_BR.csv` (opcional, T26): partido, nome de urna, coligação |
| `raw_bu_votos` | turno × seção × votável (Presidente) | votos do Boletim de Urna, para conferir com o arquivo de votação (T34) |
| `raw_bu_secao` | turno × seção (Presidente) | Boletim de Urna (opcional, T33): abertura, encerramento, biometria não habilitada, seções agregadas, emissão |
| `meta_carga` | arquivo carregado | fonte (`tse`/`sintetico`), SHA-256, contagens, horário |

## Camada core (T07)

| Tabela | Grão | Destaques |
|---|---|---|
| `dim_votavel` | turno × votável | `tipo` (candidato/branco/nulo), total, `share_validos`, `finalista`, `nm_urna`, `sg_partido`, `nm_partido`, `ds_coligacao` (ligados por SQ_CANDIDATO) |
| `fact_secao_turno` | turno × seção | aptos, comparecimento, abstenções, válidos, brancos, nulos, taxas, situação de instalação, modelo da urna, horário de recebimento do BU |
| `fact_votos` | turno × seção × votável | **zeros recompostos** (o TSE omite linhas com zero votos) |
| `dim_secao` | seção | presença e aptos nos dois turnos, `delta_aptos`, `situacao_reconciliacao`, `exterior` |

### `situacao_reconciliacao`

| Valor | Regra | Tratamento no motor estatístico |
|---|---|---|
| `normal` | presente e instalada nos dois turnos, aptos dentro da tolerância | entra em todas as análises |
| `ausente_t1` / `ausente_t2` | existe em só um turno | fora dos deltas; listada como provável agregação |
| `nao_instalada` | `ST_SECAO_INSTALADA = 'Não'` em algum turno | fora dos deltas; provável agregação |
| `hospedeira_agregacao` | aptos fora da tolerância e há seção ausente ou não instalada no mesmo local de votação | fora dos deltas; provável agregação |
| `aptos_divergentes` | aptos fora da tolerância sem explicação no local | deltas de taxas mantidos, deltas absolutos sinalizados |

Tolerância de aptos: `max(10, 5% dos aptos)`, calibrada nos dados reais
(99,95% das seções variam até 10 aptos entre os turnos).

## Camada mart (T07)

| Tabela | Grão | Uso |
|---|---|---|
| `mart_secao_cruzada` | seção | métricas do 1º e do 2º turno lado a lado (`*_t1`, `*_t2`) e `delta_*` |
| `mart_finalistas_secao` | seção × finalista | votos e share de válidos nos dois turnos, `delta_share` |
| `mart_votos_wide` | turno × seção | uma coluna `v_<número>` por votável |
| `fact_bu_secao` | turno × seção | horário oficial de abertura e de encerramento, minutos após as 17h, faixa, taxa de biometria, agregadas, conferência com a base |
| `dim_fuso_municipio` | turno × município | fuso deduzido da abertura das urnas |
| `mart_verif_secao` | seção | fatos das checagens: boletim e diferença de votos, local e nome, local especial, aptos da seção e do local, agregação, horário, tipo de urna (T34) |
| `mart_votos_municipio` | turno × município × votável | votos, válidos e comparecimento do município (mapa de votos) |
| `mart_comparativo_secao` | seção (todas) | `*_t1`, `*_t2`, `delta_*` de aptos, comparecimento, abstenções, válidos, brancos, nulos; `votos_<nr>_t1/_t2` e `delta_<nr>` de cada candidato; balanço `ganho_finalistas`, `fonte_*`, `residuo_balanco` |

## Relatórios

| Tabela / arquivo | Conteúdo |
|---|---|
| `rel_reconciliacao` | métricas de consistência (presença, duplicidade, soma de votos × comparecimento etc.) |
| `data/reports/reconciliacao_<fonte>.md` e `.json` | o mesmo, legível e em JSON |

## Camada de resultados (T09–T12)

| Tabela | Conteúdo |
|---|---|
| `res_benford` | testes de dígitos por (turno, candidato, município/UF, teste) |
| `res_repeticoes` | clusters de valores repetidos por zona (p < 0,05 ou anômalos) |
| `res_deltas` | deltas com \|z\| ≥ 3, anômalos e saltos a partir de zero |
| `res_repeticoes_nacionais` | histograma nacional por (turno, candidato, valor), com esperado, p, q, alarme e dispersão (UFs, municípios, zonas) |
| `res_urnas_faixas`, `res_urnas_efeito` | faixas de encerramento; efeito do encerramento tardio (simples e na zona) |
| `res_biometria_resumo`, `res_biometria_secoes`, `res_biometria_associacao` | biometria: totais, seções fora do padrão, associação com o voto |
| `res_extremos`, `res_agregacao_oficial` | seções extremas; agregação segundo o BU |
| `res_verificacoes` | alarme | checagens automáticas (JSON) e resumo: atenção, possível explicação ou sem explicação nos dados (T34) |
| `res_zonas_empates` | por (turno, zona, critério): pares de seções empatadas observados e esperados, z, p, q, alarme e valores mais repetidos (JSON) (T36) |
| `res_zonas` | uma linha por zona: votos dos finalistas, alarmes da zona e das seções, concentração, menor q e prioridade (T36) |
| `res_zonas_totais`, `res_zonas_totais_grupos` | zonas do Brasil com o mesmo total de um finalista: resumo e grupos (T36) |
| `res_deltas_nulo` | parâmetros da t de Student do nulo empírico por métrica |
| `res_agregacoes` | seções de provável agregação (fora dos deltas) |
| `res_execucoes` | histórico de execuções: parâmetros, hashes, tempos, contagens |

As tabelas `res_*` (exceto `res_execucoes`) refletem sempre a última execução.
