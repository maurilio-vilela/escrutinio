# ADR-009 — Benford como informação; último dígito com expectativa suave como teste de anomalia

- **Status:** aceita
- **Data:** 2026-10-28
- **Tarefa:** T09

## Contexto

O escopo pede a curva de Benford (1º e 2º dígitos) por município e UF. Na
implementação, três tentativas de usar Benford como critério de anomalia
falharam nos dados sintéticos sem anomalia:

1. **Benford teórico com MAD de Nigrini:** 50 de 106 municípios sintéticos
   marcados. Contagens em faixa estreita têm 2º dígito quase uniforme.
2. **Referência empírica do grupo-pai** (município contra o resto da UF): 18
   falsos positivos. O padrão do 2º dígito depende do patamar de votos, que
   varia entre municípios vizinhos.
3. **Último dígito contra a uniforme:** falsos positivos em candidatos com poucos
   votos, cuja contagem cai rapidamente entre 10 e 19.

Na base real de 2026, 99,9% dos municípios "reprovam" Benford no 2º dígito.

## Decisão

- 1º e 2º dígito contra Benford: calculados, gravados e exibidos, com
  aplicabilidade `limitada`/`informativa`. Nunca geram anomalia.
- Último dígito contra a expectativa suave do próprio grupo (média móvel de 10
  unidades): é o teste de dígitos que gera anomalia
  (`q < 0,01` e `MAD > 0,012`).

## Consequências

- Nas fixtures, apenas os grupos plantados (A1 e A6) são apontados.
- Na base real, 1 anomalia em 3.602 testes adequados.
- O dashboard e o laudo precisam explicar por que a curva de Benford "reprova"
  sem que isso seja um alerta. A ressalva entra no contrato JSON do laudo.
