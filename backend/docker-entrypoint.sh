#!/bin/sh
# No Docker Swarm a chave da API do laudo chega como segredo (arquivo em
# /run/secrets), não como variável de ambiente. Uma variável já definida tem
# precedência; sem nenhuma das duas, a API sobe e só a geração de laudo falha.
set -e
if [ -z "${ANTHROPIC_API_KEY:-}" ] && [ -r /run/secrets/anthropic_api_key ]; then
    ANTHROPIC_API_KEY="$(cat /run/secrets/anthropic_api_key)"
    export ANTHROPIC_API_KEY
fi
exec "$@"
