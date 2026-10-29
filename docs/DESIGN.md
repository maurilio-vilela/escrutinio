# Design do dashboard

## Nome e logo

**Escrutínio.** A palavra designa a apuração dos votos e também o exame
minucioso, que é o que o sistema faz com os boletins por seção. É neutra
quanto a partidos. O subtítulo é "Auditoria das eleições presidenciais 2026".

**Logo** (`frontend/components/logo.tsx`, `frontend/app/icon.svg` para o
favicon e `frontend/public/logo.svg` para uso avulso):

- **A tecla da urna eletrônica:** o quadrado de cantos arredondados, a mesma
  origem das cores do sistema.
- **Três barras:** as contagens de votos por seção.
- **A lupa:** pela lente aparece uma barra no laranja de alarme (`--anomalia`),
  o padrão fora da curva que o escrutínio procura.

O traço usa `currentColor` e a lente usa `--superficie`, então a mesma logo
serve aos dois temas. O favicon troca de cor sozinho com
`prefers-color-scheme`. Não há cor de partido na logo.

## Sem menção à IA

A interface e o Markdown exportado não dizem qual modelo de IA redigiu o
laudo; o registro interno guarda isso, mas não aparece para o leitor.

## Assunto e tarefa da tela

Auditoria estatística dos boletins por seção da eleição presidencial de 2026,
para auditores, jornalistas e analistas. A tarefa de cada tela é mostrar
**onde** estão os padrões raros e **quão raros** são, sem sugerir conclusões.

## Cores (da urna eletrônica)

| Token | Claro | Escuro | Uso |
|---|---|---|---|
| `--anomalia` | `#eb6834` | `#d95926` | Alarmes. Laranja da tecla CORRIGE |
| `--serie-1` | `#2a78d6` | `#3987e5` | Dados observados, links |
| `--conforme` | `#0ca30c` | `#0ca30c` | Conformidade. Verde da tecla CONFIRMA |
| `--aviso` | `#fab219` | `#fab219` | Faixa de dados sintéticos |
| `--plano` / `--superficie` | `#eef1f1` / `#fbfcfc` | `#0e1418` / `#141b20` | Fundo e painéis |
| `--tinta` / `-2` / `-3` | `#14212b` / `#4a5862` / `#6f7c84` | `#e6ecee` / `#b4c0c5` / `#85929a` | Texto |

### Partidos (mapa de votos e comparativo)

A pedido do usuário, as telas de votos usam as cores dos partidos: **azul para
o PL** (`--part-pl` `#0b4fc0`), **vermelho para o PT** (`--part-pt` `#d0121e`)
e ardósia para os demais. Cada partido tem uma rampa de 4 passos
(`--rampa-<partido>-1..4`) em que **mais votos = cor mais escura e intensa**,
com os mesmos valores nos dois temas, para que a leitura não se inverta no
escuro. A classe 0 (sem ganho, share muito baixo) é o neutro `--seq-0`.

- **Validação:** ΔE de daltonismo de 25,4 entre o azul e o vermelho.
- **Convivência com o laranja de alarme:** o vermelho fica perto dele, mas as
  telas de votos não exibem alarmes, então os dois nunca aparecem juntos.
- **Rampa sequencial (`--seq-1..4`):** também usa os mesmos valores nos dois
  temas.

As cores de dados foram validadas com o validador de paleta (ΔE de
daltonismo 24,7 no claro e 26,8 no escuro; contraste ≥ 3:1 nas superfícies do
projeto). O tema escuro tem passos próprios, não é uma inversão.

## Tipografia

- **Archivo condensado** (largura 78%) para títulos.
- **IBM Plex Sans** no corpo; **IBM Plex Mono** com algarismos tabulares nos números.
- **Source Serif 4** no texto dos laudos, que é lido como documento.

## Assinatura: régua de raridade

Escala logarítmica de "comum" a "1 em 1 trilhão", com uma faixa por módulo.
Cada alarme é uma marca navegável (mouse e teclado) com dica. A mesma régua,
compacta, aparece nas páginas de detalhe, para que raridades de módulos
diferentes sejam comparáveis no mesmo eixo.

## Estrutura

- Trilho de navegação à esquerda (no celular, abas roláveis no topo).
- Faixa de procedência no topo: fonte, arquivo e hash, número de seções e a
  execução estatística exibida, como o cabeçalho de um boletim de urna.
- Faixa amarela fixa quando os dados são sintéticos.
- Filtros na URL: toda análise filtrada é um link compartilhável.

## Ordenação e busca nas tabelas

- **Ordenação por coluna em todas as tabelas completas.** O clique no ↕ do
  cabeçalho alterna A–Z, Z–A e a ordem original. Nas colunas numéricas, a
  ordem vai do menor para o maior e vice-versa, pelo valor em destaque da
  célula (`data-filtro`): a diferença em "42 → 50 / +8", o percentual na
  disputa. O texto segue ordem natural em português, com "seção 2" antes de
  "seção 10".
- **Tabelas paginadas não ordenam no navegador.** Ordenar só a página
  carregada daria um "maior valor" falso. No comparativo por seção, o
  cabeçalho ordena no servidor e vale para o recorte inteiro. Nas tabelas de
  alarmes (dígitos, repetições, variações), a ordem é a de raridade, vinda da
  API.
- **Busca de texto só onde cabe:** nas colunas de texto (UF, município,
  candidato, seção, situação) de tabelas com mais de 8 linhas. Colunas
  numéricas não têm caixa de busca.
- **Linhas do servidor intactas:** as linhas renderizadas pelo servidor
  nunca são movidas. Ao ordenar, um `<tbody>` com cópias ordenadas substitui
  o original, que fica escondido.

A ordenação e a busca só mudam a ordem e a visibilidade das linhas; não
calculam nada (regra de ouro).

## Largura

O conteúdo vai até 100rem (1600 px). As colunas laterais dos mapas têm 30rem
(votos) e 26rem (alarmes), para que as listas caibam sem rolagem horizontal.
A única tabela que ainda rola é o comparativo por seção com "Todos os
candidatos" (15 candidatos), e nela a coluna "Seção" fica fixa à esquerda.

## Mensagens para o usuário final

O dashboard não exibe instruções de operação: comandos `make`, chaves de API
e `.env`. Erros de servidor (5xx) e de dados ainda não processados (409)
viram "Não foi possível carregar os dados agora"; o detalhe técnico continua
na resposta da API e no console. Validações úteis (422, como "Informe a UF")
continuam visíveis.

## Acessibilidade

Foco visível, `prefers-reduced-motion` respeitado, identidade nunca só por cor
(rótulos e ícones junto dos alarmes), tabelas como alternativa aos gráficos e
layout testado em 390 px de largura.
