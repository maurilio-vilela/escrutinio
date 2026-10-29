# ADR-018 — Análise por zona: a zona como unidade antes da seção

- **Status:** aceita
- **Data:** 2026-10-29
- **Tarefa:** T36

## Contexto

O usuário notou que as coincidências de votos aparecem por zona e pediu que a
plataforma apure primeiro por zona, com relatórios na zona e depois na seção.

Até aqui, as repetições eram testadas valor a valor: cerca de 510 mil testes
(turno × candidato × zona × número de votos). Depois da correção para tantos
testes, um valor só vira alarme se for muito raro. Uma zona com vários valores
repetidos, cada um poucas vezes, ficava invisível.

Antes de decidir, quatro medições na base real:
- **Mesmo total em zonas diferentes:** 84, 105, 81 e 92 pares de zonas, contra
  ~93, 93, 78 e 88 esperados. Está dentro do acaso.
- **Finalistas empatados na mesma zona:** nenhum caso.
- **Resultado idêntico de duas seções da mesma zona:** 26.847 pares. Uma
  simulação ingênua (votos "borrados" em ±5) esperava ~25.200, o que pareceria
  6% de excesso. O viés é conhecido: suavizar uma distribuição com curvatura
  sempre reduz os empates esperados. Extrapolando os pares a distância 1 e 2
  até a distância zero, o esperado correto é ~26.500, e o excesso de 1,3% está
  dentro do ruído (z ≈ 1,9).
- **Valores repetidos em cada zona:** somados, revelam zonas que o teste valor
  a valor não aponta.

## Decisão

Novo módulo `app/stats/zonas.py`, que roda depois de todos os outros. Para
cada zona e turno:

1. **Empates de um finalista.** Pares de seções com o mesmo número de votos
   para o candidato (seções com pelo menos 5 votos).
   - **Esperado:** média dos pares a 1 e a 2 votos de distância, cada um
     corrigido pela curvatura de uma forma gaussiana: R(δ) ≈ R(0)·exp(−δ²/4σ²),
     com σ robusto da zona.
   - **Variância:** ajustada aos dados, log((obs − λ)²) ~ log λ + log N. O
     modelo analítico de Poisson superestimava a variância de 3 a 15 vezes,
     porque o observado e o esperado vêm do mesmo histograma.
   - **Teste:** cauda de uma t de Student ajustada aos escores, como o nulo
     empírico dos deltas (ADR-010). Com menos de 500 testes, normal com
     mediana e MAD, para os próprios alarmes não engrossarem a cauda.
2. **Resultado idêntico.** Pares de seções com os mesmos votos para os dois
   finalistas.
   - **Esperado:** média dos 4 vizinhos no plano (a, b), com a mesma correção,
     usando a covariância robusta da zona. O piso é o esperado gaussiano, para
     zonas quase sem pares vizinhos.
   - **Teste:** cauda binomial negativa com Var = λ + Σμ³ + incerteza do
     esperado. Na base real a calibração é conservadora: dispersão de 0,8 a
     0,95.
3. **Concentração de alarmes.** Seções com alarme de variação ou de biometria
   na zona, contra o total do país × fração de seções da zona. Usa a cauda de
   Poisson e exige pelo menos 2 seções.
4. **Contexto nacional.** Pares de zonas com o mesmo total de um finalista,
   contra os pares a 1 e 2 votos. Usa a cauda de Poisson.

Regras comuns:
- **Correção:** BH a 5% por critério (empates dos dois candidatos juntos;
  resultado idêntico à parte; concentração).
- **Prioridade:** primeiro as zonas com alarmes próprios, depois pelo menor q
  de qualquer teste da zona.
- **Laudo:** começa pelas zonas (contrato 1.5, bloco `zonas`).

## Consequências

- **Base real:**
  - nenhum alarme de empate ou de resultado idêntico;
  - 9 zonas com concentração de alarmes;
  - a zona mais próxima do limite é Angatuba (SP 215): 179 pares contra 104,5
    esperados, com 99 votos em 10 seções, 96 em 9 e 82 em 7 para o mesmo
    candidato no 2º turno. Ela não aparecia no teste valor a valor (q = 0,051).
- **Fixtures:** a nova planta A9 (8 seções que copiam o resultado de outras da
  mesma zona) só é vista pelo teste de resultado idêntico. A1 aparece também
  como empate da zona.
- **Interpretação:** seções de perfil muito parecido (mesmo local, bairros
  homogêneos) empatam mais. O alarme da zona indica onde olhar, não prova
  irregularidade.
