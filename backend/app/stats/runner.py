"""Orquestra o motor estatístico e monta o contrato `RelatorioAnomalias` (T12)."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Literal

import duckdb

from app import __version__
from app.core.config import Settings
from app.schemas.relatorio import (
    AnomaliaDelta,
    AnomaliaDigitos,
    AnomaliaRepeticao,
    Checagem,
    Escopo,
    Execucao,
    RelatorioAnomalias,
    RepeticaoNacional,
    RepeticoesNacionais,
    Resumo,
    ResumoModulo,
    SecaoRef,
    VerificacaoAlarme,
)
from app.stats.benford import calcular_benford
from app.stats.common import formatar_p, raridade_texto
from app.stats.deltas import ParametrosDeltas, calcular_deltas
from app.stats.repeticoes import ParametrosRepeticoes, calcular_repeticoes
from app.stats.repeticoes_nacionais import (
    ParametrosRepeticoesNacionais,
    calcular_repeticoes_nacionais,
)
from app.stats.transferencia import comparar_turnos
from app.stats.urnas import ParametrosUrnas, calcular_urnas, montar_urnas
from app.stats.verificacoes import calcular_verificacoes
from app.stats.zonas import ParametrosZonas, calcular_zonas, montar_zonas

log = logging.getLogger(__name__)

RESSALVAS_GERAIS = [
    "Anomalias estatísticas indicam onde olhar, não o que concluir. Elas não "
    "constituem, por si só, evidência de fraude ou de irregularidade.",
    "Cada alarme deve ser verificado no boletim de urna, na ata da seção e no "
    "contexto local antes de qualquer conclusão.",
    "Os níveis de significância controlam a taxa de falsas descobertas em 5%: "
    "em média, até 1 em cada 20 alarmes pode ser fruto do acaso.",
    "Os testes do 1º e do 2º dígito contra a Lei de Benford são apenas "
    "informativos: votos por seção variam em faixa estreita e reprovam Benford "
    "sem que isso indique problema. O alerta de dígitos usa o último dígito.",
    "Seções agregadas ou não instaladas são tratadas à parte e não entram nos deltas entre turnos.",
]

RESSALVA_SINTETICO = (
    "ATENÇÃO: este relatório usa DADOS SINTÉTICOS gerados para teste, com "
    "anomalias plantadas de propósito. Não descreve nenhuma eleição real."
)

METODOLOGIA_RESUMO = {
    "referencias": "Citações autorizadas (autor-data): último dígito (BEBER; SCACCO, "
    "2012); Lei de Benford (NIGRINI, 2012); controle de falsas descobertas (BENJAMINI; "
    "HOCHBERG, 1995); nulo empírico (EFRON, 2004); regressão ecológica (GOODMAN, 1953); "
    "erros-padrão robustos HC1 (MACKINNON; WHITE, 1985); dados (BRASIL, 2026).",
    "digitos": "Último dígito dos votos de cada candidato por seção (valores >= 10), "
    "comparado a uma expectativa suave do próprio município ou UF.",
    "repeticoes": "Número de seções da zona com exatamente o mesmo número de votos para "
    "um candidato, comparado a dois modelos locais: a distribuição de votos da zona "
    "(beta-binomial) e a contagem nos valores vizinhos.",
    "deltas": "Variação entre o 1º e o 2º turno na mesma seção, comparada às demais "
    "seções da zona (ou do município/UF) por mediana e desvio absoluto mediano.",
    "zonas": "A zona eleitoral como unidade de análise, antes da seção. Em cada zona e "
    "turno: pares de seções com o mesmo número de votos de um finalista e pares com o "
    "mesmo resultado dos dois finalistas, contra o esperado pelos pares a 1 e 2 votos de "
    "distância (com correção de curvatura); variância ajustada aos próprios dados (nulo "
    "empírico) e controle de falsas descobertas em 5%. Também a concentração de seções "
    "com alarme na zona, contra o esperado pelo seu tamanho (cauda de Poisson).",
    "repeticoes_nacionais": "Para cada candidato e turno, quantas seções do Brasil deram "
    "exatamente cada número de votos, comparado ao esperado pelos valores vizinhos "
    "(ajuste local em escala logarítmica); cauda binomial negativa e controle de "
    "falsas descobertas em 5%.",
    "comparativo_turnos": "Descritivo, sem alarmes. Balanço exato, nas seções presentes "
    "nos dois turnos, de onde vieram os votos acrescidos aos finalistas (demais "
    "candidatos do 1º turno, abstenções, brancos, nulos, aptos) e divisão de cada fonte "
    "entre os finalistas estimada por regressão ecológica entre seções (Goodman), "
    "com intervalo de confiança de 95%.",
}

EXPLICACOES = {
    "digitos": [
        "Erros de digitação ou de transcrição em boletins recuperados.",
        "Municípios com seções muito semelhantes em tamanho e perfil.",
        "Flutuação estatística: até 5% dos alarmes podem ser falsos.",
    ],
    "repeticoes": [
        "Seções do mesmo local de votação com eleitorado e perfil quase idênticos.",
        "Seções especiais (presídios, aldeias, unidades de internação) com padrão próprio.",
        "Coincidência: com centenas de milhares de testes, algumas ocorrem por acaso.",
    ],
    "delta_extremo": [
        "Mudança de local de votação, transferência ou revisão de eleitorado entre turnos.",
        "Eventos locais no dia da eleição (clima, transporte, acesso).",
        "Seções especiais com eleitorado que muda entre turnos.",
    ],
    "salto_zero": [
        "Seção sem votação em um dos turnos por problema operacional ou agregação "
        "não registrada como tal.",
        "Boletim recuperado por sistema de apuração.",
    ],
}


# ------------------------------------------------------------------- execução
def executar(con: duckdb.DuckDBPyConnection, s: Settings) -> str:
    """Roda dígitos, repetições (por zona e nacionais) e deltas; grava
    `res_execucoes`; retorna o id."""
    fonte_row = con.execute("SELECT any_value(fonte) FROM meta_carga").fetchone()
    fonte = str(fonte_row[0]) if fonte_row and fonte_row[0] else "tse"
    inicio = datetime.now(UTC).replace(tzinfo=None)
    exec_id = f"{fonte}-{inicio:%Y%m%d%H%M%S}"
    p_rep = ParametrosRepeticoes(
        v_min=s.repeticoes_v_min, alfa=s.repeticoes_alfa, obs_min=s.repeticoes_obs_min
    )
    p_del = ParametrosDeltas(
        z_min=s.deltas_z_min,
        alfa=s.deltas_alfa,
        salto_min=s.deltas_salto_min,
        grupo_n_min=s.deltas_grupo_n_min,
    )
    p_rn = ParametrosRepeticoesNacionais(alfa=s.repeticoes_alfa)
    tempos: dict[str, float] = {}
    t = time.perf_counter()
    calcular_benford(con, s.benford_n_min, exec_id, alfa=s.benford_alfa)
    tempos["digitos"] = time.perf_counter() - t
    t = time.perf_counter()
    calcular_repeticoes(con, p_rep, exec_id)
    tempos["repeticoes"] = time.perf_counter() - t
    t = time.perf_counter()
    calcular_repeticoes_nacionais(con, p_rn, exec_id)
    tempos["repeticoes_nacionais"] = time.perf_counter() - t
    t = time.perf_counter()
    calcular_deltas(con, p_del, exec_id)
    tempos["deltas"] = time.perf_counter() - t
    t = time.perf_counter()
    p_urn = ParametrosUrnas(alfa=s.deltas_alfa)
    cont_urnas = calcular_urnas(con, p_urn, exec_id)
    tempos["urnas"] = time.perf_counter() - t
    t = time.perf_counter()
    cont_verif = calcular_verificacoes(con, exec_id)
    tempos["verificacoes"] = time.perf_counter() - t
    t = time.perf_counter()
    p_zon = ParametrosZonas(v_min=s.repeticoes_v_min, alfa=s.repeticoes_alfa)
    cont_zonas = calcular_zonas(con, p_zon, exec_id)
    tempos["zonas"] = time.perf_counter() - t
    fim = datetime.now(UTC).replace(tzinfo=None)

    parametros = {
        "benford_n_min": s.benford_n_min,
        "benford_alfa": s.benford_alfa,
        "repeticoes": asdict(p_rep),
        "repeticoes_nacionais": asdict(p_rn),
        "urnas": asdict(p_urn),
        "deltas": asdict(p_del),
        "zonas": asdict(p_zon),
    }
    hashes = dict(con.execute("SELECT membro_csv, sha256_zip FROM meta_carga").fetchall())
    contagens = {
        "digitos": _um(con, "SELECT count(*) FROM res_benford WHERE anomalia"),
        "repeticoes": _um(con, "SELECT count(*) FROM res_repeticoes WHERE anomalia"),
        "repeticoes_nacionais": _um(
            con, "SELECT count(*) FROM res_repeticoes_nacionais WHERE anomalia"
        ),
        "deltas": _um(con, "SELECT count(*) FROM res_deltas WHERE anomalia"),
    }
    contagens.update(cont_urnas)
    contagens.update(cont_verif)
    contagens.update(cont_zonas)
    con.execute(
        """CREATE TABLE IF NOT EXISTS res_execucoes (
            id VARCHAR PRIMARY KEY, fonte VARCHAR, ano SMALLINT, iniciada_em TIMESTAMP,
            concluida_em TIMESTAMP, versao_software VARCHAR, parametros JSON,
            sha256_arquivos JSON, tempos_s JSON, anomalias JSON)"""
    )
    con.execute(
        "INSERT INTO res_execucoes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            exec_id,
            fonte,
            s.ano,
            inicio,
            fim,
            __version__,
            json.dumps(parametros),
            json.dumps(hashes),
            json.dumps({k: round(v, 2) for k, v in tempos.items()}),
            json.dumps(contagens),
        ],
    )
    log.info("Execução %s concluída: %s; tempos %s", exec_id, contagens, tempos)
    return exec_id


def _um(con: duckdb.DuckDBPyConnection, sql: str, params: list[Any] | None = None) -> int:
    r = con.execute(sql, params or []).fetchone()
    return int(r[0]) if r and r[0] is not None else 0


def ultima_execucao(con: duckdb.DuckDBPyConnection) -> Execucao | None:
    try:
        r = con.execute(
            "SELECT id, fonte, ano, iniciada_em, concluida_em, versao_software, parametros, "
            "sha256_arquivos FROM res_execucoes ORDER BY concluida_em DESC LIMIT 1"
        ).fetchone()
    except duckdb.CatalogException:
        return None
    if r is None:
        return None
    return Execucao(
        id=r[0],
        fonte=r[1],
        ano=r[2],
        iniciada_em=r[3],
        concluida_em=r[4],
        versao_software=r[5],
        parametros=json.loads(r[6]),
        sha256_arquivos=json.loads(r[7]),
    )


# ------------------------------------------------------------------ relatório
def filtro_escopo(e: Escopo, alias: str = "", col_municipio: str = "cd_municipio") -> str:
    """Cláusula SQL (sem WHERE) para o escopo. Valores vêm de modelos validados."""
    p = f"{alias}." if alias else ""
    partes = ["TRUE"]
    if e.sg_uf:
        partes.append(f"{p}sg_uf = '{e.sg_uf.replace(chr(39), '')}'")
    if e.nivel == "municipio" and e.cd_municipio is not None:
        partes.append(f"{p}{col_municipio} = {int(e.cd_municipio)}")
    if e.nivel == "zona" and e.nr_zona is not None:
        partes.append(f"{p}nr_zona = {int(e.nr_zona)}")
    return " AND ".join(partes)


def _r(x: Any, casas: int = 4) -> float:
    return round(float(x), casas) if x is not None else 0.0


def _descrever_escopo(con: duckdb.DuckDBPyConnection, e: Escopo) -> Escopo:
    if e.nivel == "brasil":
        return e.model_copy(update={"descricao": "Brasil (todas as UFs e exterior)"})
    if e.nivel == "uf":
        return e.model_copy(update={"descricao": f"UF {e.sg_uf}"})
    if e.nivel == "municipio":
        r = con.execute(
            "SELECT any_value(nm_municipio) FROM dim_secao WHERE sg_uf = ? AND cd_municipio = ?",
            [e.sg_uf, e.cd_municipio],
        ).fetchone()
        nome = r[0] if r and r[0] else str(e.cd_municipio)
        return e.model_copy(update={"descricao": f"Município {nome}/{e.sg_uf}"})
    return e.model_copy(update={"descricao": f"Zona eleitoral {e.nr_zona}/{e.sg_uf}"})


def _digitos(con: duckdb.DuckDBPyConnection, e: Escopo, top: int) -> list[AnomaliaDigitos]:
    f = filtro_escopo(e)
    if e.nivel == "zona":  # dígitos são por município/UF; numa zona, use a UF
        f = filtro_escopo(Escopo(nivel="uf", sg_uf=e.sg_uf))
    linhas = con.execute(
        f"""SELECT nivel, sg_uf, cd_municipio, nm_municipio, nr_turno, nr_votavel, nm_votavel,
                   teste, n_obs, digito_maior_desvio, freq_obs, freq_esp, mad, mad_acaso,
                   p_value, q_value
            FROM res_benford WHERE anomalia AND {f} ORDER BY p_value LIMIT {top}"""
    ).fetchall()
    saida = []
    for r in linhas:
        dig = int(r[9])
        pos = dig if r[7] != "1bl" else dig - 1
        saida.append(
            AnomaliaDigitos(
                nivel=r[0],
                sg_uf=r[1],
                cd_municipio=r[2],
                nm_municipio=r[3],
                nr_turno=r[4],
                nr_votavel=r[5],
                nm_votavel=r[6],
                teste=r[7],
                n_secoes_com_voto=r[8],
                digito_mais_desviante=dig,
                pct_observado_digito=_r(100 * r[10][pos], 1),
                pct_esperado_digito=_r(100 * r[11][pos], 1),
                mad=_r(r[12]),
                mad_esperado_acaso=_r(r[13]),
                p_value=float(r[14]),
                q_value=_r(r[15]),
                p_value_texto=formatar_p(float(r[14])),
                raridade=raridade_texto(float(r[14])),
                explicacoes_benignas=EXPLICACOES["digitos"],
            )
        )
    return saida


def _repeticoes(con: duckdb.DuckDBPyConnection, e: Escopo, top: int) -> list[AnomaliaRepeticao]:
    f = filtro_escopo(e, col_municipio="cd_municipio_principal")
    linhas = con.execute(
        f"""SELECT id, nr_turno, nr_votavel, nm_votavel, sg_uf, nr_zona, nm_municipio_principal,
                   qt_votos, obs, n_secoes_zona, esperado_local, esperado_vizinhanca,
                   esperado_brasil, z_local, z_brasil, densidade, p_combinado,
                   greatest(q_local, q_vizinhanca)
            FROM res_repeticoes WHERE anomalia AND {f} ORDER BY p_combinado LIMIT {top}"""
    ).fetchall()
    saida = []
    for r in linhas:
        secoes = [
            SecaoRef(sg_uf=s[0], cd_municipio=s[1], nm_municipio=s[2], nr_zona=s[3], nr_secao=s[4])
            for s in con.execute(
                """SELECT fv.sg_uf, fv.cd_municipio, ds.nm_municipio, fv.nr_zona, fv.nr_secao
                   FROM fact_votos fv JOIN dim_secao ds
                     USING (sg_uf, cd_municipio, nr_zona, nr_secao)
                   WHERE fv.nr_turno = ? AND fv.nr_votavel = ? AND fv.sg_uf = ?
                     AND fv.nr_zona = ? AND fv.qt_votos = ?
                   ORDER BY fv.cd_municipio, fv.nr_secao""",
                [r[1], r[2], r[4], r[5], r[7]],
            ).fetchall()
        ]
        p = float(r[16])
        saida.append(
            AnomaliaRepeticao(
                id=r[0],
                nr_turno=r[1],
                nr_votavel=r[2],
                nm_votavel=r[3],
                sg_uf=r[4],
                nr_zona=r[5],
                municipio_principal=r[6],
                qt_votos_repetido=r[7],
                secoes_com_esse_valor=r[8],
                secoes_na_zona=r[9],
                esperado_modelo_zona=_r(r[10], 2),
                esperado_valores_vizinhos=_r(r[11], 2),
                esperado_padrao_brasil=_r(r[12], 2),
                z_modelo_zona=_r(r[13], 1),
                z_padrao_brasil=_r(r[14], 1),
                densidade_pct=_r(100 * r[15], 1),
                p_value=p,
                q_value=_r(r[17]),
                p_value_texto=formatar_p(p),
                raridade=raridade_texto(p),
                secoes=secoes,
                explicacoes_benignas=EXPLICACOES["repeticoes"],
            )
        )
    return saida


Unidade = Literal["%", "votos", "eleitores"]


def descrever_metrica(con: duckdb.DuckDBPyConnection, metrica: str) -> tuple[str, Unidade]:
    if metrica == "taxa_abstencao":
        return "Taxa de abstenção", "%"
    if metrica == "taxa_brancos_nulos":
        return "Taxa de votos brancos e nulos", "%"
    if metrica == "qt_comparecimento":
        return "Comparecimento", "eleitores"
    prefixo, nr = metrica.split("_", 1)
    r = con.execute(
        "SELECT any_value(nm_votavel) FROM dim_votavel WHERE nr_votavel = ?", [int(nr)]
    ).fetchone()
    nome = r[0] if r and r[0] else nr
    if prefixo == "share":
        return f"Percentual dos votos válidos de {nome}", "%"
    return f"Votos de {nome}", "votos"


def _deltas(con: duckdb.DuckDBPyConnection, e: Escopo, top: int) -> list[AnomaliaDelta]:
    f = filtro_escopo(e)
    linhas = con.execute(
        f"""SELECT sg_uf, cd_municipio, nm_municipio, nr_zona, nr_secao, tipo, metrica,
                   valor_t1, valor_t2, delta, grupo_referencia, n_grupo, mediana_grupo,
                   z_robusto, p_value, q_value, flag_aptos_divergentes
            FROM res_deltas WHERE anomalia AND {f}
            ORDER BY (tipo <> 'delta_extremo') DESC, p_value NULLS FIRST,
                     abs(z_robusto) DESC LIMIT {top}"""
    ).fetchall()
    saida = []
    for r in linhas:
        descricao, unidade = descrever_metrica(con, r[6])
        fator = 100.0 if unidade == "%" else 1.0
        casas = 1 if unidade == "%" else 0
        p = float(r[14]) if r[14] is not None else None
        saida.append(
            AnomaliaDelta(
                secao=SecaoRef(
                    sg_uf=r[0], cd_municipio=r[1], nm_municipio=r[2], nr_zona=r[3], nr_secao=r[4]
                ),
                tipo=r[5],
                metrica=r[6],
                metrica_descricao=descricao,
                valor_1turno=_r(fator * r[7], casas),
                valor_2turno=_r(fator * r[8], casas),
                unidade=unidade,
                variacao=_r(fator * r[9], casas),
                grupo_referencia=r[10],
                secoes_no_grupo=r[11],
                variacao_mediana_grupo=None if r[12] is None else _r(fator * r[12], casas),
                desvios_robustos=None if r[13] is None else _r(r[13], 1),
                p_value=p,
                q_value=None if r[15] is None else _r(r[15]),
                p_value_texto=None if p is None else formatar_p(p),
                raridade=None if p is None else raridade_texto(p),
                aptos_divergentes=bool(r[16]),
                explicacoes_benignas=EXPLICACOES[
                    "delta_extremo" if r[5] == "delta_extremo" else "salto_zero"
                ],
            )
        )
    return saida


EXPLICACOES_NACIONAIS = [
    "Seções de tamanho e perfil muito parecidos em várias regiões tendem a repetir "
    "valores perto do mais comum.",
    "Concentração numa só zona indica um padrão local (ver o módulo por zona), não nacional.",
    "Coincidência: com milhares de valores testados, alguns picos ocorrem por acaso.",
]


def _repeticoes_nacionais(con: duckdb.DuckDBPyConnection, top: int) -> RepeticoesNacionais:
    linhas = con.execute(
        f"""SELECT nr_turno, nr_votavel, nm_votavel, sg_partido, qt_votos, secoes, esperado,
                   excesso, z, p_value, q_value, n_ufs, n_municipios, n_zonas,
                   zona_mais_frequente, secoes_na_zona_mais_frequente
            FROM res_repeticoes_nacionais WHERE anomalia ORDER BY p_value LIMIT {int(top)}"""
    ).fetchall()
    return RepeticoesNacionais(
        testes=_um(con, "SELECT count(*) FROM res_repeticoes_nacionais WHERE testado"),
        anomalias=_um(con, "SELECT count(*) FROM res_repeticoes_nacionais WHERE anomalia"),
        alarmes=[
            RepeticaoNacional(
                nr_turno=r[0],
                nr_votavel=r[1],
                nm_votavel=r[2],
                sg_partido=r[3],
                qt_votos_repetido=r[4],
                secoes_com_esse_valor=r[5],
                esperado_pela_vizinhanca=_r(r[6], 1),
                excesso_secoes=_r(r[7], 1),
                desvios=_r(r[8], 1),
                p_value=float(r[9]),
                q_value=float(r[10]),
                p_value_texto=formatar_p(float(r[9])),
                raridade=raridade_texto(float(r[9])),
                n_ufs=r[11],
                n_municipios=r[12],
                n_zonas=r[13],
                zona_mais_frequente=r[14],
                secoes_na_zona_mais_frequente=r[15],
                explicacoes_benignas=EXPLICACOES_NACIONAIS,
            )
            for r in linhas
        ],
    )


NOMES_MODULO = {
    "variacao": "variação entre turnos",
    "salto_zero": "salto a partir de zero",
    "biometria": "liberação sem biometria",
    "repeticao": "repetição de votos",
    "digitos": "último dígito",
}


def _verificacoes(
    con: duckdb.DuckDBPyConnection, e: Escopo, top: int
) -> list[VerificacaoAlarme] | None:
    """Verificações automáticas dos alarmes do escopo, as que pedem atenção
    primeiro, até `top` por módulo."""
    if not _tem_tabela(con, "res_verificacoes"):
        return None
    f = filtro_escopo(e)
    rows = con.execute(
        f"""SELECT modulo, sg_uf, nm_municipio, nr_zona, nr_secao, resumo, checagens
            FROM (SELECT *, row_number() OVER (PARTITION BY modulo ORDER BY
                    CASE resumo WHEN 'atencao' THEN 0 WHEN 'sem_explicacao_nos_dados' THEN 1
                    ELSE 2 END, sg_uf, nm_municipio, nr_zona, nr_secao) AS rk
                  FROM res_verificacoes WHERE {f})
            WHERE rk <= {int(top)} ORDER BY modulo, rk"""
    ).fetchall()
    saida = []
    for mod, uf, mun, zona, secao, res, ch in rows:
        partes = [str(mun or "").title() + f"/{uf}"]
        if zona is not None:
            partes.append(f"zona {zona}")
        if secao is not None:
            partes.append(f"seção {secao}")
        saida.append(
            VerificacaoAlarme(
                modulo=NOMES_MODULO.get(mod, mod),
                local=", ".join(partes),
                resumo=res,
                checagens=[
                    Checagem(titulo=c["titulo"], status=c["status"], detalhe=c["detalhe"])
                    for c in json.loads(ch)
                ],
            )
        )
    return saida


def _tem_tabela(con: duckdb.DuckDBPyConnection, nome: str) -> bool:
    return (
        _um(con, f"SELECT count(*) FROM information_schema.tables WHERE table_name = '{nome}'") > 0
    )


def montar_relatorio(
    con: duckdb.DuckDBPyConnection, escopo: Escopo | None = None, top_n: int = 20
) -> RelatorioAnomalias:
    """Monta o contrato a partir dos resultados da última execução."""
    exe = ultima_execucao(con)
    if exe is None:
        raise RuntimeError("Nenhuma execução do motor estatístico encontrada. Rode `make stats`.")
    escopo = _descrever_escopo(con, escopo or Escopo())
    f = filtro_escopo(escopo)
    f_dig = filtro_escopo(Escopo(nivel="uf", sg_uf=escopo.sg_uf)) if escopo.nivel == "zona" else f
    f_rep = filtro_escopo(escopo, col_municipio="cd_municipio_principal")
    digitos = _digitos(con, escopo, top_n)
    repeticoes = _repeticoes(con, escopo, top_n)
    deltas = _deltas(con, escopo, top_n)
    resumo = Resumo(
        secoes_no_escopo=_um(con, f"SELECT count(*) FROM dim_secao WHERE {f}"),
        digitos=ResumoModulo(
            testes_gravados=_um(con, f"SELECT count(*) FROM res_benford WHERE {f_dig}"),
            anomalias=_um(con, f"SELECT count(*) FROM res_benford WHERE anomalia AND {f_dig}"),
            exibidas=len(digitos),
        ),
        repeticoes=ResumoModulo(
            testes_gravados=_um(con, f"SELECT count(*) FROM res_repeticoes WHERE {f_rep}"),
            anomalias=_um(con, f"SELECT count(*) FROM res_repeticoes WHERE anomalia AND {f_rep}"),
            exibidas=len(repeticoes),
        ),
        deltas=ResumoModulo(
            testes_gravados=_um(con, f"SELECT count(*) FROM res_deltas WHERE {f}"),
            anomalias=_um(con, f"SELECT count(*) FROM res_deltas WHERE anomalia AND {f}"),
            exibidas=len(deltas),
        ),
        secoes_provavel_agregacao=_um(con, f"SELECT count(*) FROM res_agregacoes WHERE {f}"),
    )
    comparativo = comparar_turnos(con, f) if _tem_tabela(con, "mart_comparativo_secao") else None
    nacionais = (
        _repeticoes_nacionais(con, top_n) if _tem_tabela(con, "res_repeticoes_nacionais") else None
    )
    verificacoes = _verificacoes(con, escopo, top_n)
    integridade = (
        "Os arquivos de votação têm o SHA-256 registrado na carga, e os boletins de urna "
        "foram conferidos contra o SHA-512 publicado pelo TSE no download."
        if _tem_tabela(con, "raw_bu_secao")
        else "Os arquivos de votação têm o SHA-256 registrado na carga."
    )
    ressalvas = list(RESSALVAS_GERAIS)
    if exe.fonte == "sintetico":
        ressalvas.insert(0, RESSALVA_SINTETICO)
    return RelatorioAnomalias(
        gerado_em=datetime.now(UTC).replace(tzinfo=None),
        execucao=exe,
        escopo=escopo,
        resumo=resumo,
        digitos=digitos,
        repeticoes=repeticoes,
        deltas=deltas,
        repeticoes_nacionais=nacionais,
        zonas=montar_zonas(con, f_rep, top_n),
        urnas=montar_urnas(con),
        verificacoes=verificacoes,
        integridade=integridade,
        comparativo_turnos=comparativo,
        ressalvas=ressalvas,
        metodologia=METODOLOGIA_RESUMO,
    )
