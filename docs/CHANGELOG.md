# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [1.14.0] - 2026-11-01

### Eleitores e população (ADR-021, T41)
- **Nova aba do Mapa, "Eleitores e população":** compara os votantes do 2º
  turno de cada município com a população do IBGE (Censo 2022 e estimativa
  2026).
- **Brasil:** mapa por UF com a quantidade de municípios em que os votantes
  chegaram a 90% ou mais da população; clique numa UF para ver os municípios.
- **UF:** mapa por município, em azul até 90%, âmbar de 90% a 100% e laranja
  acima da população.
- **Tabela completa:** os 351 municípios com 90% ou mais no Brasil, ou todos
  os da UF, com população, eleitores aptos, votantes, razões e votos dos
  finalistas. Download em CSV.
- **Dados:** `make populacao` baixa as tabelas do SIDRA e grava
  `dim_populacao_municipio` e `mart_eleitores_populacao`. O ETL as recarrega
  do cache.
- **Resultado:** 125 municípios com mais votantes que habitantes, 82 entre
  95% e 100% e 144 entre 90% e 95%. A mediana nacional é de 68%.

## [1.13.0] - 2026-10-30

### Prévia para redes sociais (T40)
- **Open Graph e Twitter:** todo link compartilhado mostra título,
  descrição e imagem do Escrutínio (`og:*` e `twitter:card`
  `summary_large_image`), com endereços absolutos em
  `https://escrutiniobrasil.com.br`.
- **Título e descrição por página:** cada página tem descrição própria. O
  laudo leva o nome do lugar ("Laudo · Tocantins"); seção e zona levam o
  número e a UF.
- **Imagem:** `frontend/public/previa.png`, 1200×630, nas cores e fontes do
  site.
- **Endereço canônico:** cada página declara o seu, no domínio principal
  (sem `www`).

## [1.12.0] - 2026-10-30

### Publicação em escrutiniobrasil.com.br (ADR-020, T39)
- **No ar:** o site está publicado em https://escrutiniobrasil.com.br (e
  `www`), pela VPS com Docker Swarm e pelo túnel `escrutinio` da Cloudflare.
- **Isolamento:** stack, rede, pasta (`/srv/escrutinio`) e segredos próprios,
  sem nenhuma porta aberta. Nada do que já rodava na VPS foi alterado.
- **Laudos prontos:** o Brasil e as 27 UFs, todos aprovados na conferência
  dos números. Os laudos anteriores ficaram defasados e foram apagados (há
  backup local). A geração pelo público continua desligada.
- **Código:** repositório privado `maurilio-vilela/escrutinio` no GitHub.

### Corrigido
- **Laudos cortados:**
  - os laudos nacionais passavam de 16 mil tokens e eram gravados cortados no
    meio de uma frase;
  - o limite subiu para 32 mil, com streaming;
  - uma resposta que para no limite vira erro, nunca laudo publicado.
- **Laudo vazio com streaming:** com raciocínio, o texto chega como string
  solta na lista de conteúdo; o extrator agora a lê.
- **DuckDB na VPS:**
  - a CPU da VPS não tem AVX/AVX2, e o DuckDB 2.0 derrubava a API (SIGILL);
  - o projeto fixa `duckdb>=1.5,<2`;
  - a base foi convertida para o formato 1.5 e conferida tabela a tabela,
    sem diferença.

## [1.11.0] - 2026-10-29

### Segurança: segunda auditoria `security-audit` (ADR-019, T38)
- **Cálculos pesados das páginas:** quem não acha vaga entra numa fila curta
  (6 lugares, até 10 s) e, com ela cheia, recebe 503 na hora. Antes, cada
  pedido esperava até 20 s ocupando um worker da API; 40 pedidos com
  municípios inventados travavam todas as rotas, inclusive `/health`.
- **Cache:** só recortes que existem entram no cache; números inventados não
  expulsam mais os resultados úteis.
- **Rotas pesadas sem teto:** `/votos/regioes`, `/mapa/ufs`,
  `/mapa/municipios`, `/repeticoes-nacionais/secoes` e a ficha da zona
  passam pelo mesmo teto e, quando cabe, pelo cache.
- **`/health`** não disputa mais o threadpool com as rotas de dados.
- **Páginas:** limite por visitante também nas páginas (`proxy.ts`, 60 por
  minuto por padrão), não só no `/api/*`.
- **Proxy do site:**
  - `POST /laudos` só do próprio site: recusa outra origem (`Origin`,
    `Sec-Fetch-Site`), Host fora de `PROXY_HOSTS_PERMITIDOS` (DNS
    rebinding) e corpo que não seja JSON declarado;
  - limite com valor inválido no ambiente usa o padrão, em vez de desligar;
  - com a tabela de visitantes cheia, quem chega conta num balde comum.
- **Laudo:** recorte sem seções (UF, município ou zona inexistente) responde
  404 antes de qualquer chamada paga. Linha "gerando" vira órfã só depois de
  90 min (o pior caso legítimo é 1 h).
- **Desenvolvimento:** `make web` escuta só em `127.0.0.1`.
- **Publicação:** `implantar.sh` não cai mais no modo porta sem aviso quando
  falta o segredo do túnel; o modo porta tem teto global por padrão.
- **Outros:** chave da Anthropic não é mais exportada para o ambiente do
  processo; downloads do Boletim de Urna só por https de hosts do TSE; cache
  do IBGE com um temporário por escritor; imagens do Markdown do laudo não
  são renderizadas; `?metrica=constructor` não derruba mais o mapa.

### Corrigido
- Subtítulos (`###`, `####`) do laudo em PDF saíam como texto escapado.

## [1.10.0] - 2026-10-29

### Segurança (ADR-019, T37)
- `/jobs` e a documentação da API não existem em produção. O proxy do site
  só repassa leituras e `POST /laudos`.
- **Laudo em produção:** só o administrador gera (`make stack-laudo`), a não
  ser que `ELEICOES_LAUDO_PUBLICO=true`. Em qualquer ambiente:
  - um laudo por vez;
  - limite diário;
  - reaproveita o laudo aprovado do mesmo escopo e execução;
  - erros genéricos ao público.
- **Proxy:** corpo de até 4 KB, sem `.`/`..` e limite de 240 pedidos por
  minuto por visitante.
- **Rotas pesadas:** CSV, relatório e PDF com teto de concorrência. O PDF é
  gerado uma vez, sem buscar recursos externos e sem HTML cru. O CSV sai com
  cache de uma hora.
- **Mapas:** UF fora da base não busca no IBGE.
- **Cabeçalhos:** CSP, HSTS, `X-Frame-Options`, `nosniff`, `Referrer-Policy`
  e `Permissions-Policy`; sem `X-Powered-By`.
- **Publicação:** a stack não publica porta; produção usa Cloudflare Tunnel
  (`stack.tunnel.yml`).
- **Segredos no git:** o `.env~`, com a chave, saiu do git e o `.gitignore`
  cobre `.env.*` e `*~`.

### Segurança, segunda rodada: auditoria `security-audit` da Cloudflare
- **Exportação CSV:** não vaza mais um descritor de arquivo por pedido (antes
  derrubava as rotas de dados com `/health` verde) e neutraliza fórmulas de
  planilha.
- **Proxy do site:**
  - lê no máximo 4 KB do corpo, mesmo sem `content-length`;
  - só usa o IP do visitante quando a Cloudflare o escreveu
    (`PROXY_CONFIA_CLOUDFLARE`).
- **Boletim de Urna:** o SHA-512 é conferido antes de o zip ganhar o nome
  final; arquivo reprovado é apagado e SHA-512 ausente é erro.
- **Jobs:**
  - um job de fixtures não sobrescreve mais a base servida;
  - `/jobs` exige o token de administrador quando ele está configurado;
  - a API recusa hosts desconhecidos;
  - `ELEICOES_AMBIENTE` só aceita `dev` ou `producao`.
- **Laudo:**
  - os limites são checados antes de montar o relatório;
  - uma linha órfã em "gerando" deixa de bloquear o recorte;
  - o CLI marca erro quando falha.
- **Agregados das páginas:** cache por execução e teto de cálculo
  simultâneo.
- **PDF:** um laudo com imagem não dá mais erro 500; imagens e links
  não-web saem.
- **Compose:** publica só em `127.0.0.1`.
- **Ajustes menores:**
  - cursor gigante devolve 400;
  - o cache de mapas é gravado de forma atômica;
  - teto de tamanho ao descompactar;
  - hook de pre-commit contra chaves.

## [1.9.0] - 2026-10-29

### Adicionado
- Análise por zona (ADR-018, T36). A zona passa a ser a unidade de partida;
  em cada zona e turno:
  - empates de um finalista entre seções;
  - resultado idêntico dos dois finalistas;
  - concentração de alarmes de seção.
  Também o contexto das zonas do Brasil com o mesmo total. Tabelas
  `res_zonas*` e rotas `/zonas/*`.
- Página "Zonas" (primeira do menu) e ficha da zona com todas as seções.
  Cada número mostra quantas seções da zona o repetem, com filtros de
  resultado idêntico, número repetido e alarme. Links da ficha da seção e das
  repetições para a zona; cartão de zonas na visão geral.
- Contrato do relatório 1.5 com o bloco `zonas`. O laudo abre os resultados
  pelo "Panorama por zona".
- Planta A9 nas fixtures: resultados copiados dentro de uma zona.

### Corrigido
- Nomes com espaço duplo apareciam com "undefined" no meio (por exemplo,
  "Maria undefined Isabel").
- p-values subnormais (menores que 10⁻³⁰⁰) quebravam o texto de raridade.
- Versão do pacote passa a acompanhar o changelog (estava em 1.7.0).
- Bloco `zonas` do laudo: o esperado de seções em alarme tem nome próprio
  (`secoes_com_alarme_esperadas_pelo_tamanho`), para não ser lido como
  esperado das repetições. A zona mais próxima do limiar vem pronta
  (`mais_proxima_do_limiar`), em vez de ficar a cargo do texto.

## [1.8.0] - 2026-10-29

### Adicionado
- Publicação em Docker Swarm (ADR-017, T35): `deploy/stack.yml`,
  `deploy/implantar.sh` e os alvos `make stack-build`, `stack-deploy`,
  `stack-ps`, `stack-logs` e `stack-rm`. Guia em `docs/DEPLOY.md`.
- Chave do laudo como segredo do Swarm, lida pelo entrypoint da API.
- `HEALTHCHECK` nas imagens da API e do site.

### Corrigido
- `/verificacoes` devolvia município, zona e seção como decimais (`34134.0`)
  quando havia alarmes de dígitos sem seção.

## [1.7.0] - 2026-10-29

### Adicionado
- Verificações automáticas de cada alarme (ADR-016, T34): boletim de urna ×
  arquivo publicado, voto a voto por candidato; local de votação e locais de
  perfil próprio; aptos (com tolerância e remanejamento no local); agregação
  oficial; boletim ausente; horário e tipo de urna; integridade dos arquivos.
- Página "Verificações", painéis na ficha da seção e no detalhe das
  repetições; rotas `/verificacoes/*`.
- Contrato do relatório 1.4 (`verificacoes` e `integridade`): o laudo diz o
  que já foi conferido e lista nos próximos passos só o que falta.
- Votos por candidato do Boletim de Urna (`raw_bu_votos`).

## [1.6.0] - 2026-10-29

### Adicionado
- Boletim de Urna (opcional, `make download-bu`, SHA-512 conferido): horário
  oficial de abertura e de encerramento, liberação sem biometria e seções
  agregadas (T33).
- Página "Horário e biometria" e rotas `/urnas/*`:
  - efeito do encerramento tardio com comparação na zona e controle pelo 1º
    turno;
  - biometria por turno e UF, seções fora do padrão e associação com o voto;
  - seções extremas e agregação oficial (ADR-015).
- Contrato do relatório 1.3 com a seção `urnas`; o laudo ganhou a subseção
  correspondente.
- Caso A8 (biometria) nas fixtures.

## [1.5.0] - 2026-10-29

### Adicionado
- Laudo em PDF no formato de relatório técnico-científico da ABNT
  (`GET /laudos/{id}/pdf`, botão "Baixar PDF" na página do laudo) (ADR-014,
  T32).
- Citações autor-data e referências NBR 6023 nos laudos.

### Alterado
- O prompt do laudo segue a estrutura de relatório técnico (Resumo em
  parágrafo único, Introdução, Metodologia, Resultados, Considerações
  finais), com tabelas precedidas de título.

## [1.4.0] - 2026-10-29

### Adicionado
- Bloco "Como funciona" (recolhível) nas páginas de Dígitos e de Laudos. Na
  de Dígitos, a contagem de grupos testados e os alarmes vêm da base (T31).

### Alterado
- Laudo com separador de milhar ("499.248") e quedas citadas pelo tamanho
  ("queda de 2.960.239").

### Corrigido
- O verificador de números reprovava a magnitude de valores negativos
  ("queda de 2.960.239" para −2960239) (T31).

## [1.3.0] - 2026-10-29

### Adicionado
- Ordenação por coluna (A–Z e Z–A; números do menor para o maior e
  vice-versa) em todas as tabelas completas.
- No comparativo por seção, a ordenação pelo cabeçalho é feita no servidor e
  vale para o recorte inteiro; a API aceita `ordenar=secao&direcao=desc`.
- Busca de texto nas colunas de texto das tabelas com mais de 8 linhas (T29).

- Explicativo em todos os quadros, tabelas, gráficos e mapas.
- Votos nas tabelas: transferência estimada (votos da fonte e estimados) e
  alarmes de variação (abstenções ou votos por trás de cada taxa, com a
  base).
- `make filtros`: verificação automática de todos os filtros na base servida.
- Nova marca: **Escrutínio**, com logo em SVG e favicon.

### Alterado
- O campo Município carrega ao trocar a UF, sem precisar aplicar o filtro
  antes. Contrato do relatório 1.2 (`votos_fonte`).
- Interface e Markdown do laudo sem menção ao modelo de IA.
- Conteúdo mais largo (100rem) e colunas laterais dos mapas maiores, sem
  rolagem horizontal nas listas. Coluna "Seção" fixa no comparativo com
  todos os candidatos.
- O dashboard não mostra mais instruções de operação (`make`, chave de API,
  `.env`); erros de servidor viram mensagem para o usuário final (T29).

## [1.2.0] - 2026-10-29

### Adicionado
- `GET /votos/variacao-finalistas` e painel "Do 1º para o 2º turno: como cada
  finalista variou" no mapa de votos. Para cada finalista, em quantas UFs ou
  municípios ganhou ou perdeu votos e fatia dos válidos, e em quantos ganhou
  mais votos que o adversário (T28).
- Lista ao lado do mapa de votos com a quantidade de votos junto dos
  percentuais (T28).

## [1.1.0] - 2026-10-29

### Adicionado
- Candidaturas do TSE (`consulta_cand`, opcional): partido, nome de urna e
  coligação em `dim_votavel` e nas respostas (T26).
- `GET /votos/regioes`: votos de cada candidato nos dois turnos por UF ou
  município, com share, vencedor, margem e diferenças (T26).
- Comparativo por seção (`/comparativo/secoes`, `.csv`, `/resumo`): todas as
  seções, 1º e 2º turno e diferença de abstenções, brancos, nulos e de cada
  candidato; totais batem com os oficiais (T26).
- Origem dos votos do 2º turno (`/comparativo/origem-votos`): balanço exato e
  transferência estimada por regressão ecológica, livre e limitada a 0–100%
  (ADR-013) (T26).
- Repetições nacionais: o mesmo número de votos em seções de todo o Brasil,
  por candidato e turno (ADR-012), com rotas próprias e caso A7 nas
  fixtures (T26).
- Contrato do relatório 1.1: `repeticoes_nacionais` e `comparativo_turnos`;
  o laudo ganhou as seções correspondentes (T26).

- Dashboard (T27):
  - `/mapa/votos`: disputa entre os finalistas, votos de um candidato e ganho
    do 1º para o 2º turno, por UF e por município, com os totais do recorte.
  - `/comparativo`: totais, origem dos votos, tabela seção por seção com
    todos os candidatos e exportação CSV.
  - `/repeticoes/nacional`: histograma nacional, alarmes e seções de cada
    valor.
- Cores por partido: azul para o PL e vermelho para o PT. Mais votos dão cor
  mais intensa, igual nos dois temas.

### Corrigido
- Testes liam a `ANTHROPIC_API_KEY` do `.env` local (T26).
- `make e2e`:
  - um `next-server` órfão de execuções anteriores sobrevivia ao fim do teste
    e prendia a porta 3020;
  - agora os serviços rodam em grupo de processos próprio e as portas são
    verificadas antes (T27).

## [1.0.0] - 2026-10-28

Primeira versão completa: ETL, motor estatístico, API, laudo LLM e dashboard,
validados com dados sintéticos (gabarito) e com a base real do TSE de 2026.

### Corrigido
- Nulo empírico dos deltas dependia da ordem das linhas (resultado não
  reprodutível); banco crescia a cada carga (T25).
- Fontes de títulos, números e laudo não eram aplicadas (variáveis de
  `@theme inline`) (T22).
- Validador de grounding interpretava trechos de hashes como notação
  científica (T17).
- Extração do CSV reaproveitava arquivo antigo quando o zip novo tinha o mesmo
  tamanho; agora exige também que o CSV seja mais novo que o zip (T11).

### Adicionado
- T25: medição de desempenho na base nacional (cerca de 2 min, 2 GB) e ETL
  com troca atômica do banco.
- T23: `make e2e` (fixtures → ETL → estatística → API → dashboard em produção)
  e container da API com o usuário do host.
- T22: página de laudos com geração por escopo, leitura em formato de
  documento, verificação de números e JSON de entrada.
- T21: página de variações entre turnos com dispersão, aba de agregações e
  ficha completa da seção.
- T20: malhas do IBGE com correspondência TSE → IBGE completa, mapa
  coroplético por UF e município, páginas de repetições.
- T19: página de dígitos com curvas observada × esperada, filtros na URL e
  lista de grupos.
- T18: base do dashboard (tema, procedência, proxy da API, régua de raridade
  e visão geral) e `docs/DESIGN.md`.
- T17: geração assíncrona de laudos pela API, persistência em SQLite com o
  JSON de entrada, exportação em Markdown e `make laudo`.
- T16: laudo LLM com prompt do Auditor Investigativo Neutro, LangChain +
  Claude Opus 5.5 e validador de grounding com regeneração; ADR-011.
- T15: jobs de download, ETL e estatística disparados pela API, com log e
  status; sempre escrevem no banco servido.
- T14: rotas de consulta (filtros, dígitos, repetições, deltas, agregações,
  ficha de seção, mapa e relatório) com paginação e `docs/API.md`.
- T13: estrutura da API com conexão somente leitura, 503 durante
  processamento, `/meta` completo e `make api-fixtures`.
- T12: runner do motor estatístico, histórico `res_execucoes`, contrato
  `RelatorioAnomalias` por escopo e `make stats`.
- T11: deltas entre turnos com grupo de referência local, z robusto, nulo
  empírico t, regras de salto a partir de zero e lista de agregações.
- T10: repetições exatas por zona com dois modelos locais (beta-binomial e
  vizinhança de valores), contexto nacional e controle de falsas descobertas.
- T09: testes de dígitos por município e UF (Benford 1º e 2º dígitos como
  informação; último dígito com expectativa suave como alerta) e ADR-009.
- T08: utilidades estatísticas testadas, `docs/METODOLOGIA.md` v1 e ADR-008.
- T04: downloader do TSE com cache, novas tentativas, verificação de
  integridade e manifesto com SHA-256; `make download` e `make dados`.
- T07: camadas core e mart no DuckDB (zeros recompostos, cruzamento 1º × 2º
  turno, situação de reconciliação por seção) e relatório de reconciliação.
- T06: carga raw no DuckDB com validação de layout, filtro de Presidente,
  conferência de contagens e registro em `meta_carga`; `make etl`.
- T05: gerador de dados sintéticos no layout do TSE 2026 com 6 anomalias
  plantadas, manifesto de gabarito e `make fixtures`.
- T03: pre-commit com higiene de arquivos, bloqueio de arquivos grandes,
  ruff, mypy, Prettier, ESLint e tsc; alvos `make hooks` e `make check`.
- T02: Dockerfiles da API e do dashboard, `docker-compose.yml` com
  healthcheck e alvos `up`, `down`, `logs`, `ps` no Makefile.
- T01: scaffold do monorepo com back-end FastAPI (`/health`, `/meta`),
  configuração por ambiente, testes, ruff e mypy estrito.
- T01: front-end Next.js 16 com Tailwind 4, Recharts, Vitest, Prettier,
  cliente de API tipado e página inicial de status.
- T01: Makefile, `.env.example`, README, ADR-006 e ADR-007.
- Documento de arquitetura e backlog aprovados (v0.1).
