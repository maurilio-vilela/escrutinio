# ADR-013 — Origem dos votos do 2º turno: balanço exato e regressão ecológica

- **Status:** aceita
- **Data:** 2026-10-29
- **Tarefa:** T26

## Contexto

O usuário quer saber de onde vieram os votos acrescidos a cada candidato no
2º turno: dos demais candidatos, da abstenção, dos brancos ou dos nulos. O
voto é secreto e os dados são agregados por seção. Por isso a divisão por
candidato não pode ser contada, apenas estimada.

## Decisão

São duas camadas, cada uma com o seu grau de certeza.

1. **Balanço exato, por seção e somado no escopo.** Vale a identidade
   `ganho dos finalistas = votos dos demais candidatos no 1º turno
   + queda das abstenções + queda dos brancos + queda dos nulos
   + variação de aptos + resíduo`.
   Todas as seções entram, e o lado ausente de uma seção que só existe em um
   turno conta como 0. Assim as somas batem exatamente com os totais
   oficiais. Nas 499.248 seções da base real, o resíduo é zero.
2. **Divisão por candidato, estimada.** Usa a regressão ecológica de Goodman,
   sem intercepto: `Δvotos do finalista = Σ taxa_f × fonte_f`, só nas seções
   regulares presentes nos dois turnos.
   - As fontes são os demais candidatos, o comparecimento líquido (queda da
     abstenção mais variação de aptos), a queda dos brancos e a queda dos
     nulos.
   - Os erros-padrão são robustos (HC1), com intervalo de 95%.
   - Pela identidade, as taxas dos finalistas somam 100% em cada fonte.

3. **Estimativa limitada.** Repete a divisão por candidato com cada taxa
   limitada a 0–100% (mínimos quadrados com limites, BVLS). Com dois finalistas
   e resíduo zero, as taxas limitadas também somam 100% por fonte. Ela é
   mostrada ao lado da livre, nunca no lugar dela.

## Resultado na base real de 2026 (Brasil)

O ganho conjunto dos finalistas foi de 14.098.232 votos:

| Fonte | Votos |
|---|---:|
| Demais candidatos do 1º turno | 9.321.993 |
| Queda das abstenções | 2.960.239 |
| Queda dos nulos | 945.698 |
| Queda dos brancos | 870.302 |
| Variação de aptos e resíduo | 0 |

- **Demais candidatos e comparecimento:** as estimativas livres são plausíveis.
  Lula ficou com cerca de 66% dos votos dos demais candidatos e Flávio
  Bolsonaro com cerca de 34%.
- **Brancos e nulos:** as estimativas livres saem fora de 0–100% (falácia
  ecológica) e são marcadas como inconclusivas. A estimativa limitada atribui
  essas duas fontes a Lula.

## Consequências

- O relatório e o laudo deixam claro o que é contagem e o que é estimativa.
- Uma taxa fora de 0–100% (folga de 5 pontos) é marcada como não plausível.
  Nesse caso o laudo chama a estimativa daquela fonte de inconclusiva no
  escopo.
- Abaixo de 30 seções comparáveis não há estimativa por candidato, só o
  balanço.
- A hipótese de taxa constante entre seções (falácia ecológica) está escrita
  nas ressalvas do relatório e na metodologia.
