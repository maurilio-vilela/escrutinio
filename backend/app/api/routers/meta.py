"""Rotas de saúde e metadados."""

import json

import duckdb
from fastapi import APIRouter

from app import __version__
from app.api.deps import tabela_existe
from app.core.config import get_settings
from app.schemas.meta import CargaInfo, ExecucaoInfo, Health, Meta

RESSALVA = (
    "Anomalias estatísticas indicam onde olhar, não o que concluir. "
    "Elas não constituem, por si só, evidência de fraude."
)

router = APIRouter(tags=["meta"])


@router.get("/health", response_model=Health)
async def health() -> Health:
    # async: não disputa o threadpool com as rotas de dados (auditoria run-2).
    return Health(status="ok", versao=__version__)


@router.get("/meta", response_model=Meta)
def meta() -> Meta:
    """Estado dos dados: origem, cargas, reconciliação e última execução estatística.

    Não falha se o banco não existir ou estiver ocupado: devolve o que souber.
    """
    s = get_settings()
    base = Meta(
        versao=__version__,
        ambiente=s.ambiente,
        banco_disponivel=s.duckdb_path.exists(),
        ano=s.ano,
        ressalva=RESSALVA,
        geracao_laudo_aberta=not s.producao or s.laudo_publico,
    )
    if not base.banco_disponivel:
        return base
    try:
        con = duckdb.connect(str(s.duckdb_path), read_only=True)
    except duckdb.IOException:
        return base
    try:
        if tabela_existe(con, "meta_carga"):
            base.cargas = [
                CargaInfo(
                    tabela=r[0],
                    fonte=r[1],
                    arquivo_zip=r[2],
                    sha256_zip=r[3],
                    linhas_carregadas=r[4],
                    carregado_em=r[5],
                )
                for r in con.execute(
                    "SELECT tabela, fonte, arquivo_zip, sha256_zip, linhas_carregadas, "
                    "carregado_em FROM meta_carga ORDER BY tabela"
                ).fetchall()
            ]
            base.fonte_dados = base.cargas[0].fonte if base.cargas else None
        if tabela_existe(con, "dim_secao"):
            r = con.execute("SELECT count(*) FROM dim_secao").fetchone()
            base.secoes = int(r[0]) if r else None
        if tabela_existe(con, "rel_reconciliacao"):
            base.reconciliacao = {
                str(k): int(v)
                for k, v in con.execute("SELECT metrica, valor FROM rel_reconciliacao").fetchall()
            }
        if tabela_existe(con, "res_execucoes"):
            e = con.execute(
                "SELECT id, fonte, concluida_em, parametros, anomalias, tempos_s "
                "FROM res_execucoes ORDER BY concluida_em DESC LIMIT 1"
            ).fetchone()
            if e:
                base.ultima_execucao = ExecucaoInfo(
                    id=e[0],
                    fonte=e[1],
                    concluida_em=e[2],
                    parametros=json.loads(e[3]),
                    anomalias=json.loads(e[4]),
                    tempos_s=json.loads(e[5]),
                )
    finally:
        con.close()
    return base
