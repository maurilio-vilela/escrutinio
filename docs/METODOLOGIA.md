# Metodologia estatística

**Versão:** 1 (T08, 2026-10-28) · Responsável: Cientista de Dados / Estatístico

Este documento descreve o que o motor estatístico calcula, por que, e quais
são os limites de cada teste. Ele é a referência para interpretar a API, o
dashboard e o laudo.

## Princípios

1. **Anomalia estatística não é prova de fraude.** Um resultado raro indica
   onde vale olhar com mais cuidado (boletim de urna, ata da seção, contexto
   local). Explicações benignas são sempre listadas.
2. **Comparar com o vizinho, não com o país.** Preferência política, tamanho
   de seção e comparecimento variam muito entre regiões. Todo teste usa um
   grupo de referência local quando isso é possível.
3. **Muitos testes geram falsos positivos.** Com centenas de milhares de
   seções, eventos de "1 em 1.000" acontecem centenas de vezes por acaso. Os
   p-values são corrigidos por Benjamini-Hochberg (taxa de falsas descobertas).
4. **Toda conta é feita no back-end.** O LLM recebe números prontos,
   inclusive a frase de raridade ("cerca de 1 em 83 milhões").

## Utilidades comuns (`app/stats/common.py`)

| Função | Definição |
|---|---|
| z-score clássico | `(x − média) / desvio` |
| z-score robusto | `(x − mediana) / (1,4826 × MAD)`; resistente a outliers |
| p bilateral normal | `P(|Z| ≥ |z|)` |
| cauda de Poisson | `P(N ≥ obs)`, `N ~ Poisson(esperado)`; aproximação conservadora para contagens de eventos raros |
| Benjamini-Hochberg | q-value de cada teste; `q < α` controla a fração esperada de falsas descobertas em α |
| beta-binomial | ajuste por momentos de preferência média `p` e sobredispersão `ρ` (correlação intra-classe) |
| raridade | `1/p` em texto pt-BR ("cerca de 1 em 2,5 mil") |

## Lei de Benford agrupada (T09)

- **Unidade:** votos de cada candidato em cada seção (zeros excluídos).
- **Agrupamento:** município e UF. Seção isolada nunca é testada: tem um só
  número por candidato.
- **Amostra mínima:** `BENFORD_N_MIN` observações (padrão 100). Grupos menores
  são marcados como `amostra_insuficiente` e não recebem p-value.
- **Testes:** 1º dígito (1–9) e 2º dígito (0–9).
- **Métricas:** qui-quadrado e p-value; **MAD** (desvio absoluto médio) com as
  faixas de Nigrini; para o 2º dígito, a média do dígito comparada a 4,187
  (teste "2BL" de Mebane).
- **Métrica principal: MAD.** O qui-quadrado rejeita qualquer desvio mínimo
  quando `n` é grande.
- **Ressalva sobre o 1º dígito:** votos por seção variam em uma faixa estreita
  (seções têm até ~500 eleitores). A Lei de Benford exige dados espalhados por
  várias ordens de grandeza. O teste do 1º dígito é reportado com o campo
  `aplicabilidade` e não deve ser usado isoladamente. O 2º dígito é o indicador
  usado na literatura de forense eleitoral (Mebane).

| Faixa MAD | 1º dígito | 2º dígito |
|---|---|---|
| Conformidade próxima | ≤ 0,006 | ≤ 0,008 |
| Aceitável | ≤ 0,012 | ≤ 0,010 |
| Marginal | ≤ 0,015 | ≤ 0,012 |
| Não conformidade | > 0,015 | > 0,012 |

## Repetições exatas concentradas (T10)

Pergunta: há zonas com **mais seções do que o esperado** em que um candidato
teve exatamente o mesmo número de votos `v`?

### Modelo principal: expectativa local (beta-binomial)

Para cada turno, candidato e zona:

1. Ajusta-se uma beta-binomial aos votos do candidato nas seções da zona,
   usando os válidos de cada seção como número de tentativas. Isso captura a
   preferência local (`p`) e a heterogeneidade entre seções (`ρ`).
2. Para cada valor `v ≥ REPETICOES_V_MIN` que aparece em pelo menos 2 seções
   da zona: `esperado = Σ P(Xᵢ = v)` sobre as seções da zona.
3. `z_local = (obs − esperado) / √Σ Pᵢ(1 − Pᵢ)` e `p_local = P(Poisson(esperado) ≥ obs)`.
4. q-value por Benjamini-Hochberg sobre **todos** os testes da execução.

Por que não comparar com o Brasil diretamente: num reduto onde um candidato
tem 70% dos votos, valores perto de 70% dos válidos se repetem naturalmente.
Uma comparação nacional apontaria todos os redutos como anômalos. Ver ADR-008.

### Contexto: concentração em relação ao Brasil

Também calculado, para responder à pergunta original ("50 seções com 114
votos na mesma zona é normal?"):

- Seções do país são divididas em faixas (decis) de votos válidos.
- `esperado_brasil = Σ_faixa n_zona,faixa × K_faixa(v) / N_faixa`, em que `K`
  é o número de seções do país naquela faixa com exatamente `v` votos.
- `z_brasil = (obs − esperado_brasil) / √variância hipergeométrica`.
- `densidade = obs / seções da zona`.

### Critério de anomalia

`q_local < REPETICOES_ALFA` (padrão 0,01) **e** `obs ≥ REPETICOES_OBS_MIN`
(padrão 3). O ranking é por `p_local`.

## Deltas entre 1º e 2º turno (T11)

- Seções `normal` e `aptos_divergentes` (ver `MODELO_DADOS.md`) entram no
  teste; seções de provável agregação são listadas à parte.
- Métricas: taxa de abstenção, taxa de brancos+nulos e share de válidos de
  cada finalista. `delta = valor_2º − valor_1º`.
- **Grupo de referência:** a zona, se tiver ao menos 30 seções válidas; senão
  o município; senão a UF.
- `z_robusto = (delta − mediana_grupo) / (1,4826 × MAD_grupo)`; o z clássico
  também é reportado.
- p bilateral normal e q-value de Benjamini-Hochberg por métrica.
- **Anomalia:** `|z_robusto| ≥ DELTAS_Z_MIN` (padrão 3) **e** `q < DELTAS_ALFA`
  (padrão 0,01).
- **Regras diretas** (sem z): comparecimento zero em um turno e positivo no
  outro (`salto_zero`); finalista com 0 votos no 1º turno e pelo menos
  `DELTAS_SALTO_MIN` (padrão 100) no 2º (`salto_zero_candidato`).

## Explicações benignas a considerar sempre

- Agregação de seções e seções não instaladas.
- Transferência de eleitores e revisão do cadastro entre turnos.
- Seções especiais (presídios, unidades de internação, comunidades isoladas,
  exterior) com perfil muito diferente do entorno.
- Redutos eleitorais e efeito de candidaturas locais.
- Erro de digitação em boletim recuperado por sistema de apuração.
