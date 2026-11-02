# ADR-021 — Eleitores e votantes comparados à população do IBGE

- **Status:** aceita
- **Data:** 2026-11-01
- **Tarefa:** T41

## Contexto

Circulou a dúvida sobre municípios em que o número de votantes do 2º turno
chega perto da população, ou passa dela. Dois exemplos citados foram Catolândia
e Saubara, na Bahia.

A base do TSE não tem população. Sem ela, não dá para responder nem mostrar
onde isso acontece.

## Decisão

**Fonte**
- IBGE/SIDRA, guardado em `data/raw/ibge/`:
  - Censo 2022, população residente (tabela 4709);
  - estimativa da população em 1º de julho de 2026 (tabela 6579), a mais
    próxima da eleição.
- `make populacao` baixa as duas tabelas e grava a comparação.
- Os hashes dos arquivos ficam em `dim_populacao_municipio.fonte`.
- `make etl` recarrega a partir do cache, sem rede.

**Correspondência**
- O código do TSE é casado ao do IBGE pelo nome, como no mapa (ADR-011),
  com `FonteGeo.correspondencia`.
- Os 5.571 municípios casaram.
- Boa Esperança do Norte (MT) não existia no Censo e usa só a estimativa.

**Tabelas**
- **`dim_populacao_municipio`:** população por município, com o código do
  TSE.
- **`mart_eleitores_populacao`:**
  - aptos e votantes de cada turno, e válidos;
  - população das duas bases;
  - razões votantes ÷ Censo, votantes ÷ estimativa e aptos ÷ estimativa.
- **`classe`:** calculada pela maior das duas razões.
  - `acima`: mais de 100%;
  - `proximo`: de 95% a 100%;
  - `parecido`: de 90% a 95%;
  - `abaixo`: o restante.

**Critério de destaque: 90%**
- A mediana nacional é de 68% (Censo).
- Num município em que todos os eleitores moram, os votantes ficam abaixo de
  cerca de 65% da população: menores de 16 anos não votam e parte dos
  eleitores se abstém.
- Usar a maior das duas bases evita que uma estimativa subestimada esconda
  um caso.

**Natureza**
- É descritivo, não gera alarme estatístico.
- O texto da página diz o que a comparação permite concluir:
  - parte dos eleitores tem domicílio eleitoral sem morar no município;
  - a Lei 9.504/97, art. 92, prevê revisão do eleitorado acima de 80% da
    população.
- E o que ela não permite: saber quem são esses eleitores, o que exige o
  cadastro do TRE.

**Interface**
- **Onde:** terceira aba do Mapa, "Eleitores e população"
  (`/mapa/populacao`).
- **Brasil:** cada UF tem a cor da quantidade de municípios com 90% ou mais.
- **UF:** cada município tem a cor da razão.
  - azul até 90% (faixas comuns);
  - âmbar de 90% a 100%;
  - laranja acima de 100%.
- O azul mais escuro sumia no tema escuro, por isso as duas faixas de
  interesse usam as cores de status, visíveis nos dois temas.
- **Tabela completa:** votos dos finalistas com percentual dos válidos.
- **CSV:** `/populacao/municipios.csv`.

## Consequências

- **Rota nova:** `/populacao` entrou na lista de leitura do proxy.
- **Atualizar a população:** apague `data/raw/ibge/` e rode
  `make populacao`.
- **Cobertura:** a comparação vale para os municípios do Brasil. O exterior
  fica de fora.
