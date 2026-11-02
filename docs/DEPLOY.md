# Publicação em Docker Swarm

O Escrutínio roda como uma stack do Docker Swarm, com dois serviços:
- **`web`:** o site Next.js, publicado na porta `WEB_PORT`;
- **`api`:** FastAPI + DuckDB, só na rede interna.

A base é gerada fora do servidor. O servidor só lê o arquivo pronto (ADR-017).

## Recursos

| Serviço | Memória em uso normal | Pico medido | Limite na stack |
|---|---|---|---|
| api | ~200 MiB | ~920 MiB (CSV do Brasil inteiro) | 2 GiB |
| web | ~70 MiB | ~95 MiB | 512 MiB |

Disco no servidor:
- `eleicoes2026.duckdb`: 536 MB (formato DuckDB 1.5);
- `geo/`: 6 MB;
- imagens: 2,05 GB (API) + 330 MB (site).

## Validar localmente

```bash
docker swarm init --advertise-addr 127.0.0.1    # uma vez; desfaz com: docker swarm leave --force
make stack-build                                # imagens escrutinio-api e escrutinio-web
make stack-deploy PUBLICACAO=porta WEB_PORT=3050   # usa ./data e cria o segredo a partir do .env
make stack-ps                                   # serviços 1/1 e containers "healthy"
make filtros API_PORT=3050/api WEB_PORT=3050    # todos os filtros, via proxy do site
make stack-rm                                   # remove a stack (dados e segredo ficam)
```

Sem `ESCRUTINIO_DADOS`, a stack usa a pasta `data/` do projeto.

## No servidor (VPS com Swarm)

Em produção desde 30/10/2026, numa VPS compartilhada com outros sistemas
(ADR-020). Tudo do Escrutínio fica isolado lá:
- **Stack:** `escrutinio`;
- **Arquivos:** `/srv/escrutinio/data` e `/srv/escrutinio/app` (só `deploy/` e
  `Makefile`);
- **Segredos:** `escrutinio_*`;
- **Portas:** nenhuma.

A CPU da VPS não tem AVX/AVX2, por isso o DuckDB fica na linha 1.5.

1. **Imagens.** São geradas na máquina local e levadas por SSH, sem
   registro:
   ```bash
   make stack-build TAG=1.12.0
   docker save escrutinio-api:1.12.0 escrutinio-web:1.12.0 | gzip -1 | ssh dialogix-vps 'gunzip | docker load'
   ```
2. **Dados.** Copie a base, os mapas e os laudos gerados localmente. A
   pasta pertence a 1000:1000 (`HOST_UID:HOST_GID`).
   ```bash
   rsync -a data/eleicoes2026.duckdb data/geo data/laudos.sqlite3 data/reports dialogix-vps:/srv/escrutinio/data/
   rsync -a deploy Makefile dialogix-vps:/srv/escrutinio/app/
   ```
3. **Segredos.** Crie uma vez, mandando os valores pelo SSH sem mostrá-los:
   ```bash
   sed -n 's/^ANTHROPIC_API_KEY=//p' .env | tr -d '\n' | ssh dialogix-vps 'docker secret create escrutinio_anthropic_api_key -'
   tr -d '\n' < ~/.escrutinio-tunnel-token | ssh dialogix-vps 'docker secret create escrutinio_cloudflared_token -'
   ```
4. **Cloudflare Tunnel.** O túnel `escrutinio` é gerenciado pela linha de
   comando, com o certificado da zona (`~/.cloudflared/cert.escrutinio.pem`):
   ```bash
   export TUNNEL_ORIGIN_CERT=~/.cloudflared/cert.escrutinio.pem
   cloudflared tunnel create escrutinio
   cloudflared tunnel route dns escrutinio escrutiniobrasil.com.br
   cloudflared tunnel route dns escrutinio www.escrutiniobrasil.com.br
   cloudflared tunnel token escrutinio > ~/.escrutinio-tunnel-token
   ```
   O contêiner `cloudflared` da stack entrega todo hostname do túnel a
   `http://web:3000`.
5. **Implantar** na VPS:
   ```bash
   cd /srv/escrutinio/app
   ESCRUTINIO_DADOS=/srv/escrutinio/data TAG=1.12.0 HOST_UID=1000 HOST_GID=1000 \
       PUBLICACAO=tunnel bash deploy/implantar.sh
   ```
   Com a mesma `TAG` e uma imagem nova, force a troca:
   `docker service update --force --image escrutinio-api:1.12.0 escrutinio_api`.

## Atualizar

- **Código:** gere a nova `TAG` e rode `make stack-deploy` com ela.
  - O site troca sem queda.
  - A API fica ~12 s fora (ADR-017).
- **Dados:**
  1. Gere a base localmente (`make dados`; na primeira vez, `make populacao`
     para baixar a população do IBGE).
  2. Copie o `.duckdb` para um nome temporário na VPS.
  3. Troque o arquivo com `mv`, que é atômico.

  A API abre a base a cada requisição, então não precisa reiniciar.

## Na frente do site

A Cloudflare fica na frente, pelo túnel `escrutinio` (proxy, HTTPS e cache).
O Traefik e o `cloudflared` do sistema, que já existiam na VPS, não são
usados nem alterados.

Rate limiting na Cloudflare (regra "Escrutinio - limite por IP em todas as
rotas"): 120 pedidos por IP a cada 10 s nos dois hostnames, com bloqueio de
10 s. Esse teto vem antes do limite por visitante do proxy do site.

Ao ativar o proxy, a Cloudflare injeta o script de Web Analytics
(`static.cloudflareinsights.com`). O CSP do site o bloqueia: um erro no
console, sem efeito no site. Para usar o Web Analytics, libere esse host no CSP
ou desligue a injeção automática no painel.

## Segurança em produção (ADR-019)

- **Rotas de operação:** sem `/jobs` e sem documentação da API.
- **Laudo:** só o administrador gera.
  ```bash
  make stack-laudo                              # laudo do Brasil
  make stack-laudo ARGS="--nivel uf --uf SP"    # laudo de uma UF
  ```
- **Abrir a geração ao público:** defina `ELEICOES_LAUDO_PUBLICO=true` no
  serviço `api`. Continua valendo um laudo por vez e no máximo 20 por dia.
- **Limite por visitante no proxy:** o `stack.tunnel.yml` define
  `PROXY_CONFIA_CLOUDFLARE=1`, então o IP vem da Cloudflare. No modo porta não
  há identidade confiável; dá para usar um teto global com
  `PROXY_LIMITE_GLOBAL_POR_MINUTO` ou pôr um proxy que reescreva
  `X-Forwarded-For` e definir `PROXY_CONFIA_XFF=1`.
- **Limite nas páginas:** o `frontend/proxy.ts` limita as páginas por
  visitante (`PROXY_LIMITE_PAGINAS_POR_MINUTO`, padrão 60). Sem identidade
  confiável vale `PROXY_LIMITE_GLOBAL_PAGINAS_POR_MINUTO`; o
  `stack.porta.yml` define 600 páginas e 1200 pedidos de API por minuto.
- **Laudo pelo site:** o proxy só aceita o `POST` do próprio site e de um
  Host de `PROXY_HOSTS_PERMITIDOS`. O `stack.yml` já inclui
  `escrutiniobrasil.com.br`; para outro domínio, defina a variável antes do
  `make stack-deploy`.
- **Modo de publicação:** sem o segredo do túnel, o `implantar.sh` só
  publica a porta com `PUBLICACAO=porta` explícito.
- **Na Cloudflare:**
  - regra de rate limiting para **todas** as rotas do site, por exemplo 300
    pedidos por minuto por IP. As páginas também consultam a API, sem passar
    pelo limite do `/api/*`;
  - modo "Always Use HTTPS".
- **Chave da Anthropic:** se ela já esteve num arquivo versionado, troque-a
  no console e recrie o segredo:
  ```bash
  docker secret rm escrutinio_anthropic_api_key   # com a stack removida
  ```
  Depois rode `make stack-deploy` de novo.
- **Histórico do git:** o `.env~` já foi removido de todo o histórico
  (2026-10-29). Antes do primeiro `git push`, confira que nenhum clone ou
  cópia antiga do repositório é usado como origem.
