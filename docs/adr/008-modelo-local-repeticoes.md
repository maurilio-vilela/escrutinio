# ADR-008 — Expectativa local (beta-binomial) como modelo principal de repetições

- **Status:** aceita
- **Data:** 2026-10-28
- **Tarefa:** T08/T10

## Contexto

A arquitetura v0.1 previa testar repetições exatas com uma hipergeométrica
nacional condicionada apenas por faixa de comparecimento. Esse modelo ignora a
preferência política local. Em uma zona onde um candidato tem 70% dos votos,
valores próximos de 70% dos válidos se repetem muito mais do que no país.
O teste apontaria praticamente todos os redutos eleitorais como anômalos.

## Decisão

- **Modelo principal:** para cada turno, candidato e zona, ajustar uma
  beta-binomial (preferência média e sobredispersão da própria zona) e
  calcular quantas seções deveriam ter exatamente `v` votos. Comparar com o
  observado (z-score e cauda de Poisson) e corrigir por Benjamini-Hochberg.
- **Contexto:** manter o cálculo de concentração em relação ao Brasil
  (hipergeométrica por faixa de válidos), como pedido no escopo, com z-score e
  densidade, para exibição e para o laudo.

## Consequências

- Menos falsos positivos em redutos; a anomalia passa a significar "raro até
  para esta zona".
- O ajuste é feito com os próprios dados da zona, inclusive as seções
  suspeitas. Isso torna o teste levemente conservador.
- Custo computacional maior (avaliação da função de probabilidade por seção e
  valor), mitigado por vetorização em NumPy.

## Adendo (T10, 2026-10-28)

Nos dados reais, a beta-binomial sozinha apontou como raríssimas seções atípicas
(por exemplo, 3 seções com 8 votos para um candidato de 59% na zona). Foi
acrescentado um segundo modelo local, a **vizinhança de valores** (contagem em
`v` contra a média de `v±1…v±5`, com suavização de Laplace), e a anomalia passou
a exigir os dois. O nível da taxa de falsas descobertas foi fixado em 5%.
Detalhes em `docs/METODOLOGIA.md`.
