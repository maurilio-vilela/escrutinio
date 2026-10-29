# Dados sintéticos (fixtures)

Gerados por `make fixtures` em `data/fixtures/2026/` (não versionado).
Reprodutíveis pela semente (`--seed`, padrão 2026).

## Para que servem

- Desenvolver e testar ETL, motor estatístico, API e dashboard sem o download
  real de ~475 MB.
- Servir de **gabarito**: cada anomalia plantada deve ser encontrada pelo
  motor estatístico, e o caso benigno de agregação **não** deve ser apontado
  como anomalia.

## O que é gerado

| Arquivo | Conteúdo |
|---|---|
| `votacao_secao_2026_BR.zip` | Layout idêntico ao do TSE; Presidente, 2 turnos; linhas com zero votos omitidas; 50 linhas de Governador para testar o filtro de cargo |
| `detalhe_votacao_secao_2026.zip` | Membro `detalhe_votacao_secao_2026_BR.csv` com as 37 colunas de 2026 |
| `manifesto_fixtures.json` | Semente, candidatos, finalistas e a lista de anomalias com as seções envolvidas |

Geografia: 37 municípios reais de RR e AC, com **códigos TSE fictícios**
(90010+ em RR e 91010+ em AC) e 6.270 seções. Candidatos fictícios
(números 10 a 60, nomes terminados em "SINTETICO"). A descrição da eleição
traz "(SINTETICO)".

## Modelo gerador

- Aptos por seção ~ Normal(330, 70) truncada em [60, 480].
- Taxa de comparecimento da zona ~ Normal(0,80; 0,04); da seção ~ Beta em torno
  da zona; comparecimento ~ Binomial.
- Preferências: Dirichlet hierárquico nacional → zona (concentração 60) →
  seção (concentração 400). Isso gera a sobredispersão que existe nos dados
  reais e que um modelo binomial simples não captura.
- 2º turno: votos dos eliminados migram para os finalistas com taxa de
  transferência própria de cada zona, mais ruído por seção.

## Anomalias plantadas (gabarito)

| ID | Tipo | Onde | O que foi feito | Resultado esperado |
|---|---|---|---|---|
| A1 | Repetição | RR, Mucajaí, zona 6 | 15 seções com exatamente 114 votos para o candidato 20 no 1º turno | Cluster no topo do ranking de repetições |
| A2 | Repetição | AC, Rio Branco, zona 9 | 8 seções com exatamente 45 votos para o candidato 30 (minoritário, média de 22 votos na zona) | Cluster detectado |
| A3 | Delta de abstenção | AC, Feijó | As 6 seções de maior abstenção no 1º turno (~21%) com abstenção caindo para ~1% no 2º | Deltas anômalos de abstenção |
| A4 | Salto a partir de zero | RR, Rorainópolis | 2 seções com 0 votos no 1º turno e votação normal no 2º, mesmos aptos | Classificadas como `salto_zero` |
| A5 | Agregação (benigna) | RR, Boa Vista, zona 1 | 4 pares: a seção agregada some no 2º turno e a hospedeira soma aptos e votos | Classificadas como `provavel_agregacao`, **não** como anomalia |
| A6 | Benford 2º dígito | RR, Cantá | Votos do candidato 10 arredondados para múltiplos de 5 | Município reprovado no teste do 2º dígito |
| A8 | Biometria | RR, zona 7 | 5 seções com 40% dos eleitores liberados sem biometria no 2º turno (normal ~5%); nenhum voto alterado | São as únicas seções fora do padrão. Os encerramentos atrasados por sorteio, sem efeito no voto, não geram diferença detectável |
| A7 | Repetição nacional | todas as UFs, até 4 seções por zona | 72 seções de 18 zonas com exatamente 128 votos para o candidato 20 no 2º turno (compensado nos nulos) | Único alarme das repetições nacionais; nenhum alarme por zona |
| A9 | Resultado idêntico | AC, zona 8 | No 2º turno, 8 seções recebem os votos dos dois finalistas de outra seção parecida da mesma zona (diferença de até 6 votos em cada), compensados nos nulos | Só o teste de resultado idêntico da zona aponta; nenhum alarme valor a valor |

### Efeitos colaterais esperados

- **A6** arredonda votos em Cantá e cria empates: a zona 4 de RR aparece também nos testes de empate e de resultado idêntico da análise por zona.
- **A1** aparece também como empate da zona 6 de RR (análise por zona).
- **A1** também aparece no teste do último dígito de Mucajaí (excesso do dígito 4).
- **A6** arredonda votos para múltiplos de 5 em Cantá. Isso cria picos em valores
  redondos (60, 75, 85, 110) que o módulo de repetições aponta corretamente na
  zona 4 de RR.

### Histórico

A versão inicial do A2 usava 10 seções com 37 votos. Esse valor ocorre ~5 vezes
por acaso na zona, e o caso não se distinguia do acaso após a correção para
múltiplos testes. Foi substituído por 8 seções com 45 votos, e a limitação
ficou registrada na metodologia.

A versão inicial do A3 usava 6 seções quaisquer de Feijó, com quedas de 7 a 18
pontos de abstenção. Sob o nulo empírico (caudas pesadas) e a correção para
múltiplos testes, essas quedas ficavam no limite de detecção. O A3 passou a usar
as seções de maior abstenção no 1º turno, com quedas de ~20 pontos.
