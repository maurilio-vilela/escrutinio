#!/bin/sh
# No Docker Swarm a chave da API do laudo chega como segredo (arquivo em
# /run/secrets). A própria API lê esse arquivo (app/core/config.py), então a
# chave não é exportada para o ambiente do processo nem de filhos dele.
set -e
exec "$@"
