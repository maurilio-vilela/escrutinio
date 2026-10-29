# ADR-012 — Repetições nacionais com expectativa local em escala logarítmica

- **Status:** aceita
- **Data:** 2026-10-29
- **Tarefa:** T26

## Contexto

O usuário pediu uma verificação do mesmo número de votos em seções de todo o
Brasil, por candidato e nos dois turnos. O módulo de repetições (ADR-008) só
compara a seção com a própria zona e não enxerga um padrão espalhado pelo país.

## Decisão

Para cada (turno, candidato), o histograma nacional "seções com exatamente `v`
votos" é comparado, valor a valor, com o esperado pelos vizinhos `v±1..6`
(sem o próprio `v`), via ajuste quadrático de `log(seções + 0,5)`.

- **Escala logarítmica.** Uma parábola nas contagens brutas falha nas caudas
  que caem exponencialmente (candidatos pequenos). No protótipo, ela apontou
  como "picos" os valores de 10 a 14 votos de um candidato com cauda
  geométrica. Em escala log esses falsos picos desaparecem.
- **Teste.** Binomial negativa com média igual ao esperado e variância igual
  ao esperado mais a variância do ajuste (método delta). O p-value é
  unilateral, só para excesso.
- **Alarme.** BH a 5% sobre todos os valores dos dois turnos, e excesso de pelo
  menos 5 seções.
- **Unidade de contagem.** A contagem é de seções. Contar zonas distintas
  deixava o teste conservador demais (nenhum p < 0,01 na base real).

Alternativas descartadas:
- Recalibrar o escore pela mediana e pelo MAD de todos os testes: deu um alarme
  falso nas fixtures, num valor concentrado numa zona com seções parecidas.
- Contagem bruta com Poisson: sem a incerteza do ajuste, o teste fica
  liberal demais.

## Validação

- **Base real de 2026:** 1.381 valores testados, cerca de 1% com p < 0,01
  (calibrado) e nenhum alarme.
- **Simulação sem pico:** nenhum alarme. Um pico injetado de 15% num valor
  com cerca de 2.800 seções (cerca de 415 seções a mais) é detectado.
- **Fixtures:** o novo caso A7 (72 seções de 18 zonas com 128 votos para o
  candidato 20 no 2º turno) é o único alarme, com z = 9,3.

## Consequências

- Cada alarme informa onde o valor se concentra: UFs, municípios, zonas e a
  zona mais frequente. Concentração numa zona aponta para o módulo por zona.
- O teste não vê padrões em valores com menos de 30 seções na vizinhança, nem
  repetições que acompanhem a forma da curva sem formar pico.
