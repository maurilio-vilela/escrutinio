"""Validador de grounding do laudo (T16).

Garante a regra de ouro na saída do LLM:
1. todo número citado no texto existe no JSON de entrada (com tolerância de
   arredondamento compatível com as casas decimais exibidas);
2. o texto não afirma fraude, manipulação ou adulteração (só em frases negadas).
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

# Números sempre permitidos: ordinais e contagens de uso corrente ("1º turno",
# "2 turnos", dígitos 0 a 9 dos testes de dígitos) e o ano da eleição.
SEMPRE_PERMITIDOS = frozenset({*range(0, 11), 2026})

_SUPERSCRITOS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")

# notação científica: "1,2 × 10^-8", "1,2 x 10-8", "10^-300", "1,2e-08"
_RE_CIENT = re.compile(
    r"(?<![\w.,])(?:(?:(\d+(?:[.,]\d+)?)\s*[×x*]\s*)?10\s*\^?\s*([-−]\s*\d+)"
    r"|(\d+(?:[.,]\d+)?)[eE]([-+]?\d+))(?![\w])"
)
_RE_HASH = re.compile(r"^[0-9a-fA-F]{16,}$")
_EXP_MAX = 300
_RE_NUM = re.compile(r"(?<![\w.,])[-−]?\d+(?:[.,]\d+)*")
_RE_TERMOS = re.compile(r"\b(fraud\w*|manipul\w*|adulter\w*|fraudad\w*)\b", re.IGNORECASE)
_RE_NEGACAO = re.compile(
    r"\b(não|nao|nem|sem|nenhum\w*|jamais|nunca|inexist\w*|descart\w*)\b", re.IGNORECASE
)


@dataclass
class NumeroTexto:
    trecho: str
    candidatos: list[float]
    tolerancia: float


@dataclass
class ResultadoGrounding:
    aprovado: bool
    numeros_verificados: int
    numeros_sem_lastro: list[str] = field(default_factory=list)
    frases_conclusivas: list[str] = field(default_factory=list)

    def problemas(self) -> str:
        linhas = []
        if self.numeros_sem_lastro:
            linhas.append(
                "- Números que não existem no JSON: " + ", ".join(self.numeros_sem_lastro) + "."
            )
        for f in self.frases_conclusivas:
            linhas.append(f'- Frase com afirmação conclusiva não permitida: "{f}"')
        return "\n".join(linhas)


def _casas(s: str) -> int:
    return len(s.split(",")[-1]) if "," in s else 0


def _interpretacoes(bruto: str) -> list[tuple[float, float]]:
    """Valores possíveis de um token numérico (pt-BR ou en) e a tolerância de cada um."""
    s = bruto.replace("−", "-")
    out: list[tuple[float, float]] = []
    if "," in s:  # pt-BR: ponto é milhar, vírgula é decimal
        v = s.replace(".", "").replace(",", ".")
        casas = len(v.split(".")[1])
        out.append((float(v), 0.5 * 10**-casas))
    elif "." in s:
        partes = s.split(".")
        if all(len(p) == 3 for p in partes[1:]):  # "6.270" (milhar) ou 6,27 em inglês
            out.append((float(s.replace(".", "")), 0.5))
        casas = len(partes[-1])
        if len(partes) == 2:
            out.append((float(s), 0.5 * 10**-casas))
    else:
        out.append((float(s), 0.5))
    if not out:  # identificador como "0.1.0" (versão): vale cada parte
        out = [(float(p), 0.5) for p in s.replace(",", ".").split(".") if p.lstrip("-")]
    return out


def extrair_numeros(texto: str) -> list[NumeroTexto]:
    texto = texto.translate(_SUPERSCRITOS)
    achados: list[NumeroTexto] = []
    ocupado: list[tuple[int, int]] = []
    for m in _RE_CIENT.finditer(texto):
        if m.group(2) is not None:
            mant_s, exp_s = m.group(1), m.group(2).replace(" ", "").replace("−", "-")
        else:
            mant_s, exp_s = m.group(3), m.group(4)
        mant = float(mant_s.replace(",", ".")) if mant_s else 1.0
        exp = int(exp_s)
        if abs(exp) > _EXP_MAX:
            continue
        casas = (
            len(mant_s.replace(",", ".").split(".")[1])
            if mant_s and "." in mant_s.replace(",", ".")
            else 0
        )
        valor = mant * 10.0**exp
        tol = 0.5 * 10.0 ** (exp - casas)
        achados.append(NumeroTexto(m.group(0), [valor], tol))
        ocupado.append(m.span())
    for m in _RE_NUM.finditer(texto):
        if any(a <= m.start() < b for a, b in ocupado):
            continue
        interp = _interpretacoes(m.group(0))
        achados.append(NumeroTexto(m.group(0), [v for v, _ in interp], max(t for _, t in interp)))
    return achados


def _numeros_json(obj: Any) -> Iterator[float]:
    if isinstance(obj, bool):
        return
    if isinstance(obj, int | float):
        if math.isfinite(obj):
            yield float(obj)
    elif isinstance(obj, str):
        if _RE_HASH.match(obj):  # hashes não são números citáveis
            return
        for n in extrair_numeros(obj):
            yield from n.candidatos
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _numeros_json(v)
    elif isinstance(obj, list | tuple):
        for v in obj:
            yield from _numeros_json(v)


def numeros_permitidos(dados: Any) -> list[float]:
    """Todos os números do JSON (inclusive os escritos dentro de textos) e suas
    magnitudes: "queda de 2.960.239" cita corretamente um valor −2960239."""
    brutos = set(_numeros_json(dados))
    valores = brutos | {abs(v) for v in brutos} | {float(x) for x in SEMPRE_PERMITIDOS}
    return sorted(valores)


def _tem_lastro(n: NumeroTexto, permitidos: list[float]) -> bool:
    import bisect

    for c in n.candidatos:
        for alvo in (c, abs(c)):
            tol = max(n.tolerancia, abs(alvo) * 1e-9)
            i = bisect.bisect_left(permitidos, alvo - tol)
            if i < len(permitidos) and permitidos[i] <= alvo + tol:
                return True
    return False


def _frases(texto: str) -> list[str]:
    return [f.strip() for f in re.split(r"(?<=[.!?])\s+|\n+", texto) if f.strip()]


def validar(texto: str, dados_entrada: Any) -> ResultadoGrounding:
    permitidos = numeros_permitidos(dados_entrada)
    numeros = extrair_numeros(texto)
    sem_lastro = [n.trecho for n in numeros if not _tem_lastro(n, permitidos)]
    conclusivas = [f for f in _frases(texto) if _RE_TERMOS.search(f) and not _RE_NEGACAO.search(f)]
    unicos = list(dict.fromkeys(sem_lastro))
    return ResultadoGrounding(
        aprovado=not unicos and not conclusivas,
        numeros_verificados=len(numeros),
        numeros_sem_lastro=unicos,
        frases_conclusivas=conclusivas,
    )
