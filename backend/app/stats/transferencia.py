"""De onde vieram os votos acrescidos no 2º turno (T26).

Duas camadas, com graus de certeza diferentes:

1. Balanço (exato). Em cada seção presente nos dois turnos vale a identidade
   ganho dos finalistas = votos dos demais candidatos no 1º turno
                          + queda das abstenções + queda dos brancos
                          + queda dos nulos + variação de aptos.
   Somar no escopo é só contabilidade: diz quanto cada fonte cedeu ao
   conjunto dos finalistas, não a qual deles.

2. Transferência por candidato (estimada). Os dados são agregados por seção;
   o voto individual é secreto, então a divisão de cada fonte entre os
   finalistas só pode ser estimada. Usamos a regressão ecológica de Goodman:
   entre as seções do escopo, Δvotos do finalista = Σ taxa_f × fonte_f, sem
   intercepto, com erros-padrão robustos (HC1). Como os ganhos dos finalistas
   somam exatamente as fontes, as taxas dos finalistas somam 100% por fonte.
   Uma segunda estimativa limita cada taxa a 0–100% (mínimos quadrados com
   limites), útil quando a livre sai fora do intervalo possível.
   Hipótese forte: a taxa é a mesma em todas as seções do escopo. Taxas fora
   de 0–100% indicam que a hipótese falha ali (falácia ecológica).
"""

from __future__ import annotations

from typing import Any

import duckdb
import numpy as np
from numpy.typing import NDArray
from scipy.optimize import lsq_linear

from app.schemas.relatorio import (
    ComparativoTurnos,
    FinalistaComparativo,
    FonteVotos,
    TotalTurnos,
    TransferenciaEstimada,
)

N_MIN_ESTIMATIVA = 30
Z_95 = 1.959963984540054
FOLGA_PLAUSIVEL = 0.05

FONTES_BALANCO: tuple[tuple[str, str, str], ...] = (
    ("outros_t1", "fonte_outros_t1", "votos dos demais candidatos no 1º turno"),
    ("abstencoes", "fonte_abstencoes", "queda das abstenções (negativo = aumentaram)"),
    ("brancos", "fonte_brancos", "queda dos votos brancos (negativo = aumentaram)"),
    ("nulos", "fonte_nulos", "queda dos votos nulos (negativo = aumentaram)"),
    ("aptos", "fonte_aptos", "variação do eleitorado apto"),
    (
        "residuo",
        "residuo_balanco",
        "diferença não explicada pelo balanço (seções sem um dos turnos ou não instaladas)",
    ),
)

# Regressores: abstenções e aptos juntos viram o comparecimento líquido (Δaptos
# quase não varia entre seções e deixaria a sua taxa instável).
FONTES_REGRESSAO: tuple[tuple[str, str, str], ...] = (
    ("outros_t1", "fonte_outros_t1", "votos dos demais candidatos no 1º turno"),
    (
        "comparecimento",
        "fonte_abstencoes + fonte_aptos",
        "variação do comparecimento (queda das abstenções e variação de aptos)",
    ),
    ("brancos", "fonte_brancos", "queda dos votos brancos"),
    ("nulos", "fonte_nulos", "queda dos votos nulos"),
)

RESSALVAS = [
    "O balanço das fontes é exato, mas vale para o conjunto dos finalistas.",
    "A divisão de cada fonte entre os finalistas é uma estimativa estatística "
    "(regressão ecológica entre seções), não uma contagem: o voto é secreto e os "
    "dados são agregados por seção.",
    "A estimativa supõe que cada fonte se dividiu na mesma proporção em todas as "
    "seções do escopo; taxas fora de 0–100% indicam que essa hipótese não se sustenta.",
    "Fontes são líquidas: um eleitor que votou em branco no 1º turno e se absteve no "
    "2º não aparece como movimento.",
]


def _taxas(x: NDArray[np.float64], y: NDArray[np.float64]) -> tuple[Any, Any, float | None]:
    """OLS sem intercepto com covariância HC1. Devolve (beta, erro-padrão, R²)."""
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    resid = y - x @ beta
    n, k = x.shape
    xtx_inv = np.linalg.pinv(x.T @ x)
    meio = (x * resid[:, None] ** 2).T @ x
    cov = xtx_inv @ meio @ xtx_inv * n / max(n - k, 1)
    se = np.sqrt(np.clip(np.diag(cov), 0, None))
    sst = float(np.sum((y - y.mean()) ** 2))
    r2 = 1 - float(np.sum(resid**2)) / sst if sst > 0 else None
    return beta, se, r2


def _taxas_limitadas(x: NDArray[np.float64], y: NDArray[np.float64]) -> Any:
    """Mínimos quadrados com cada taxa limitada a [0, 1]. Com dois finalistas
    e balanço sem resíduo, as taxas limitadas também somam 100% por fonte."""
    escala = np.abs(x).max(axis=0)
    escala[escala == 0] = 1.0
    r = lsq_linear(x / escala, y, bounds=(0.0, escala), method="bvls")
    return r.x / escala


def comparar_turnos(
    con: duckdb.DuckDBPyConnection, where: str = "TRUE", params: list[Any] | None = None
) -> ComparativoTurnos:
    """Balanço e transferência estimada nas seções do escopo `where`
    (cláusula sobre `mart_comparativo_secao`)."""
    params = params or []
    fin = con.execute(
        "SELECT nr_votavel, coalesce(nm_urna, nm_votavel), sg_partido FROM dim_votavel "
        "WHERE finalista AND nr_turno = 1 ORDER BY qt_votos_total DESC"
    ).fetchall()
    comparavel = (
        f"({where}) AND qt_comparecimento_t1 IS NOT NULL AND qt_comparecimento_t2 IS NOT NULL"
    )
    # Totais e balanço: todas as seções do escopo, para bater com os totais
    # oficiais. A regressão usa só as seções comparáveis e regulares.

    somas = [f"count(*) FILTER (WHERE {comparavel})"]
    for m in ("aptos", "comparecimento", "abstencoes", "brancos", "nulos"):
        somas += [f"coalesce(sum(qt_{m}_t1), 0)", f"coalesce(sum(qt_{m}_t2), 0)"]
    somas += [f"coalesce(sum({col}), 0)" for _, col, _ in FONTES_BALANCO]
    for nr, *_ in fin:
        somas += [f"coalesce(sum(votos_{int(nr)}_t1), 0)", f"coalesce(sum(votos_{int(nr)}_t2), 0)"]
    r = con.execute(
        f"SELECT {', '.join(somas)}, count(*) FROM mart_comparativo_secao WHERE {where}",
        [*params, *params] if params else [],
    ).fetchone()
    v = [int(x) for x in (r or [0] * (len(somas) + 1))]
    n, n_total = v[0], v[-1]
    tot = {}
    for i, m in enumerate(("aptos", "comparecimento", "abstencoes", "brancos", "nulos")):
        t1, t2 = v[1 + 2 * i], v[2 + 2 * i]
        tot[m] = TotalTurnos(t1=t1, t2=t2, diferenca=t2 - t1)
    base = 11
    fontes = [
        FonteVotos(fonte=k, descricao=d, votos=v[base + i])
        for i, (k, _, d) in enumerate(FONTES_BALANCO)
    ]
    base += len(FONTES_BALANCO)
    votos_fin = {int(nr): (v[base + 2 * i], v[base + 2 * i + 1]) for i, (nr, *_) in enumerate(fin)}

    # Regressão ecológica nas seções comparáveis e regulares do escopo
    k = len(FONTES_REGRESSAO)
    dados: dict[str, Any] = {}
    if fin:
        exprs = ", ".join(f"{col} AS x{i}" for i, (_, col, _) in enumerate(FONTES_REGRESSAO))
        ys = ", ".join(f"delta_{int(nr)} AS y{j}" for j, (nr, *_) in enumerate(fin))
        dados = con.execute(
            f"SELECT {exprs}, {ys} FROM mart_comparativo_secao "
            f"WHERE {comparavel} AND situacao_reconciliacao = 'normal'",
            params,
        ).fetchnumpy()
    estimar = bool(dados) and len(dados["x0"]) >= N_MIN_ESTIMATIVA
    ressalvas = list(RESSALVAS)
    finalistas = []
    if estimar:
        x = np.column_stack([np.asarray(dados[f"x{i}"], dtype=float) for i in range(k)])
        totais_fonte = x.sum(axis=0)
    else:
        ressalvas.append(
            f"Menos de {N_MIN_ESTIMATIVA} seções comparáveis no escopo: "
            "transferência por candidato não estimada."
        )
    for j, (nr, nome, partido) in enumerate(fin):
        t1, t2 = votos_fin[int(nr)]
        transf: list[TransferenciaEstimada] = []
        r2: float | None = None
        if estimar:
            y = np.asarray(dados[f"y{j}"], dtype=float)
            beta, se, r2 = _taxas(x, y)
            limitada = _taxas_limitadas(x, y)
            for i, (chave, _, desc) in enumerate(FONTES_REGRESSAO):
                b = float(beta[i])
                bl = float(limitada[i])
                transf.append(
                    TransferenciaEstimada(
                        fonte=chave,
                        descricao=desc,
                        votos_fonte=round(float(totais_fonte[i])),
                        pct_para_candidato=round(100 * b, 1),
                        ic95_inferior_pct=round(100 * (b - Z_95 * float(se[i])), 1),
                        ic95_superior_pct=round(100 * (b + Z_95 * float(se[i])), 1),
                        votos_estimados=round(b * float(totais_fonte[i])),
                        plausivel=-FOLGA_PLAUSIVEL <= b <= 1 + FOLGA_PLAUSIVEL,
                        pct_limitada_0_100=round(100 * bl, 1),
                        votos_estimados_limitada=round(bl * float(totais_fonte[i])),
                    )
                )
        finalistas.append(
            FinalistaComparativo(
                nr_votavel=int(nr),
                nm_votavel=str(nome),
                sg_partido=partido,
                votos_t1=t1,
                votos_t2=t2,
                ganho_votos=t2 - t1,
                r2_modelo=round(r2, 3) if r2 is not None else None,
                transferencias=transf,
            )
        )
    if any(not t.plausivel for f in finalistas for t in f.transferencias):
        ressalvas.append(
            "Há taxas estimadas fora de 0–100% neste escopo: a divisão livre dessas "
            "fontes é inconclusiva. A estimativa limitada a 0–100% é a alternativa "
            "possível, mas herda a mesma hipótese; o balanço exato continua valendo."
        )
    return ComparativoTurnos(
        secoes_no_escopo=n_total,
        secoes_comparaveis=n,
        aptos=tot["aptos"],
        comparecimento=tot["comparecimento"],
        abstencoes=tot["abstencoes"],
        brancos=tot["brancos"],
        nulos=tot["nulos"],
        votos_demais_candidatos_t1=fontes[0].votos,
        ganho_conjunto_finalistas=sum(t2 - t1 for t1, t2 in votos_fin.values()),
        fontes=fontes,
        finalistas=finalistas,
        estimativa_disponivel=estimar,
        ressalvas=ressalvas,
    )
