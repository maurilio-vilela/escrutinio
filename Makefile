# Atalhos do projeto eleicoes2026. Execute `make help` para listar.
# Alvos de Docker, ETL e stats entram nas tarefas T02, T06 e T12.

API_PORT ?= 8000
WEB_PORT ?= 3000
UV ?= $(shell command -v uv 2>/dev/null || echo $(HOME)/.local/bin/uv)
PRECOMMIT ?= $(shell command -v pre-commit 2>/dev/null || echo $(HOME)/.local/bin/pre-commit)
export PATH := $(HOME)/.local/bin:$(PATH)

.PHONY: help setup api api-fixtures web test test-back test-front lint lint-back lint-front format up down logs ps hooks check fixtures etl etl-fixtures download dados stats stats-fixtures pipeline-fixtures laudo e2e populacao stack-build stack-deploy stack-ps stack-logs stack-rm stack-laudo

help: ## Lista os alvos disponíveis
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

setup: ## Instala dependências do back-end (uv) e do front-end (npm)
	cd backend && $(UV) sync
	cd frontend && npm install

api: ## Sobe a API (padrão http://localhost:8000, docs em /docs). Porta: API_PORT=8010
	cd backend && $(UV) run uvicorn app.main:app --reload --port $(API_PORT)

api-fixtures: ## Sobe a API servindo o banco sintético (fixtures)
	cd backend && ELEICOES_DUCKDB_PATH=$(CURDIR)/data/fixtures/2026/eleicoes2026_fixtures.duckdb $(UV) run uvicorn app.main:app --reload --port $(API_PORT)

web: ## Sobe o front-end (padrão http://localhost:3000). Porta: WEB_PORT=3010
	cd frontend && API_URL=http://localhost:$(API_PORT) npm run dev -- -H 127.0.0.1 -p $(WEB_PORT)

fixtures: ## Gera dados sintéticos com anomalias plantadas em data/fixtures/2026
	cd backend && $(UV) run python scripts/gerar_fixtures.py

etl-fixtures: fixtures ## ETL sobre os dados sintéticos (banco em data/fixtures/2026)
	cd backend && $(UV) run python scripts/run_etl.py --origem fixtures

download: ## Baixa os arquivos do TSE (Presidente) para data/raw/2026, com cache
	cd backend && $(UV) run python scripts/download_tse.py

download-bu: ## Baixa o Boletim de Urna (~5 GB; horários e biometria), conferindo o SHA-512
	cd backend && $(UV) run python scripts/download_tse.py --bu

dados: download etl stats ## Baixa (se preciso), processa e analisa os dados reais

etl: ## ETL sobre os dados reais do TSE em data/raw/2026 (banco em data/eleicoes2026.duckdb)
	cd backend && $(UV) run python scripts/run_etl.py --origem tse

populacao: ## Baixa a população dos municípios (IBGE) e grava a comparação com os votantes
	cd backend && $(UV) run python scripts/carregar_populacao.py

stats: ## Motor estatístico sobre os dados reais; relatório em data/reports
	cd backend && $(UV) run python scripts/run_stats.py --origem tse

stats-fixtures: ## Motor estatístico sobre os dados sintéticos
	cd backend && $(UV) run python scripts/run_stats.py --origem fixtures

pipeline-fixtures: etl-fixtures stats-fixtures ## Fixtures + ETL + estatística, ponta a ponta

laudo: ## Gera um laudo nacional com o LLM (requer ANTHROPIC_API_KEY). Ex.: make laudo ARGS="--nivel uf --uf SP"
	cd backend && $(UV) run python scripts/gerar_laudo.py $(ARGS)

e2e: ## Teste ponta a ponta: fixtures -> ETL -> estatística -> API -> dashboard
	./scripts/e2e.sh

filtros: ## Verifica todos os filtros do dashboard na base servida (API e web no ar)
	$(UV) run --project backend python scripts/verificar_filtros.py --api http://localhost:$(API_PORT) --web http://localhost:$(WEB_PORT)

test: test-back test-front ## Roda todos os testes

test-back:
	cd backend && $(UV) run pytest

test-front:
	cd frontend && npm test

lint: lint-back lint-front ## Lint, formatação e checagem de tipos

lint-back:
	cd backend && $(UV) run ruff check . && $(UV) run ruff format --check . && $(UV) run mypy app

lint-front:
	cd frontend && npm run -s lint && npm run -s typecheck && npm run -s format:check

hooks: ## Instala o pre-commit e ativa os hooks do git
	$(UV) tool install pre-commit
	$(PRECOMMIT) install

check: ## Roda todos os hooks do pre-commit em todos os arquivos
	$(PRECOMMIT) run --all-files

format: ## Formata o código (ruff + prettier)
	cd backend && $(UV) run ruff format . && $(UV) run ruff check --fix .
	cd frontend && npm run -s format

up: ## Sobe API e dashboard no Docker (portas: API_PORT, WEB_PORT)
	API_PORT=$(API_PORT) WEB_PORT=$(WEB_PORT) docker compose up -d --build

down: ## Para os containers
	docker compose down

logs: ## Acompanha os logs dos containers
	docker compose logs -f

ps: ## Lista os containers do projeto
	docker compose ps

# --- Docker Swarm (deploy/stack.yml, docs/DEPLOY.md) ---
STACK ?= escrutinio
TAG ?= latest

stack-build: ## Gera as imagens de produção escrutinio-api e escrutinio-web (TAG=latest)
	docker build -t escrutinio-api:$(TAG) backend
	docker build -t escrutinio-web:$(TAG) frontend

stack-deploy: ## Implanta no Docker Swarm. Produção: PUBLICACAO=tunnel ESCRUTINIO_DADOS=/srv/escrutinio/data; local: PUBLICACAO=porta WEB_PORT=3050
	STACK=$(STACK) TAG=$(TAG) WEB_PORT=$(WEB_PORT) ./deploy/implantar.sh

stack-ps: ## Situação dos serviços e containers da stack
	docker stack services $(STACK)
	docker stack ps $(STACK) --no-trunc --format 'table {{.Name}}\t{{.CurrentState}}\t{{.Error}}'

stack-logs: ## Logs da API e do site na stack
	docker service logs --tail 100 $(STACK)_api
	docker service logs --tail 100 $(STACK)_web

stack-laudo: ## Gera um laudo dentro da stack (só o administrador). Ex.: make stack-laudo ARGS="--nivel uf --uf SP"
	docker exec $$(docker ps -q -f name=$(STACK)_api | head -1) python scripts/gerar_laudo.py $(ARGS)

stack-rm: ## Remove a stack (dados e segredo ficam)
	docker stack rm $(STACK)
