# Metodologia estatística

**Versão:** 1.1 (T09, 2026-10-28) · Responsável: Cientista de Dados / Estatístico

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

## Testes de dígitos agrupados: Benford e último dígito (T09)

- **Unidade:** votos de cada candidato em cada seção (zeros excluídos).
- **Agrupamento:** município e UF. Seção isolada nunca é testada.
- **Amostra mínima:** `BENFORD_N_MIN` observações (padrão 100). Abaixo disso o
  grupo fica como `amostra_insuficiente`, sem p-value e sem anomalia.

| Teste | Referência esperada | Papel |
|---|---|---|
| `1bl` — 1º dígito | Lei de Benford | **Informativo.** Curva exibida no dashboard |
| `2bl` — 2º dígito | Lei de Benford; média 4,187 (Mebane) | **Informativo.** Curva exibida no dashboard |
| `ultimo_digito` — último dígito (valores ≥ 10) | Expectativa suave do próprio grupo | **Gera anomalia** |

### Por que Benford é informativo e não gera anomalia

Votos por seção ficam numa faixa estreita (as seções têm até ~500 eleitores).
Nessa situação, o 1º dígito é dominado pelo tamanho típico da seção, e o 2º
dígito depende do patamar de votos do candidato em cada lugar. Na base real de
2026, 99,9% dos municípios e 39% das UFs ficam em "não conformidade" com
Benford no 2º dígito, sem nenhum indício de problema. Comparar o município com
o restante da UF também falha, porque os patamares de voto variam entre
vizinhos. A literatura chega à mesma conclusão (Deckert, Myagkov & Ordeshook,
2011, *Political Analysis*). Por isso as curvas são calculadas e exibidas, como
pedido no escopo, mas não disparam alertas. Ver ADR-009.

Métricas reportadas para 1BL e 2BL: qui-quadrado, p-value e q-value, MAD com as
faixas de Nigrini, MAD esperado só pelo acaso e, no 2º dígito, a média do dígito
com seu z-score.

### Último dígito com expectativa suave

Arredondamento e números inventados aparecem no dígito das unidades (excesso de
0 e 5, preferência por certos dígitos). Para cada grupo:

1. Monta-se o histograma `h[v]` dos votos.
2. Suaviza-se com média móvel de 10 unidades: `ĥ[v] = média de h[v−5 … v+4]`.
   Uma tendência linear passa intacta; picos em valores redondos se diluem.
3. Esperado do dígito `d` = soma de `ĥ[v]` para `v ≥ 10` com `v mod 10 = d`.
4. Qui-quadrado de aderência, q-value por Benjamini-Hochberg e MAD.

Aplicabilidade `limitada` se o desvio-padrão dos votos do grupo for menor que 5
(poucos valores distintos).

**Anomalia:** aplicabilidade adequada **e** `q < 0,01` **e** `MAD > 0,012`.
O MAD esperado só pelo acaso (`mad_acaso`) é reportado para dar escala.

Resultado de referência: nas fixtures, os dois grupos com anomalia plantada
(A6, votos arredondados; A1, 15 seções com 114 votos) são os únicos
apontados. Na base real de 2026, 1 entre 3.602 testes adequados.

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
