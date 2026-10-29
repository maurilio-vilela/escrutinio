"""Utilidades estatísticas compartilhadas pelo motor (T08).

Toda função aqui é pura (numpy/scipy), vetorizada e testada com valores
conhecidos. Nada neste módulo acessa o banco.
"""

from __future__ import annotations

import math
from typing import Final, Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import special, stats

FloatArray = NDArray[np.float64]

# Fator que torna o MAD um estimador consistente do desvio padrão sob normalidade.
K_MAD: Final = 1.4826


# --------------------------------------------------------------------- z-scores
def zscore(x: ArrayLike, media: ArrayLike, desvio: ArrayLike) -> FloatArray:
    """(x - média) / desvio; desvio <= 0 gera NaN."""
    x_, m_, d_ = (np.asarray(a, dtype=float) for a in (x, media, desvio))
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (x_ - m_) / d_
    return np.where(d_ > 0, z, np.nan)


def zscore_robusto(x: ArrayLike, mediana: ArrayLike, mad: ArrayLike) -> FloatArray:
    """(x - mediana) / (1,4826 × MAD). Resistente a contaminação por outliers."""
    return zscore(x, mediana, np.asarray(mad, dtype=float) * K_MAD)


def p_bilateral_normal(z: ArrayLike) -> FloatArray:
    """P(|Z| >= |z|) para Z ~ Normal(0, 1)."""
    return np.asarray(2.0 * stats.norm.sf(np.abs(np.asarray(z, dtype=float))), dtype=float)


def p_cauda_poisson(observado: ArrayLike, esperado: ArrayLike) -> FloatArray:
    """P(N >= observado) para N ~ Poisson(esperado).

    Usado como aproximação conservadora da cauda de uma soma de Bernoullis
    independentes (Poisson-binomial), cuja variância é menor que a da Poisson.
    """
    obs = np.asarray(observado, dtype=float)
    lam = np.asarray(esperado, dtype=float)
    return np.asarray(stats.poisson.sf(obs - 1, lam), dtype=float)


def benjamini_hochberg(p: ArrayLike) -> FloatArray:
    """q-values de Benjamini-Hochberg (controle da taxa de falsas descobertas).

    NaN é preservado e não conta como teste.
    """
    p_ = np.asarray(p, dtype=float)
    q = np.full_like(p_, np.nan)
    ok = ~np.isnan(p_)
    m = int(ok.sum())
    if m == 0:
        return q
    pv = p_[ok]
    ordem = np.argsort(pv)
    ranks = np.arange(1, m + 1)
    ajust = pv[ordem] * m / ranks
    ajust = np.minimum.accumulate(ajust[::-1])[::-1]
    saida = np.empty(m)
    saida[ordem] = np.clip(ajust, 0, 1)
    q[ok] = saida
    return q


# ----------------------------------------------------------------- beta-binomial
def betabinom_parametros(
    x: ArrayLike, n: ArrayLike, rho_min: float = 1e-6, rho_max: float = 0.5
) -> tuple[float, float, float, float]:
    """Ajuste por momentos de uma beta-binomial a contagens `x` em `n` tentativas.

    Retorna (alfa, beta, p, rho), com rho = correlação intra-classe
    (sobredispersão). rho -> 0 equivale à binomial.
    """
    x_ = np.asarray(x, dtype=float)
    n_ = np.asarray(n, dtype=float)
    ok = n_ > 0
    x_, n_ = x_[ok], n_[ok]
    if len(n_) == 0 or n_.sum() == 0:
        return (math.nan, math.nan, math.nan, math.nan)
    p = float(x_.sum() / n_.sum())
    p = min(max(p, 1e-6), 1 - 1e-6)
    if len(n_) < 2:
        rho = rho_min
    else:
        prop = x_ / n_
        var_obs = float(np.average((prop - p) ** 2, weights=n_))
        inv_n = float(np.average(1.0 / n_, weights=n_))
        base = p * (1 - p)
        rho = (var_obs / base - inv_n) / (1 - inv_n) if inv_n < 1 else rho_min
        rho = min(max(rho, rho_min), rho_max)
    soma = (1 - rho) / rho
    return (p * soma, (1 - p) * soma, p, rho)


def betabinom_logpmf(k: ArrayLike, n: ArrayLike, alfa: float, beta: float) -> FloatArray:
    """log P(X = k) para X ~ BetaBinomial(n, alfa, beta), com broadcast de k e n."""
    k_ = np.asarray(k, dtype=float)
    n_ = np.asarray(n, dtype=float)
    with np.errstate(invalid="ignore"):
        lp = (
            special.gammaln(n_ + 1)
            - special.gammaln(k_ + 1)
            - special.gammaln(n_ - k_ + 1)
            + special.betaln(k_ + alfa, n_ - k_ + beta)
            - special.betaln(alfa, beta)
        )
    return np.where((k_ >= 0) & (k_ <= n_), lp, -np.inf)


# ---------------------------------------------------------------------- Benford
def benford_esperado(digito: Literal[1, 2]) -> FloatArray:
    """Proporções esperadas pela Lei de Benford.

    1º dígito: d = 1..9 (9 valores). 2º dígito: d = 0..9 (10 valores).
    """
    if digito == 1:
        d = np.arange(1, 10)
        return np.log10(1 + 1 / d)
    k = np.arange(1, 10)
    return np.array([np.log10(1 + 1 / (10 * k + d)).sum() for d in range(10)])


BENFORD_2BL_MEDIA: Final = float((np.arange(10) * benford_esperado(2)).sum())  # ≈ 4,187
BENFORD_2BL_DP: Final = float(
    np.sqrt(((np.arange(10) - BENFORD_2BL_MEDIA) ** 2 * benford_esperado(2)).sum())
)

# Faixas de conformidade do MAD (Nigrini, 2012, "Benford's Law", cap. 7).
FAIXAS_MAD: Final[dict[int, tuple[float, float, float]]] = {
    1: (0.006, 0.012, 0.015),
    2: (0.008, 0.010, 0.012),
}


def mad_benford(freq_obs: ArrayLike, freq_esp: ArrayLike) -> FloatArray:
    """Desvio absoluto médio entre proporções observadas e esperadas (por linha)."""
    o = np.atleast_2d(np.asarray(freq_obs, dtype=float))
    e = np.atleast_2d(np.asarray(freq_esp, dtype=float))
    return np.asarray(np.abs(o - e).mean(axis=1), dtype=float)


def classificar_mad(mad: float, digito: int) -> str:
    a, b, c = FAIXAS_MAD[digito]
    if mad <= a:
        return "conformidade_proxima"
    if mad <= b:
        return "conformidade_aceitavel"
    if mad <= c:
        return "conformidade_marginal"
    return "nao_conformidade"


def qui_quadrado(contagens: ArrayLike, prop_esp: ArrayLike) -> tuple[FloatArray, FloatArray]:
    """Qui-quadrado de aderência por linha. Retorna (estatística, p-value)."""
    c = np.atleast_2d(np.asarray(contagens, dtype=float))
    n = c.sum(axis=1, keepdims=True)
    esp = n * np.asarray(prop_esp, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        chi2 = np.where(esp > 0, (c - esp) ** 2 / esp, 0.0).sum(axis=1)
    gl = c.shape[1] - 1
    return chi2, np.asarray(stats.chi2.sf(chi2, gl), dtype=float)


# ------------------------------------------------------------ textos para o laudo
def formatar_numero(x: float, casas: int = 0) -> str:
    """Formato pt-BR: 1.234.567,89."""
    s = f"{x:,.{casas}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def formatar_p(p: float) -> str:
    """p-value legível em pt-BR: '0,032', '1,2 × 10^-8' ou '< 10^-300'."""
    if p is None or math.isnan(p):
        return "não calculado"
    if p < 1e-300:
        return "< 10^-300"
    if p >= 0.001:
        return formatar_numero(p, 3)
    exp = math.floor(math.log10(p))
    mant = p / 10**exp
    return f"{formatar_numero(mant, 1)} × 10^{exp}"


_ESCALAS: Final = (
    (1e12, "trilhão", "trilhões"),
    (1e9, "bilhão", "bilhões"),
    (1e6, "milhão", "milhões"),
    (1e3, "mil", "mil"),
)


def raridade_texto(p: float) -> str:
    """Traduz um p-value em 'cerca de 1 em N', calculado aqui e não pelo LLM."""
    if p is None or math.isnan(p):
        return "não calculada"
    if p < 1e-300:  # inclui subnormais, cujo inverso estoura para infinito
        return "menor que 1 em 10^300"
    if p >= 0.5:
        return "evento comum (mais de 1 em 2)"
    n = 1 / p
    if n >= 1e15:
        return f"menor que 1 em 10^{math.floor(math.log10(n))}"
    for limite, sing, plur in _ESCALAS:
        if n >= limite:
            v = n / limite
            casas = 0 if v >= 10 else 1
            num = formatar_numero(v, casas)
            nome = sing if num in ("1", "1,0") else plur
            return f"cerca de 1 em {num} {nome}"
    return f"cerca de 1 em {formatar_numero(n, 0)}"
