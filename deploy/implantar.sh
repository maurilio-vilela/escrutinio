#!/usr/bin/env bash
# Implanta o Escrutínio no Docker Swarm deste nó (ver docs/DEPLOY.md).
#
#   ESCRUTINIO_DADOS=/srv/escrutinio/data PUBLICACAO=tunnel deploy/implantar.sh
#   ESCRUTINIO_DADOS=$PWD/data PUBLICACAO=porta WEB_PORT=3050 deploy/implantar.sh
#
# Confere o modo Swarm, a pasta de dados e as imagens; cria o segredo da chave
# do laudo a partir de ANTHROPIC_API_KEY (ambiente ou .env) se ele não existir;
# implanta e espera os serviços ficarem saudáveis.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
STACK="${STACK:-escrutinio}"
SEGREDO="escrutinio_anthropic_api_key"
export TAG="${TAG:-latest}" REGISTRY="${REGISTRY:-}" WEB_PORT="${WEB_PORT:-3000}"
export HOST_UID="${HOST_UID:-$(id -u)}" HOST_GID="${HOST_GID:-$(id -g)}"
export ESCRUTINIO_DADOS="${ESCRUTINIO_DADOS:-$RAIZ/data}"

erro() { echo "erro: $*" >&2; exit 1; }

[ "$(docker info --format '{{.Swarm.LocalNodeState}}')" = "active" ] \
    || erro "este Docker não está em modo Swarm. Rode 'docker swarm init' antes."

case "$ESCRUTINIO_DADOS" in /*) ;; *) erro "ESCRUTINIO_DADOS precisa ser um caminho absoluto." ;; esac
[ -f "$ESCRUTINIO_DADOS/eleicoes2026.duckdb" ] \
    || erro "não há eleicoes2026.duckdb em $ESCRUTINIO_DADOS."
[ -d "$ESCRUTINIO_DADOS/geo" ] || echo "aviso: sem $ESCRUTINIO_DADOS/geo; os mapas serão baixados no primeiro acesso."

if [ -z "$REGISTRY" ]; then
    for img in escrutinio-api escrutinio-web; do
        docker image inspect "$img:$TAG" >/dev/null 2>&1 \
            || erro "imagem $img:$TAG não encontrada. Rode 'make stack-build'."
    done
fi

if ! docker secret inspect "$SEGREDO" >/dev/null 2>&1; then
    chave="${ANTHROPIC_API_KEY:-}"
    if [ -z "$chave" ] && [ -f "$RAIZ/.env" ]; then
        chave="$(sed -n 's/^ANTHROPIC_API_KEY=//p' "$RAIZ/.env" | tail -1)"
    fi
    [ -n "$chave" ] || erro "defina ANTHROPIC_API_KEY (ambiente ou .env) para criar o segredo $SEGREDO."
    printf '%s' "$chave" | docker secret create "$SEGREDO" - >/dev/null
    echo "segredo $SEGREDO criado."
fi

# Como o site chega à internet: tunnel (padrão quando o segredo do túnel existe)
# ou porta (validação local). Porta aberta só quando pedida: um segredo do
# túnel esquecido não pode virar, sem aviso, um site exposto pelo IP.
if [ -z "${PUBLICACAO:-}" ]; then
    docker secret inspect escrutinio_cloudflared_token >/dev/null 2>&1 \
        || erro "sem o segredo escrutinio_cloudflared_token. Crie-o (docs/DEPLOY.md) ou rode com PUBLICACAO=porta para validar localmente."
    PUBLICACAO=tunnel
fi
case "$PUBLICACAO" in
    tunnel)
        docker secret inspect escrutinio_cloudflared_token >/dev/null 2>&1 \
            || erro "crie o segredo escrutinio_cloudflared_token com o token do túnel (docs/DEPLOY.md)."
        extra="$RAIZ/deploy/stack.tunnel.yml" ;;
    porta)
        echo "aviso: site publicado na porta $WEB_PORT de todas as interfaces. Em produção use PUBLICACAO=tunnel."
        extra="$RAIZ/deploy/stack.porta.yml" ;;
    *) erro "PUBLICACAO deve ser tunnel ou porta." ;;
esac

opcoes=(--detach=false --prune)
[ -n "$REGISTRY" ] && opcoes+=(--with-registry-auth)
docker stack deploy "${opcoes[@]}" -c "$RAIZ/deploy/stack.yml" -c "$extra" "$STACK"
docker stack services "$STACK"
