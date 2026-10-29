# Metodologia estatística

**Versão:** 2.0 (T24, 2026-10-28) · Responsável: Cientista de Dados / Estatístico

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

**Anomalia:** aplicabilidade adequada **e** `q < 0,05` **e** `MAD > 0,012`.
O MAD esperado só pelo acaso (`mad_acaso`) é reportado para dar escala.

Resultado de referência: nas fixtures, os dois grupos com anomalia plantada
(A6, votos arredondados; A1, 15 seções com 114 votos) são os únicos
apontados. Na base real de 2026, 1 entre 3.602 testes adequados.

## Repetições exatas concentradas (T10)

Pergunta: há zonas com **mais seções do que o esperado** em que um candidato
teve exatamente o mesmo número de votos `v`?

Testam-se todas as combinações (turno, candidato, zona, `v`) com
`v ≥ REPETICOES_V_MIN` (padrão 5) que aparecem em pelo menos 2 seções da zona.
Na base real de 2026 são cerca de 510 mil testes.

### Dois modelos locais, ambos exigidos

**1. Beta-binomial da zona.** Ajusta-se uma beta-binomial aos votos do
candidato nas seções da zona (válidos como tentativas), capturando preferência
local `p` e heterogeneidade `ρ`. `esperado_local = Σᵢ P(Xᵢ = v)`;
`z_local = (obs − esperado) / √Σ Pᵢ(1 − Pᵢ)`; `p_local` pela cauda de Poisson.
Responde: "esta zona comporta tantas seções com `v` votos?".

**2. Vizinhança de valores.** `esperado_vizinhanca` = média das contagens em
`v±1 … v±5` na mesma zona, mais uma pseudocontagem (suavização de Laplace);
`p_vizinhanca` pela cauda de Poisson. Responde: "`v` é um pico em relação aos
valores ao redor?".

**Por que os dois.** A beta-binomial tem caudas finas. Seções atípicas (aldeias,
presídios, seções muito pequenas ou muito grandes) ficam longe da média da zona
e a beta-binomial as trata como raríssimas, mesmo sem nenhuma repetição
suspeita. A vizinhança não sofre desse problema, mas sozinha não sabe se a
zona comporta aquele patamar de votos. Exigir os dois isola o fenômeno pedido:
um pico num número exato, improvável para aquela zona.

A pseudocontagem evita expectativa zero em caudas vazias. Sem ela, 3 seções
atípicas com o mesmo valor teriam q-value de 10⁻²⁴; com ela, a raridade passa a
refletir a chance real de coincidência.

### Contexto: concentração em relação ao Brasil

Calculado para responder à pergunta original do escopo ("50 seções com 114
votos na mesma zona é normal?"), mas não usado no critério:

- As seções do país são divididas em decis de votos válidos (por turno).
- `esperado_brasil = Σ_faixa n_zona,faixa × K_faixa(v) / N_faixa`.
- `z_brasil` com variância binomial por faixa; `densidade = obs / seções da zona`;
  `k_brasil` = seções do país com exatamente `v` votos para o candidato.

### Critério de anomalia

`q_local < 0,05` **e** `q_vizinhanca < 0,05` **e** `obs ≥ 3`. Os q-values usam
Benjamini-Hochberg sobre todos os testes da execução (taxa de falsas
descobertas de 5%, `REPETICOES_ALFA`). O ranking usa
`p_combinado = max(p_local, p_vizinhanca)`.

Calibração:

| Base | Testes | Alarmes |
|---|---:|---:|
| Fixtures sem nada plantado | 600+ | 0 |
| Fixtures com gabarito | 6.190 | 6 (A1, A2 e 4 valores redondos criados pelo A6) |
| Real 2026 | 509.506 | 12 |

Limite de sensibilidade: na versão inicial das fixtures, 10 seções com 37 votos
numa zona de 647 seções, em que o valor ocorria ~5 vezes por acaso, **não** eram
distinguíveis do acaso após a correção para milhares de testes. Repetições
discretas em zonas grandes podem passar despercebidas.

## Deltas entre 1º e 2º turno (T11)

- **Seções elegíveis:** situação `normal` ou `aptos_divergentes`, instaladas e
  com comparecimento nos dois turnos. As de provável agregação vão para a
  tabela `res_agregacoes`, sem z-score.
- **Métricas:** taxa de abstenção, taxa de brancos+nulos e share de válidos de
  cada finalista. `delta = valor_2º − valor_1º`.
- **Grupo de referência:** a zona, se tiver ao menos 30 seções elegíveis e MAD
  positivo; senão o município; senão a UF.
- `z_robusto = (delta − mediana_grupo) / (1,4826 × MAD_grupo)`; o z clássico
  (média e desvio) também é gravado.

### Nulo empírico (Efron)

Os z-robustos têm caudas bem mais pesadas que a normal: na base real, |z| ≥ 5
ocorre de 5 a 15 vezes mais do que a normal prevê. Usar a normal produziu 46%
de falsas descobertas nas fixtures. Por isso, para cada métrica, ajusta-se por
máxima verossimilhança uma **t de Student** aos próprios z-scores, e o p-value
bilateral vem dessa t. Acima de 100 mil valores, o ajuste usa uma amostra
**sistemática** dos z ordenados (quantis igualmente espaçados): reproduz o
ajuste com todos os dados e é determinística (ver T25). Os parâmetros ficam em
`res_deltas_nulo`. Na base real os graus de liberdade ficam entre 10 e 15.

**Anomalia:** `|z_robusto| ≥ 3` **e** `q < 0,05` (Benjamini-Hochberg por
métrica). Na prática, só passam desvios de 7 a 12 MADs na base real.

### Regras diretas

- `salto_zero`: comparecimento zero em um turno e positivo no outro, em seção
  instalada e sem sinal de agregação.
- `salto_zero_candidato`: finalista com 0 votos no 1º turno e pelo menos
  `DELTAS_SALTO_MIN` (padrão 100) no 2º, com comparecimento no 1º turno.

### Calibração

| Base | Alarmes |
|---|---:|
| Fixtures com gabarito | 8 (6 do A3 e 2 do A4), nenhum falso |
| Real 2026 | 135 variações em 111 seções, mais 1 salto a partir de zero |

Limite de sensibilidade: quedas de abstenção de 7 a 18 pontos em uma zona cujo
desvio típico entre turnos é de ~4 pontos (z de −2,4 a −5,9) **não** são
distinguidas do acaso após a correção para dezenas de milhares de testes.

## Repetições nacionais (T26, ADR-012)

Pergunta: algum número exato de votos aparece, para um candidato e um turno,
em mais seções do Brasil do que a forma da distribuição permite esperar?

- **Histograma nacional.** Conta, para cada valor `v`, quantas seções
  instaladas deram exatamente `v` votos ao candidato.
- **Esperado.** Ajuste quadrático de `log(seções + 0,5)` nos vizinhos
  `v±1..6`, sem o próprio `v`. Valores com menos de 30 seções na vizinhança
  não são testados.
- **Teste.** Binomial negativa com média igual ao esperado e variância igual
  ao esperado mais a incerteza do ajuste. O p-value é unilateral (excesso) e
  há BH a 5% sobre todos os valores dos dois turnos.
- **Alarme.** q < 0,05 e pelo menos 5 seções acima do esperado.
- **Dispersão.** Cada valor traz em quantas UFs, municípios e zonas aparece, e
  a zona mais frequente. Um pico concentrado numa zona é padrão local (ver
  repetições por zona); um pico espalhado é padrão nacional.

## Comparativo entre turnos e origem dos votos (T26, ADR-013)

Descritivo, sem alarmes.

- **Por seção e por candidato.** O comparativo traz 1º turno, 2º turno e
  diferença de aptos, comparecimento, abstenções, válidos, brancos, nulos e
  votos de cada candidato. Quem não foi ao 2º turno tem 0 nele, e a diferença
  é o que cedeu.
- **Todas as seções.** O relatório cobre todas as seções. Os totais e as
  diferenças totais (2º menos 1º) batem exatamente com os totais oficiais por
  votável. A soma das diferenças só das seções presentes nos dois turnos é
  informada à parte (`delta_comparaveis`).
- **Balanço exato.** `ganho dos finalistas = demais candidatos do 1º turno +
  queda das abstenções + queda dos brancos + queda dos nulos + variação de
  aptos + resíduo`. O resíduo é zero nas seções presentes nos dois turnos.
  Nas demais (não instaladas ou sem um dos turnos) ele mostra a diferença que
  a contabilidade não explica.
- **Divisão por candidato, estimada.** Regressão ecológica de Goodman entre as
  seções regulares do escopo, sem intercepto, com erros-padrão HC1 e
  intervalo de 95%. As taxas dos finalistas somam 100% por fonte.
  - Hipótese: a taxa é a mesma em todas as seções do escopo.
  - Taxa fora de 0–100% (folga de 5 pontos) = estimativa não plausível ali.
  - Fontes líquidas: um eleitor que votou em branco no 1º turno e se absteve
    no 2º não aparece como movimento.

## Horário de encerramento e biometria (T33, ADR-015)

Dados do Boletim de Urna, com a hora local convertida ao horário oficial pelo
fuso de cada município. O fuso é deduzido da abertura das urnas, às 8h de
Brasília.

- **Encerramento tardio** (depois das 17h15 no 2º turno): cada seção tardia é
  comparada com as que fecharam no horário na mesma zona. A comparação se
  separa em "diferença já no 1º turno" e "mudança do 1º para o 2º turno", com
  erro agrupado. A comparação simples com o país aparece só como referência,
  porque mistura geografia.
- **Biometria:** totais por turno e UF; seções fora do padrão por z robusto
  contra a zona, com nulo empírico t e FDR de 5%; associação com o voto
  dentro da zona (efeitos fixos de zona, erro agrupado).
- **Seções extremas e agregação oficial:** descritivas.

## Verificações automáticas (T34, ADR-016)

Depois dos testes, cada alarme passa por checagens feitas com os dados
públicos:
- boletim de urna × arquivo publicado, voto a voto;
- local de votação e locais de perfil próprio;
- aptos e remanejamento no mesmo local;
- agregação oficial;
- horário e tipo de urna.

O alarme fica marcado como "atenção", "possível explicação nos dados" ou "sem
explicação nos dados". A ata da seção e o contexto local seguem como
conferência manual.

## Análise por zona (T36, ADR-018)

A zona é a unidade de partida. Testes da zona inteira, em cada turno:

| Teste | Observado | Esperado | Cauda |
|---|---|---|---|
| Empates de um finalista | pares de seções com o mesmo número de votos (seções com ≥ 5 votos) | pares a 1 e 2 votos de distância, corrigidos pela curvatura gaussiana | t de Student ajustada aos escores; variância ajustada aos dados |
| Resultado idêntico | pares com os mesmos votos para os dois finalistas | 4 vizinhos no plano dos finalistas, mesma correção; piso gaussiano | binomial negativa |
| Concentração de alarmes | seções com alarme de variação ou biometria | total do país × fração de seções da zona | Poisson |
| Zonas com o mesmo total (Brasil) | pares de zonas com o mesmo total de um finalista | pares a 1 e 2 votos | Poisson |

**Por que extrapolar e não simular.** "Borrar" os votos em ±k e contar os
empates subestima o esperado sempre que a distribuição tem curvatura. Na
base real isso criaria um falso excesso de 6% de resultados idênticos. Os
pares a distância δ seguem R(δ) ≈ R(0)·exp(−δ²/4σ²) numa forma gaussiana.
Desfazendo esse fator, cada vizinho estima R(0) sem viés. Na base real, a
soma observada e a esperada batem nos três critérios: 1.744.298 contra
1.744.709, 1.583.185 contra 1.581.213 e 26.846 contra 27.254.

**Variância.** O observado e o esperado vêm do mesmo histograma e andam
juntos, então a variância da diferença é bem menor que a de Poisson.
- **Empates:** a variância é ajustada aos próprios dados, como função de λ e do
  número de seções. Na base real, a dispersão (obs − esp)²/var fica entre
  0,98 e 1,08 em todas as faixas de λ.
- **Resultado idêntico:** a variância analítica já é conservadora (0,8 a 0,95).

**Critério.** q < 0,05 (BH por critério) e observado acima do esperado. A
lista de zonas ordena primeiro as que têm alarme próprio, depois o menor q.

## Nível de significância unificado

Os quatro módulos com alarmes usam taxa de falsas descobertas de 5%
(`BENFORD_ALFA`, `REPETICOES_ALFA` — também nas repetições nacionais —,
`DELTAS_ALFA`). Em média, até 5% dos alarmes de cada módulo
podem ser falsos positivos.

## Limites

- **Controle de falsas descobertas, não de erros.** Cada módulo controla a
  taxa de falsas descobertas em 5%: em média, até 1 em cada 20 alarmes pode ser
  acaso. Um alarme isolado é um ponto de verificação, não um achado.
- **Sensibilidade.** Manipulações discretas não são detectadas: 10 seções com um
  valor que já ocorre ~5 vezes por acaso numa zona de 650 seções, ou quedas de
  abstenção de 7 a 18 pontos numa zona com desvio típico de 4 pontos, ficam
  abaixo do limiar depois da correção para centenas de milhares de testes.
- **Modelos locais.** Todos os testes comparam a seção com seu entorno (zona,
  município, UF). Um padrão que afete uma zona inteira de forma homogênea não é
  visível como anomalia dentro dela.
- **Benford.** Os testes do 1º e do 2º dígito são exibidos, mas não geram
  alarme (ADR-009): votos por seção não satisfazem as premissas da lei.
- **Agregações.** Seções não instaladas, ausentes em um turno ou hospedeiras de
  agregação ficam fora dos deltas. Uma irregularidade que se pareça com
  agregação não seria apontada.
- **Dados.** O sistema confia nos arquivos publicados pelo TSE. Ele confere a
  consistência interna (soma de votos igual ao comparecimento, presença nos dois
  turnos), mas não confere boletins impressos.
- **Laudo.** O texto é gerado por um modelo de linguagem. O validador confere
  números e linguagem conclusiva, mas não a interpretação. Leia o laudo junto
  com o relatório de origem, que fica anexado a ele.

## Resultado de referência (base real de 2026)

| Módulo | Testes | Alarmes |
|---|---:|---:|
| Último dígito | 3.602 grupos adequados | 3 |
| Repetições | 509.506 | 12 |
| Repetições nacionais | 1.381 valores | 0 |
| Variações entre turnos | cerca de 2 milhões | 135 em 111 seções, mais 1 salto a partir de zero |
| Agregações (fora dos alarmes) | — | 41 seções não instaladas |
| Zonas: empates de um finalista | 10.560 zonas × turnos | 0 (Angatuba/SP 215 com q = 0,051) |
| Zonas: resultado idêntico | 5.280 | 0 |
| Zonas: concentração de alarmes | 2.641 zonas | 9 |

## Explicações benignas a considerar sempre

- Agregação de seções e seções não instaladas.
- Transferência de eleitores e revisão do cadastro entre turnos.
- Seções especiais (presídios, unidades de internação, comunidades isoladas,
  exterior) com perfil muito diferente do entorno.
- Redutos eleitorais e efeito de candidaturas locais.
- Erro de digitação em boletim recuperado por sistema de apuração.
