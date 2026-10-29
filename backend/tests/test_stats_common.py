"""Testes das utilidades estatísticas com valores conhecidos (T08)."""

import math

import numpy as np
import pytest
from scipy import stats

from app.stats import common as c


def test_benford_esperado_valores_de_referencia() -> None:
    d1, d2 = c.benford_esperado(1), c.benford_esperado(2)
    assert d1.sum() == pytest.approx(1.0)
    assert d2.sum() == pytest.approx(1.0)
    assert d1[0] == pytest.approx(0.30103, abs=1e-5)
    assert d1[8] == pytest.approx(0.04576, abs=1e-5)
    assert d2[0] == pytest.approx(0.11968, abs=1e-5)
    assert d2[9] == pytest.approx(0.08500, abs=1e-5)
    assert pytest.approx(4.187, abs=1e-3) == c.BENFORD_2BL_MEDIA


def test_zscores() -> None:
    assert c.zscore([12.0], 10.0, 2.0)[0] == pytest.approx(1.0)
    assert math.isnan(c.zscore([1.0], 0.0, 0.0)[0])
    assert c.zscore_robusto([10 + 1.4826 * 3], 10, 1)[0] == pytest.approx(3.0)
    assert c.p_bilateral_normal([1.959964])[0] == pytest.approx(0.05, abs=1e-6)


def test_poisson_cauda() -> None:
    esperado = 1 - math.exp(-1) * (1 + 1 + 0.5)
    assert c.p_cauda_poisson([3], [1.0])[0] == pytest.approx(esperado)


def test_benjamini_hochberg() -> None:
    q = c.benjamini_hochberg([0.01, 0.04, 0.03, 0.005, np.nan])
    assert q[:4] == pytest.approx([0.02, 0.04, 0.04, 0.02])
    assert math.isnan(q[4])


def test_betabinom_logpmf_igual_scipy() -> None:
    k = np.arange(0, 31)
    ref = stats.betabinom.logpmf(k, 30, 2.5, 7.0)
    assert c.betabinom_logpmf(k, 30, 2.5, 7.0) == pytest.approx(ref)
    assert c.betabinom_logpmf([31], 30, 2.5, 7.0)[0] == -np.inf


def test_betabinom_recupera_parametros() -> None:
    rng = np.random.default_rng(0)
    p, rho = 0.4, 0.02
    soma = (1 - rho) / rho
    n = rng.integers(150, 350, size=20_000)
    x = stats.betabinom.rvs(n, p * soma, (1 - p) * soma, random_state=rng)
    _, _, p_hat, rho_hat = c.betabinom_parametros(x, n)
    assert p_hat == pytest.approx(p, abs=0.005)
    assert rho_hat == pytest.approx(rho, rel=0.15)


def test_betabinom_binomial_pura_tem_rho_minimo() -> None:
    rng = np.random.default_rng(1)
    n = np.full(5000, 300)
    x = rng.binomial(n, 0.3)
    *_, rho = c.betabinom_parametros(x, n)
    assert rho < 0.002


def test_qui_quadrado_igual_scipy() -> None:
    cont = np.array([[30, 18, 12, 10, 8, 7, 6, 5, 4]])
    esp = c.benford_esperado(1)
    chi2, p = c.qui_quadrado(cont, esp)
    ref = stats.chisquare(cont[0], esp * cont.sum())
    assert chi2[0] == pytest.approx(ref.statistic)
    assert p[0] == pytest.approx(ref.pvalue)


def test_mad_e_classificacao() -> None:
    esp = c.benford_esperado(2)
    assert c.mad_benford(esp, esp)[0] == pytest.approx(0.0)
    assert c.classificar_mad(0.005, 1) == "conformidade_proxima"
    assert c.classificar_mad(0.009, 2) == "conformidade_aceitavel"
    assert c.classificar_mad(0.011, 2) == "conformidade_marginal"
    assert c.classificar_mad(0.05, 2) == "nao_conformidade"


@pytest.mark.parametrize(
    ("p", "texto"),
    [
        (0.0321, "0,032"),
        (1.2e-8, "1,2 × 10^-8"),
        (0.0, "< 10^-300"),
        (3.6e-311, "< 10^-300"),
    ],
)
def test_formatar_p(p: float, texto: str) -> None:
    assert c.formatar_p(p) == texto


@pytest.mark.parametrize(
    ("p", "texto"),
    [
        (0.6, "evento comum (mais de 1 em 2)"),
        (0.01, "cerca de 1 em 100"),
        (1 / 2500, "cerca de 1 em 2,5 mil"),
        (1 / 83_000_000, "cerca de 1 em 83 milhões"),
        (1e-6, "cerca de 1 em 1,0 milhão"),
        (1e-20, "menor que 1 em 10^20"),
        (3.6e-311, "menor que 1 em 10^300"),
    ],
)
def test_raridade_texto(p: float, texto: str) -> None:
    assert c.raridade_texto(p) == texto


def test_formatar_numero_pt_br() -> None:
    assert c.formatar_numero(1234567.891, 2) == "1.234.567,89"
