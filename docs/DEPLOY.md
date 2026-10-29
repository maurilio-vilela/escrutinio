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
- `eleicoes2026.duckdb`: 632 MB;
- `geo/`: 6 MB;
- imagens: 2,05 GB (API) + 330 MB (site).

## Validar localmente

```bash
docker swarm init --advertise-addr 127.0.0.1    # uma vez; desfaz com: docker swarm leave --force
make stack-build                                # imagens escrutinio-api e escrutinio-web
make stack-deploy WEB_PORT=3050                 # usa ./data e cria o segredo a partir do .env
make stack-ps                                   # serviços 1/1 e containers "healthy"
make filtros API_PORT=3050/api WEB_PORT=3050    # todos os filtros, via proxy do site
make stack-rm                                   # remove a stack (dados e segredo ficam)
```

Sem `ESCRUTINIO_DADOS`, a stack usa a pasta `data/` do projeto.

## No servidor (VPS com Swarm)

1. **Código e imagens.** Num nó só, a VPS pode gerar as próprias imagens:
   `git clone` e `make stack-build TAG=1.8.0`. Com mais de um nó, publique as
   imagens num registro e use `REGISTRY=ghcr.io/<conta>/`.
2. **Dados.** Copie só o necessário, gerado na máquina local:
   ```bash
   rsync -av --progress data/eleicoes2026.duckdb data/geo data/laudos.sqlite3 \
       usuario@vps:/srv/escrutinio/data/
   ```
   A pasta deve pertencer ao usuário `HOST_UID:HOST_GID` (padrão
   1000:1000), que é quem grava os laudos e o cache de mapas.
3. **Segredo da chave do laudo.** Crie uma vez, sem deixar a chave no
   histórico do shell:
   ```bash
   read -rs CHAVE && printf '%s' "$CHAVE" | docker secret create escrutinio_anthropic_api_key -
   ```
4. **Implantar:**
   ```bash
   make stack-deploy ESCRUTINIO_DADOS=/srv/escrutinio/data WEB_PORT=3000 TAG=1.8.0
   ```
   O comando espera os serviços ficarem saudáveis. Se a versão nova falhar,
   o Swarm volta à anterior.

## Atualizar

- **Código:** gere a nova `TAG` e rode `make stack-deploy` com ela.
  - O site troca sem queda.
  - A API fica ~12 s fora (ADR-017).
- **Dados:**
  1. Gere a base localmente (`make dados`).
  2. Copie o `.duckdb` para um nome temporário na VPS.
  3. Troque o arquivo com `mv`, que é atômico.

  A API abre a base a cada requisição, então não precisa reiniciar.

## Na frente do site

A stack publica HTTP simples na `WEB_PORT`. HTTPS e domínio ficam na frente
dela, com duas opções:
- a Cloudflare, com proxy ou Cloudflare Tunnel;
- o proxy reverso que a VPS já usar (Traefik, Nginx), ligado à rede da stack.

A escolha fica para o momento da publicação.

## Pendente antes de publicar

**Geração de laudos aberta ao público.** Hoje qualquer visitante pode pedir
um laudo, e cada laudo consome crédito da chave. Decidir entre limitar por
visitante ou deixar a geração só para o responsável.
