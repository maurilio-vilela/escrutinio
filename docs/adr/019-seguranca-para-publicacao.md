# ADR-019 — Segurança para a publicação

- **Status:** aceita
- **Data:** 2026-10-29
- **Tarefa:** T37

## Contexto

Antes de publicar, uma revisão de segurança independente encontrou 12
problemas. Os principais:
- **Processamento aberto:** um visitante anônimo podia disparar
  processamentos (`POST /jobs`) e trocar a base de produção por dados
  sintéticos.
- **Custo sem limite:** um visitante podia gerar laudos sem limite
  (`POST /laudos`), com custo na chave paga.
- **Chave no git:** a chave da Anthropic estava versionada num backup do
  editor (`.env~`).

O site é público e não tem login.

## Decisão

Produção é `ELEICOES_AMBIENTE=producao`, que o `deploy/stack.yml` já define.

**Rotas de operação**
- **`/jobs`:** não existe em produção, e o proxy do site não o repassa em
  nenhum ambiente. A base é preparada fora do servidor (ADR-017).
- **Documentação da API:** desligada em produção.

**Laudo**
- **Acesso:** em produção só é gerado pelo administrador, com
  `make stack-laudo` (via `docker exec`) ou com o cabeçalho
  `x-admin-token`, que o proxy do site não repassa.
- **Abertura ao público:** `ELEICOES_LAUDO_PUBLICO=true` abre a geração. O
  formulário do site só aparece quando ela está aberta.
- **Limites, em qualquer ambiente:**
  - um laudo por vez;
  - no máximo `ELEICOES_LAUDOS_POR_DIA` (20) a cada 24 h;
  - o mesmo escopo e a mesma execução devolvem o laudo já aprovado na
    conferência.
- **Mensagens de erro:** genéricas para o público; o detalhe fica no log.

**Proxy do site**
- **Rotas:** lista de leitura só com GET. A única escrita é `POST /laudos`,
  com corpo de até 4 KB.
- **Caminhos:** segmentos `.`, `..` e vazios são recusados.
- **Limite por visitante:** 240 pedidos por minuto
  (`PROXY_LIMITE_POR_MINUTO`), pelo `CF-Connecting-IP`.

**Rotas pesadas**
- **Concorrência:** CSV completo, relatório e geração de PDF têm teto e
  respondem 429 quando está cheio.
- **PDF:** gerado uma vez e servido do disco. O WeasyPrint não busca nenhum
  recurso externo nem local, e HTML cru no texto do laudo vira texto.
- **CSV:** sai com `Cache-Control: public, max-age=3600`.

**Mapas**
- Uma UF fora da base não dispara busca no IBGE.

**Cabeçalhos do site**
- CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`,
  `Permissions-Policy` e HSTS (os dois últimos só no build de produção).
- Sem `X-Powered-By`.

**Publicação**
- **Nenhuma porta no `stack.yml`.** Produção usa `stack.tunnel.yml`
  (`cloudflared` na rede interna, token em segredo). A validação local usa
  `stack.porta.yml`.
- **Chave:** lida também do segredo `/run/secrets/anthropic_api_key` pelas
  configurações, inclusive em `docker exec`.

**Segredos no git**
- O `.gitignore` cobre `.env.*` (menos o `.env.example`) e backups `*~`.
- O `.env~` saiu do índice.
- O histórico ainda o contém: a chave deve ser trocada no console da
  Anthropic, e o histórico, limpo antes de qualquer `git push`.

## Consequências

- **Laudos:** o público lê e baixa; quem gera é o responsável.
- **Mais proteção:** rate limiting e regras de WAF na Cloudflare
  complementam o limite do proxy. Ver docs/DEPLOY.md.

## Segunda rodada: auditoria com a skill `security-audit` da Cloudflare

Uma auditoria completa (perfil standard, 37 agentes, só fonte e sandbox, sem
rede) rodou sobre o código já corrigido. Os artefatos estão em
`~/security-audit-skill/eleicoes2026/run-1/`, fora do repositório, e incluem
`REPORT.md`, `findings.json` e `coverage-ledger.json`.

Resultado da auditoria:
- **Confirmados de severidade média (2):**
  - vazamento de descritor de arquivo por exportação CSV;
  - proxy lendo o corpo inteiro antes do limite de 4 KB.
- **Confirmados de severidade baixa (4):**
  - zip do BU reprovado no SHA-512 carregado pela ETL;
  - `/jobs` fora de produção trocando a base servida por fixtures;
  - laudo órfão em "gerando";
  - chave do limite por visitante escolhida pelo cliente.
- **A validar (4):**
  - `POST /laudos` montando o relatório antes dos limites;
  - compose publicando a API em todas as interfaces;
  - renderização no servidor sem o limite do proxy;
  - chave da Anthropic no histórico do git.

Decisões da correção:
- **CSV:** o temporário é criado com `NamedTemporaryFile` (descritor fechado)
  e removido em qualquer erro. Células e cabeçalhos que começam como fórmula
  de planilha ganham `'`.
- **Proxy:**
  - o corpo é lido com contagem de bytes e parado em 4 KB + 1;
  - a identidade do visitante só vem de `CF-Connecting-IP` com
    `PROXY_CONFIA_CLOUDFLARE=1` (definido em `stack.tunnel.yml`) ou de
    `X-Forwarded-For` com `PROXY_CONFIA_XFF=1`;
  - sem salto confiável, não há balde por visitante, só um teto global
    opcional (`PROXY_LIMITE_GLOBAL_POR_MINUTO`);
  - o mapa de contagem tem tamanho máximo.
- **Boletim de Urna:**
  - o SHA-512 é conferido no arquivo parcial, antes do nome final, e um
    arquivo reprovado é apagado;
  - sem SHA-512 publicado, o download falha;
  - um zip com membro descompactado acima de 40 GiB é recusado.
- **Jobs:**
  - um job de fixtures grava na base de fixtures, nunca na servida;
  - com `ELEICOES_ADMIN_TOKEN` configurado, `/jobs` exige o token;
  - a API aceita só os hosts de `hosts_permitidos` (barra DNS rebinding);
  - `ELEICOES_AMBIENTE` aceita só `dev` ou `producao`, e outro valor falha na
    subida.
- **Laudo:**
  - token, laudo existente, limite diário e semáforo vêm antes de montar o
    relatório, e a rota tem teto de 2;
  - o escopo guarda só os campos do nível;
  - uma linha "gerando" com mais de 1 h é ignorada e marcada como erro na
    subida da API;
  - o CLI marca erro quando a geração falha.
- **Agregados das páginas:** resumo, origem dos votos e variação dos
  finalistas são guardados em cache até a base mudar. Os cálculos pesados (e a
  ordenação por métrica) têm teto global de 3 simultâneos.
- **Compose:** as portas são publicadas só em `127.0.0.1`.
- **PDF:** o fetcher segue a interface `URLFetcher` do WeasyPrint 70, porque
  antes um laudo com imagem dava erro 500. Imagens saem e links ficam só com
  `http(s)`/âncora.
- **Outros:**
  - cursor acima de 10 milhões devolve 400;
  - o cache de mapas é gravado de forma atômica e validado;
  - o comentário da exportação Markdown é escapado;
  - a comparação do token é feita em bytes;
  - a UF é validada no `Escopo`;
  - as chamadas da renderização no servidor têm 30 s de tempo máximo;
  - os `.dockerignore` excluem `.env*` e `*~`;
  - um hook do pre-commit barra chaves em texto.

Pendentes que só o responsável resolve:
- trocar a chave da Anthropic, que ainda está no histórico e nas tags
  v1.4.0 a v1.7.0;
- limpar o histórico antes de qualquer `push`;
- criar regras de rate limiting na Cloudflare para todas as rotas do site,
  não só `/api/*`.

## Terceira rodada: segunda auditoria `security-audit` (T38)

Uma nova auditoria completa (perfil standard, 27 agentes, só fonte e sandbox,
sem rede) rodou sobre o código com as correções da segunda rodada. Os
artefatos estão em `~/security-audit-skill/eleicoes2026/run-2/`.

Resultado:
- **Revalidados como resolvidos:** os 6 confirmados da rodada anterior e 2
  das 4 pistas (relatório antes dos limites, compose exposto).
- **Confirmado, severidade média (1):** a própria correção anterior
  (`calculo_limitado`) fazia cada pedido sem vaga esperar até 20 s ocupando
  um worker do threadpool. Com municípios inventados, ~40 pedidos anônimos
  travavam todas as rotas síncronas, inclusive `/health` (5,5 s, acima do
  timeout do healthcheck).
- **A validar (4):**
  - renderização no servidor sem o limite do proxy (custo medido: 0,06 a
    0,4 s por rota sem teto);
  - `POST /laudos` vindo de outro site no modo dev (CSRF/DNS rebinding pelo
    proxy, que transformava um pedido sem content-type em JSON);
  - `make web` escutando em todas as interfaces;
  - chave da Anthropic no histórico do git (depende do responsável).

Decisões da correção:
- **Fila de cálculo:** 3 vagas de cálculo e uma fila de 6 lugares com espera
  de até 10 s; fila cheia responde 503 na hora. Assim no máximo 9 dos 40
  workers ficam presos em agregados. Alternativa descartada: recusar sempre
  que as 3 vagas estiverem ocupadas, porque uma única visita ao comparativo
  já usa 3 cálculos e dois visitantes simultâneos levariam 503.
- **Cache:** a chave só é usada quando o recorte tem seções em `dim_secao`
  (`recorte_existe`, uma consulta barata). Recorte inventado ainda é
  calculado (é barato), mas não ocupa o LRU.
- **Rotas antes sem teto:** passam por `calculo_limitado`; as cacheáveis com
  chave validada, a paginação das repetições nacionais sem cache.
- **Limite nas páginas:** `frontend/proxy.ts` (a convenção do Next 16 que
  substitui o middleware) aplica o limite por visitante às páginas. O
  limitador foi para `lib/limite.ts`, usado pelos dois proxies. Os
  pré-carregamentos de link ficam de fora: não renderizam a página e quem
  forja o cabeçalho recebe só o pré-carregamento.
- **Escrita só do próprio site:** o proxy recusa `POST` com `Sec-Fetch-Site`
  diferente de `same-origin`, `Origin` de outro host, Host fora de
  `PROXY_HOSTS_PERMITIDOS` (padrão: localhost; a stack define o domínio) e
  corpo sem `content-type: application/json`. O proxy não inventa mais o
  content-type, e a checagem estrita do FastAPI volta a valer.
- **Laudo:** recorte inexistente responde 404 antes de qualquer custo.
- **Publicação:** sem o segredo do túnel, `implantar.sh` exige
  `PUBLICACAO=porta` explícito; o modo porta define tetos globais.
- **Histórico:** o `.env~` foi removido de todo o histórico com
  `git filter-repo` (autorizado pelo usuário em 2026-10-29). Branches e tags
  v1.4.0 a v1.7.0 foram reescritas.
- **Pendente do responsável:** trocar a chave da Anthropic (o valor antigo
  ficou exposto no histórico local) e criar uma regra de rate limiting na
  Cloudflare para todas as rotas.
