# ADR-015 — Boletim de Urna: horário de encerramento e biometria com comparação local

- **Status:** aceita
- **Data:** 2026-10-29
- **Tarefa:** T33

## Contexto

Um relatório externo, divulgado no X, sustenta duas teses:
1. as seções que fecharam depois das 17h no 2º turno de 2026 votaram
   diferente;
2. 8,6 milhões de eleitores liberados sem biometria, "quase o dobro da
   margem", comprometem o resultado.

**Prorrogação.** Por decisão do STF em 25/10/2026, as seções ainda abertas
puderam funcionar até as 19h de Brasília.

**Dados.** Os campos usados pelo relatório (`DT_ENCERRAMENTO` e
`QT_ELEI_BIOM_SEM_HABILITACAO`) estão no Boletim de Urna (BU na Web).
- **Volume:** 56 arquivos, cerca de 5,2 GB compactados.
- **Acesso:** não há API de consulta desses campos.

## Decisão

1. **Carga.** O BU dos dois turnos é baixado com conferência do SHA-512
   publicado pelo TSE (`make download-bu`).
   - Cada zip é filtrado no DuckDB: só Presidente, uma linha por seção.
   - O temporário é apagado em seguida.
2. **Horário oficial.** O BU registra a hora local da urna.
   - O fuso de cada município é deduzido dos próprios dados: as urnas abrem
     às 8h de Brasília.
   - Resultado na base real: 33 municípios com 2 h (AC e oeste do AM), 339
     com 1 h e Fernando de Noronha com −1 h. No exterior vale o horário
     local.
3. **Efeito do encerramento tardio** (depois das 17h15 no 2º turno).
   - Cada seção tardia é comparada com a mediana das seções que fecharam no
     horário **na mesma zona** (senão no município, com pelo menos 10
     controles).
   - A comparação se separa em duas partes: a diferença que **já existia no
     1º turno** nas mesmas seções e a **mudança do 1º para o 2º turno**
     (diferença em diferenças).
   - A estimativa é ponderada e tem erro-padrão agrupado por grupo.
   - A comparação simples (contra o país) é mostrada só como referência.
4. **Biometria.**
   - Totais por turno e UF.
   - Seções fora do padrão: z robusto contra a zona (senão município, senão
     UF), nulo empírico t e FDR de 5%.
   - Associação com o voto dentro da zona: efeitos fixos de zona, erro
     agrupado e correlação simples para comparação.
5. **Seções extremas.** Seções com 90% e 100% dos válidos, e quantas já eram
   fortes no 1º turno.
6. **Agregação oficial.** A lista `DS_SECOES_AGREGADAS` do BU.

Alternativas descartadas:
- **Comparação simples, como no relatório.** As filas longas se concentram em
  certas regiões, então a diferença entre seções tardias e o resto reflete a
  geografia. Na base real, a diferença simples de +3,0 pontos para o PT nas
  seções tardias **já existia no 1º turno** e some quando a comparação é
  feita dentro da zona (+0,07; IC −0,83 a +0,96).
- **Contar a liberação sem biometria contra a margem.** O campo não indica
  voto irregular nem em quem a pessoa votou.

## Resultados na base real (2º turno)

- **Seções tardias:** 8.844.
- **Mudança na fatia do PT do 1º para o 2º turno, na zona:** −0,00 ponto (IC
  −0,14 a +0,14), sem diferença detectável. O PL também não tem diferença
  detectável.
- **Comparecimento:** a mudança foi de +0,22 ponto (IC +0,11 a +0,33),
  diferença detectável, coerente com a prorrogação ter permitido votar a
  quem estava na fila.
- **Alarmes de variação:** 1 em 8.845 seções tardias, contra 104 em 489.052
  das demais.
- **Biometria:** 8.632.488 eleitores (6,73%) no 2º turno, contra 8.342.249
  (6,66%) no 1º. A associação da mudança da taxa com a mudança da fatia do
  PT é de −0,06 ponto por +10 pontos de taxa: mínima e de sinal contrário ao
  da tese. Há 99 seções fora do padrão, muitas já com taxa alta no 1º turno.
- **Seções extremas:** das 6.899 seções com 90% ou mais para o PT, 6.875 já
  davam 80% ou mais a ele no 1º turno. Para o PL, 381 de 384.
- **Agregação oficial:** 17.931 seções agregadas em cada turno, que não
  aparecem como seções próprias nos arquivos de votação.

## Consequências

- **Laudo:** o contrato passou à versão 1.3, com a seção `urnas`, e o laudo
  ganhou a subseção "Horário de encerramento e biometria".
- **Limites:**
  - o BU não tem a hora de cada voto;
  - a estimativa de 15,9 milhões sem biometria, a partir dos registros das
    urnas, inclui quem não tem biometria cadastrada e não pode ser conferida
    só com o BU.
