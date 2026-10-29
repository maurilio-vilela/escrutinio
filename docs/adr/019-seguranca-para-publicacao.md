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
