#!/usr/bin/env bash
# Teste ponta a ponta: fixtures -> ETL -> estatística -> API -> dashboard (build de produção).
# Tudo roda num diretório temporário; nada em data/ é alterado.
# Uso: make e2e   (portas: E2E_API_PORT=8020, E2E_WEB_PORT=3020)
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
UV="${UV:-$(command -v uv || echo "$HOME/.local/bin/uv")}"
API_PORT="${E2E_API_PORT:-8020}"
WEB_PORT="${E2E_WEB_PORT:-3020}"
TMP="$(mktemp -d)"
DB="$TMP/e2e.duckdb"
PIDS=()
FALHAS=0

limpar() {
  # cada serviço roda no próprio grupo de processos (setsid): matar o grupo
  # encerra também os filhos (o next-server sobrevivia ao npx e prendia a porta)
  for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill -- "-$p" 2>/dev/null || kill "$p" 2>/dev/null || true; done
  rm -rf "$TMP"
}
trap limpar EXIT

etapa() { printf '\n\033[1m== %s\033[0m\n' "$1"; }
ok() { printf '  \033[32mok\033[0m  %s\n' "$1"; }
falha() { printf '  \033[31mFALHA\033[0m %s\n' "$1"; FALHAS=$((FALHAS + 1)); }

# confere que a resposta de uma URL contém um texto
contem() {
  local url="$1" texto="$2" desc="$3" corpo
  corpo="$(curl -sf "$url" || true)"
  if grep -q -- "$texto" <<<"$corpo"; then ok "$desc"; else falha "$desc ($url não contém '$texto')"; fi
}

porta_livre() {
  if (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; then
    echo "A porta $1 já está em uso (servidor antigo?). Libere-a ou use E2E_API_PORT/E2E_WEB_PORT." >&2
    exit 1
  fi
}

esperar() {
  local url="$1"
  for _ in $(seq 1 90); do curl -sf -o /dev/null "$url" && return 0; sleep 1; done
  echo "Tempo esgotado esperando $url" >&2
  return 1
}

export ELEICOES_DATA_DIR="$TMP/data"
export ELEICOES_DUCKDB_PATH="$DB"
unset ANTHROPIC_API_KEY || true

etapa "1. Fixtures, ETL e estatística"
cd "$RAIZ/backend"
"$UV" run python scripts/gerar_fixtures.py --destino "$TMP/data/fixtures/2026" | head -1
"$UV" run python scripts/run_etl.py --origem fixtures --db "$DB" 2>/dev/null | grep -E "Seções|tempo"
"$UV" run python scripts/run_stats.py --origem fixtures --db "$DB" 2>/dev/null | grep -E "Execução|Anomalias"

etapa "2. API"
# chave vazia: a variável de ambiente vence o .env local, que pode ter a chave real
porta_livre "$API_PORT"
ANTHROPIC_API_KEY="" setsid "$UV" run uvicorn app.main:app --port "$API_PORT" >"$TMP/api.log" 2>&1 &
PIDS+=($!)
esperar "http://localhost:$API_PORT/health"
A="http://localhost:$API_PORT"
contem "$A/meta" '"fonte_dados":"sintetico"' "meta informa dados sintéticos"
contem "$A/repeticoes" '"qt_votos":114' "repetição plantada A1 (114 votos) na API"
contem "$A/deltas?metrica=taxa_abstencao" 'FEIJÓ' "quedas de abstenção plantadas A3 na API"
contem "$A/deltas?tipo=salto_zero" 'RORAINÓPOLIS' "saltos a partir de zero A4 na API"
contem "$A/agregacoes" '"total":8' "agregações A5 fora dos alarmes"
contem "$A/benford?apenas_anomalias=true" 'CANTÁ' "último dígito A6 na API"
contem "$A/repeticoes-nacionais?apenas_anomalias=true" '"qt_votos":128' "repetição nacional A7 na API"
contem "$A/comparativo/origem-votos" '"residuo","descricao"' "origem dos votos na API"
contem "$A/filtros/candidatos?turno=2" '"sg_partido":"PFA"' "partidos das candidaturas"
contem "$A/votos/variacao-finalistas" '"regioes_maior_ganho_votos"' "variação dos finalistas por UF"
contem "$A/urnas/resumo" '"disponivel":true' "boletim de urna carregado"
contem "$A/urnas/biometria/secoes" '"total":5' "biometria plantada A8 na API"
contem "$A/verificacoes?modulo=salto_zero" 'Ninguém votou na seção' "verificação explica o salto A4"
contem "$A/zonas/resumo" '"zonas_resultado":2' "zonas com resultado idêntico (A9 e efeito de A6)"
contem "$A/zonas/AC/8" '"criterio":"resultado"' "ficha da zona da cópia A9"
CODIGO=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$A/laudos" -H 'content-type: application/json' -d '{"nivel":"brasil"}')
[ "$CODIGO" = "503" ] && ok "laudo sem chave responde 503" || falha "laudo sem chave respondeu $CODIGO"

etapa "3. Dashboard (build de produção)"
cd "$RAIZ/frontend"
NEXT_PUBLIC_API_URL="$A" npm run -s build >"$TMP/build.log" 2>&1 || { tail -30 "$TMP/build.log"; falha "next build"; exit 1; }
ok "next build"
porta_livre "$WEB_PORT"
API_URL="$A" setsid npx next start -p "$WEB_PORT" >"$TMP/web.log" 2>&1 &
PIDS+=($!)
esperar "http://localhost:$WEB_PORT"
W="http://localhost:$WEB_PORT"
contem "$W/" "Dados sintéticos com anomalias plantadas" "faixa de dados sintéticos"
contem "$W/" "Onde estão os padrões raros" "visão geral"
contem "$W/repeticoes" "114" "repetição A1 no dashboard"
contem "$W/deltas?metrica=taxa_abstencao" "Feijó" "abstenção A3 no dashboard"
contem "$W/benford?apenas_anomalias=true" "Cantá" "último dígito A6 no dashboard"
contem "$W/deltas?aba=agregacoes" "Ausente no 2º turno" "aba de agregações"
contem "$W/laudos" "Novo laudo" "página de laudos"
contem "$W/mapa/votos" "Disputa entre os finalistas" "mapa de votos"
contem "$W/mapa/votos" "como cada finalista variou" "painel de variação dos finalistas"
contem "$W/urnas" "As seções que fecharam tarde votaram diferente" "página de horário e biometria"
contem "$W/verificacoes" "Verificações automáticas" "página de verificações"
contem "$W/zonas" "Zonas em ordem de prioridade" "página de zonas"
contem "$W/zonas/AC/8" "Seções da zona" "ficha da zona"
contem "$W/comparativo" "De onde vieram os votos acrescidos" "comparativo entre turnos"
contem "$W/repeticoes/nacional" "128" "repetição nacional A7 no dashboard"
contem "$W/api/comparativo/secoes.csv?uf=AC" "Abstenções diferença" "exportação CSV pelo proxy"
contem "$W/api/meta" '"fonte_dados":"sintetico"' "proxy /api do dashboard"
ID=$(curl -s "$A/repeticoes?limite=1" | python3 -c "import json,sys;print(json.load(sys.stdin)['itens'][0]['id'])")
contem "$W/repeticoes/$ID" "exatamente 114 votos" "detalhe do cluster"
SECAO=$(curl -s "$A/repeticoes/$ID" | python3 -c "import json,sys;s=json.load(sys.stdin)['secoes'][0];print(f\"{s['sg_uf']}/{s['cd_municipio']}/{s['nr_zona']}/{s['nr_secao']}\")")
contem "$W/secoes/$SECAO" "Os dois turnos" "ficha da seção"

etapa "Resultado"
if [ "$FALHAS" -eq 0 ]; then
  echo "Ponta a ponta: tudo certo."
else
  echo "Ponta a ponta: $FALHAS verificação(ões) falharam. Logs em $TMP (apagados ao sair)."
  tail -20 "$TMP/api.log" "$TMP/web.log" 2>/dev/null || true
  exit 1
fi
