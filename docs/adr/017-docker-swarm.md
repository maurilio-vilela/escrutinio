# ADR-017 — Publicação em Docker Swarm, com a base preparada fora do servidor

- **Status:** aceita
- **Data:** 2026-10-29
- **Tarefa:** T35

## Contexto

O usuário já tem uma VPS com Docker Swarm e quer validar tudo localmente
antes de publicar. As medições da T35 mostram que servir o sistema é leve:
a API fica em ~200 MiB e o site em ~70 MiB. O pico medido foi de ~920 MiB na
API, ao exportar o CSV do Brasil inteiro (100 MB) durante uma rajada de
acessos. Preparar a base é pesado: a carga com Boletim de Urna leva ~10 min,
com picos de ~2 GB de RAM, e precisa de 7,2 GB de arquivos brutos.

## Decisão

- **Stack:** `deploy/stack.yml` com dois serviços, `api` e `web`, numa rede
  overlay interna. Só o site é publicado. O navegador alcança a API pelo
  proxy do Next (`/api/...`), como já fazia.
- **Base preparada fora do servidor:** a carga e a estatística rodam fora do
  servidor. Na VPS ficam só `eleicoes2026.duckdb`, `geo/` e
  `laudos.sqlite3`, numa pasta montada em `/app/data` (`ESCRUTINIO_DADOS`).
- **Chave do laudo:** vai como segredo do Swarm
  (`escrutinio_anthropic_api_key`), nunca como variável no serviço, que
  aparece em `docker service inspect`. O entrypoint da API lê
  `/run/secrets/anthropic_api_key`.
- **Saúde:** `HEALTHCHECK` nas duas imagens. O Swarm só troca o container
  depois que o novo responde e, se falhar, volta à versão anterior.
- **Atualização do site:** `start-first`, sem queda.
- **Atualização da API:** `stop-first`. Os jobs de laudo vivem na memória do
  processo, e duas APIs ao mesmo tempo desencontrariam a consulta do job. A
  API fica fora por ~12 s a cada implantação.
- **Limites:** 2 GiB para a API e 512 MiB para o site.
- **Escala:** uma réplica de cada. A API fica no nó manager, onde está a
  pasta de dados.

## Consequências

- **Servidor:** uma VPS com 2 GB de RAM já serve; com 4 GB há folga.
- **Atualizar os dados:** gerar a base localmente e copiar o `.duckdb`. Ver
  `docs/DEPLOY.md`.
- **Mais de um nó:** exige registro de imagens (`REGISTRY`) e manter a
  restrição de posicionamento da API.
- **Imagem da API:** tem 2 GB, por causa de pandas, scipy e WeasyPrint.
  Enxugá-la fica para depois, se o espaço na VPS apertar.
