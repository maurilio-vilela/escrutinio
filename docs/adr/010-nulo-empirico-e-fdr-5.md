# ADR-010 — Nulo empírico t nos deltas e FDR de 5% em todos os módulos

- **Status:** aceita
- **Data:** 2026-10-28
- **Tarefa:** T11

## Contexto

Com p-values da normal sobre o z robusto, as fixtures sem anomalia nas métricas
de share e brancos+nulos geraram 6 falsos positivos em 13 alarmes (46%). Os
z-robustos têm caudas mais pesadas que a normal: na base real, |z| ≥ 5 ocorre
5 a 15 vezes mais do que o previsto. Além disso, cada módulo usava um nível
diferente (1% ou 5%).

## Decisão

- Deltas: p-value pela t de Student ajustada aos z-scores de cada métrica
  (nulo empírico de Efron), parâmetros gravados em `res_deltas_nulo`.
- Taxa de falsas descobertas de 5% em Benford, repetições e deltas.

## Consequências

- Fixtures: só o gabarito (A3, A4) é apontado.
- Base real: 144 alarmes de delta em 117 seções, todos com |z| ≥ 7.
- Quedas moderadas (z entre 3 e 6) deixam de ser apontadas; o limite está
  documentado na metodologia.

## Adendo (T25, 2026-10-28)

O ajuste da t usava uma amostra **aleatória** de 100 mil z-scores. Como a ordem
das linhas devolvidas pelo banco não é garantida, a mesma base gerava contagens
diferentes (147 e 150), e sementes diferentes faziam a contagem de uma métrica
variar de 22 a 38. O ajuste passou a usar uma amostra sistemática dos valores
ordenados, que coincide com o ajuste completo (diferença máxima de 1 alarme por
métrica) e é reprodutível. Contagem atual na base real: 135 variações extremas
em 111 seções.
