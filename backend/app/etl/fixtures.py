"""Gerador de dados sintéticos no layout exato do TSE (2026).

Objetivo: permitir desenvolver e testar ETL, motor estatístico e API sem
depender do download real, com **anomalias plantadas e documentadas** em um
manifesto JSON. Os municípios usam nomes reais de RR e AC, mas códigos TSE
fictícios (prefixo 9), e os candidatos são fictícios.

Modelo gerador (resumo):
- aptos por seção ~ Normal(330, 70) truncada em [60, 480];
- comparecimento ~ Binomial(aptos, t), com t ~ Beta em torno da taxa da zona;
- votos do 1º turno ~ Multinomial com proporções Dirichlet hierárquicas
  (nacional -> zona -> seção), o que produz sobredispersão realista;
- 2º turno: votos dos eliminados migram para os finalistas com taxa de
  transferência própria de cada zona.

Linhas com zero votos são omitidas, como no arquivo real.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from app.etl.layout import (
    CANDIDATOS_COLUNAS,
    CSV_DELIM,
    CSV_ENCODING,
    DETALHE_COLUNAS,
    NR_VOTAVEL_BRANCO,
    NR_VOTAVEL_NULO,
    VOTACAO_COLUNAS,
    membro_csv_candidatos,
    membro_csv_detalhe,
    membro_csv_votacao,
    nome_zip_candidatos,
    nome_zip_detalhe,
    nome_zip_votacao,
)

ANO = 2026
DATAS_TURNO = {1: "04/10/2026", 2: "25/10/2026"}

# (nr_votavel, nome, share nacional esperado no 1º turno)
CANDIDATOS: tuple[tuple[int, str, float], ...] = (
    (10, "CANDIDATA ALFA (SINTETICO)", 0.42),
    (20, "CANDIDATO BETA (SINTETICO)", 0.40),
    (30, "CANDIDATA GAMA (SINTETICO)", 0.07),
    (40, "CANDIDATO DELTA (SINTETICO)", 0.05),
    (50, "CANDIDATA EPSILON (SINTETICO)", 0.04),
    (60, "CANDIDATO ZETA (SINTETICO)", 0.02),
)
FINALISTAS = (10, 20)
# nr do candidato -> (sigla, nome do partido), fictícios como os candidatos
PARTIDOS: dict[int, tuple[str, str]] = {
    10: ("PFA", "PARTIDO FICTICIO ALFA"),
    20: ("PFB", "PARTIDO FICTICIO BETA"),
    30: ("PFG", "PARTIDO FICTICIO GAMA"),
    40: ("PFD", "PARTIDO FICTICIO DELTA"),
    50: ("PFE", "PARTIDO FICTICIO EPSILON"),
    60: ("PFZ", "PARTIDO FICTICIO ZETA"),
}

# (UF, município, nº de seções, zonas). Zonas são numeradas dentro da UF e,
# como na realidade, uma zona pode cobrir mais de um município.
MUNICIPIOS: tuple[tuple[str, str, int, tuple[int, ...]], ...] = (
    ("RR", "BOA VISTA", 900, (1, 5)),
    ("RR", "ALTO ALEGRE", 120, (3,)),
    ("RR", "AMAJARI", 60, (3,)),
    ("RR", "BONFIM", 90, (4,)),
    ("RR", "CANTÁ", 160, (4,)),
    ("RR", "CARACARAÍ", 110, (2,)),
    ("RR", "CAROEBE", 70, (8,)),
    ("RR", "IRACEMA", 60, (2,)),
    ("RR", "MUCAJAÍ", 110, (6,)),
    ("RR", "NORMANDIA", 60, (4,)),
    ("RR", "PACARAIMA", 90, (7,)),
    ("RR", "RORAINÓPOLIS", 200, (8,)),
    ("RR", "SÃO JOÃO DA BALIZA", 70, (8,)),
    ("RR", "SÃO LUIZ", 60, (8,)),
    ("RR", "UIRAMUTÃ", 50, (7,)),
    ("AC", "RIO BRANCO", 1400, (1, 9, 10)),
    ("AC", "ACRELÂNDIA", 90, (2,)),
    ("AC", "ASSIS BRASIL", 50, (6,)),
    ("AC", "BRASILÉIA", 150, (6,)),
    ("AC", "BUJARI", 80, (9,)),
    ("AC", "CAPIXABA", 70, (3,)),
    ("AC", "CRUZEIRO DO SUL", 450, (4,)),
    ("AC", "EPITACIOLÂNDIA", 110, (6,)),
    ("AC", "FEIJÓ", 200, (5,)),
    ("AC", "JORDÃO", 40, (8,)),
    ("AC", "MÂNCIO LIMA", 120, (4,)),
    ("AC", "MANOEL URBANO", 60, (5,)),
    ("AC", "MARECHAL THAUMATURGO", 90, (4,)),
    ("AC", "PLÁCIDO DE CASTRO", 120, (3,)),
    ("AC", "PORTO ACRE", 100, (9,)),
    ("AC", "PORTO WALTER", 60, (4,)),
    ("AC", "RODRIGUES ALVES", 100, (4,)),
    ("AC", "SANTA ROSA DO PURUS", 40, (8,)),
    ("AC", "SENA MADUREIRA", 250, (8,)),
    ("AC", "SENADOR GUIOMARD", 150, (3,)),
    ("AC", "TARAUACÁ", 220, (5,)),
    ("AC", "XAPURI", 110, (7,)),
)


@dataclass
class Secao:
    uf: str
    cd_municipio: int
    nm_municipio: str
    zona: int
    secao: int
    local: int
    aptos: int
    aptos_t2: int | None = None  # difere de `aptos` só quando há agregação no 2º turno
    # votos[turno] = dict nr_votavel -> qt (inclui 95 e 96); ausente = seção não existe
    votos: dict[int, dict[int, int]] = field(default_factory=dict)


@dataclass
class AnomaliaPlantada:
    id: str
    tipo: str
    descricao: str
    turno: int | None
    secoes: list[dict[str, Any]]
    detalhes: dict[str, Any]


def _chave(s: Secao) -> dict[str, Any]:
    return {
        "sg_uf": s.uf,
        "cd_municipio": s.cd_municipio,
        "nr_zona": s.zona,
        "nr_secao": s.secao,
    }


class GeradorFixtures:
    def __init__(self, seed: int = 2026, escala: float = 1.0) -> None:
        self.rng = np.random.default_rng(seed)
        self.seed = seed
        self.escala = escala
        self.secoes: list[Secao] = []
        self.anomalias: list[AnomaliaPlantada] = []

    # ------------------------------------------------------------------ base
    def _gerar_geografia(self) -> None:
        cod = {"RR": 90000, "AC": 91000}
        proximo_secao: dict[tuple[str, int], int] = {}
        proximo_local: dict[tuple[str, int], int] = {}
        for uf, nome, n, zonas in MUNICIPIOS:
            cod[uf] += 10
            cd_mun = cod[uf]
            n_secoes = max(10, round(n * self.escala))
            for i in range(n_secoes):
                zona = zonas[i % len(zonas)]
                k = (uf, zona)
                proximo_secao[k] = proximo_secao.get(k, 0) + 1
                nr_secao = proximo_secao[k]
                if nr_secao % 8 == 1:
                    proximo_local[k] = proximo_local.get(k, 1000) + 1
                aptos = int(np.clip(round(self.rng.normal(330, 70)), 60, 480))
                self.secoes.append(Secao(uf, cd_mun, nome, zona, nr_secao, proximo_local[k], aptos))

    def _gerar_votos(self) -> None:
        rng = self.rng
        nums = np.array([c[0] for c in CANDIDATOS])
        base = np.array([c[2] for c in CANDIDATOS])
        base = base / base.sum()
        zonas = sorted({(s.uf, s.zona) for s in self.secoes})
        p_zona = {z: rng.dirichlet(base * 60) for z in zonas}
        t_zona = {z: float(np.clip(rng.normal(0.80, 0.04), 0.6, 0.93)) for z in zonas}
        transf_zona = {z: float(rng.beta(5, 5)) for z in zonas}
        idx_a, idx_b = (int(np.where(nums == f)[0][0]) for f in FINALISTAS)

        for s in self.secoes:
            z = (s.uf, s.zona)
            # ---- 1º turno
            t1 = rng.beta(t_zona[z] * 300, (1 - t_zona[z]) * 300)
            comp1 = int(rng.binomial(s.aptos, t1))
            p_sec = rng.dirichlet(p_zona[z] * 400)
            br, nu = float(rng.beta(4, 196)), float(rng.beta(6, 194))
            probs = np.concatenate([[br, nu], (1 - br - nu) * p_sec])
            v1 = rng.multinomial(comp1, probs)
            s.votos[1] = {NR_VOTAVEL_BRANCO: int(v1[0]), NR_VOTAVEL_NULO: int(v1[1])}
            s.votos[1].update({int(n): int(q) for n, q in zip(nums, v1[2:], strict=True)})

            # ---- 2º turno
            t2 = float(np.clip(t1 + rng.normal(-0.005, 0.015), 0.3, 0.99))
            comp2 = int(rng.binomial(s.aptos, t2))
            outros = p_sec.sum() - p_sec[idx_a] - p_sec[idx_b]
            transf = float(np.clip(transf_zona[z] + rng.normal(0, 0.05), 0.05, 0.95))
            pa = p_sec[idx_a] + transf * outros * 0.9
            pb = p_sec[idx_b] + (1 - transf) * outros * 0.9
            pa, pb = rng.dirichlet(np.array([pa, pb]) / (pa + pb) * 400)
            br2, nu2 = float(rng.beta(3, 197)), float(rng.beta(5, 195))
            v2 = rng.multinomial(comp2, [br2, nu2, (1 - br2 - nu2) * pa, (1 - br2 - nu2) * pb])
            s.votos[2] = {
                NR_VOTAVEL_BRANCO: int(v2[0]),
                NR_VOTAVEL_NULO: int(v2[1]),
                FINALISTAS[0]: int(v2[2]),
                FINALISTAS[1]: int(v2[3]),
            }

    # ------------------------------------------------------------- anomalias
    def _secoes_de(self, uf: str, municipio: str, zona: int | None = None) -> list[Secao]:
        return [
            s
            for s in self.secoes
            if s.uf == uf and s.nm_municipio == municipio and (zona is None or s.zona == zona)
        ]

    def _plantar_repeticao(
        self, aid: str, uf: str, mun: str, zona: int, cand: int, valor: int, n: int, doador: int
    ) -> None:
        """Força `n` seções da zona a terem exatamente `valor` votos para `cand`
        no 1º turno, compensando no candidato `doador` (total preservado)."""
        alvo = []
        for s in self._secoes_de(uf, mun, zona):
            v = s.votos[1]
            diff = valor - v[cand]
            if diff != 0 and v[doador] - diff >= 0:
                alvo.append(s)
            if len(alvo) == n:
                break
        for s in alvo:
            v = s.votos[1]
            v[doador] -= valor - v[cand]
            v[cand] = valor
        self.anomalias.append(
            AnomaliaPlantada(
                aid,
                "repeticao",
                f"{len(alvo)} seções da zona {zona} ({mun}/{uf}) com exatamente "
                f"{valor} votos para o candidato {cand} no 1º turno.",
                1,
                [_chave(s) for s in alvo],
                {"nr_votavel": cand, "qt_votos": valor, "nr_zona": zona, "sg_uf": uf},
            )
        )

    def _plantar_delta_abstencao(self, aid: str, uf: str, mun: str, n: int) -> None:
        """No 2º turno, quase todos os aptos comparecem (abstenção ~1%); os votos
        extras vão para o finalista 10. Usa as seções de maior abstenção no 1º
        turno, para que a queda seja extrema (~25 pontos percentuais)."""
        candidatas = self._secoes_de(uf, mun)
        alvo = sorted(candidatas, key=lambda s: sum(s.votos[1].values()) / s.aptos)[:n]
        for s in alvo:
            v = s.votos[2]
            extra = (s.aptos - 2) - sum(v.values())
            if extra > 0:
                v[FINALISTAS[0]] += extra
        self.anomalias.append(
            AnomaliaPlantada(
                aid,
                "delta_abstencao",
                f"{len(alvo)} seções de {mun}/{uf} (as de maior abstenção no 1º turno) com "
                "abstenção caindo para ~1% no 2º turno (votos extras para o candidato 10).",
                2,
                [_chave(s) for s in alvo],
                {"metrica": "taxa_abstencao"},
            )
        )

    def _plantar_salto_zero(self, aid: str, uf: str, mun: str, n: int) -> None:
        """Seção com comparecimento zero no 1º turno e normal no 2º, mesmos aptos."""
        alvo = self._secoes_de(uf, mun)[10 : 10 + n]
        for s in alvo:
            s.votos[1] = dict.fromkeys(s.votos[1], 0)
        self.anomalias.append(
            AnomaliaPlantada(
                aid,
                "salto_zero",
                f"{len(alvo)} seções de {mun}/{uf} com 0 votos no 1º turno e votação "
                "normal no 2º, com o mesmo número de aptos.",
                None,
                [_chave(s) for s in alvo],
                {"metrica": "qt_comparecimento"},
            )
        )

    def _plantar_agregacao(self, aid: str, uf: str, mun: str, zona: int, pares: int) -> None:
        """No 2º turno, seções pequenas são agregadas à seção vizinha (somando aptos
        e votos), como o TSE faz. É o caso benigno que NÃO deve virar anomalia."""
        secs = self._secoes_de(uf, mun, zona)
        envolvidas = []
        for i in range(pares):
            hospede, agregada = secs[20 + 2 * i], secs[21 + 2 * i]
            hospede.aptos_t2 = hospede.aptos + agregada.aptos
            for k, q in agregada.votos[2].items():
                hospede.votos[2][k] = hospede.votos[2].get(k, 0) + q
            del agregada.votos[2]
            envolvidas.append({"hospede": _chave(hospede), "agregada": _chave(agregada)})
        self.anomalias.append(
            AnomaliaPlantada(
                aid,
                "agregacao_benigna",
                f"{pares} pares de seções em {mun}/{uf} zona {zona}: no 2º turno a "
                "seção agregada some e a hospedeira soma aptos e votos.",
                2,
                [e["hospede"] for e in envolvidas] + [e["agregada"] for e in envolvidas],
                {"pares": envolvidas, "esperado": "provavel_agregacao"},
            )
        )

    def _plantar_benford(self, aid: str, uf: str, mun: str, cand: int) -> None:
        """Arredonda os votos de `cand` para múltiplos de 5 em todo o município:
        o 2º dígito passa a ser só 0 ou 5."""
        alvo = self._secoes_de(uf, mun)
        for s in alvo:
            v = s.votos[1]
            novo = int(5 * round(v[cand] / 5))
            if sum(v.values()) - v[cand] + novo <= s.aptos:
                v[cand] = novo
        self.anomalias.append(
            AnomaliaPlantada(
                aid,
                "benford_2bl",
                f"Votos do candidato {cand} em {mun}/{uf} (1º turno) arredondados para "
                "múltiplos de 5: 2º dígito concentrado em 0 e 5.",
                1,
                [],
                {
                    "nivel": "municipio",
                    "cd_municipio": alvo[0].cd_municipio,
                    "nr_votavel": cand,
                    "digito": 2,
                },
            )
        )

    def _plantar_repeticao_nacional(
        self, aid: str, cand: int, doador: int, por_zona: int, n_max: int
    ) -> None:
        """Mesmo número de votos para `cand` no 2º turno em seções espalhadas por
        todas as zonas (até `por_zona` em cada), perto do valor mais comum, para
        não criar variações extremas nem aglomerados locais."""
        valores = sorted(s.votos[2][cand] for s in self.secoes if 2 in s.votos)
        valor = valores[len(valores) // 2] + 3
        alvo: list[Secao] = []
        usadas: dict[tuple[str, int], int] = {}
        for s in self.secoes:
            if 2 not in s.votos or len(alvo) >= n_max:
                continue
            v = s.votos[2]
            diff = valor - v[cand]
            chave_zona = (s.uf, s.zona)
            if (
                1 <= abs(diff) <= 6
                and v[doador] - diff >= 0
                and usadas.get(chave_zona, 0) < por_zona
            ):
                usadas[chave_zona] = usadas.get(chave_zona, 0) + 1
                alvo.append(s)
        for s in alvo:
            v = s.votos[2]
            v[doador] -= valor - v[cand]
            v[cand] = valor
        self.anomalias.append(
            AnomaliaPlantada(
                aid,
                "repeticao_nacional",
                f"{len(alvo)} seções de {len(usadas)} zonas com exatamente {valor} votos "
                f"para o candidato {cand} no 2º turno.",
                2,
                [_chave(s) for s in alvo],
                {"nr_votavel": cand, "qt_votos": valor, "n_zonas": len(usadas)},
            )
        )

    def _plantar_biometria(self, aid: str, uf: str, zona: int, n: int, taxa: float) -> None:
        """No 2º turno, `n` seções da zona com `taxa` dos eleitores liberados
        sem biometria (o normal é ~5%). Não altera votos."""
        alvo = [s for s in self.secoes if s.uf == uf and s.zona == zona and 2 in s.votos][:n]
        self.biometria_plantada = {(s.uf, s.cd_municipio, s.zona, s.secao): taxa for s in alvo}
        self.anomalias.append(
            AnomaliaPlantada(
                aid,
                "biometria",
                f"{len(alvo)} seções da zona {zona} ({uf}) com {taxa:.0%} dos eleitores "
                "liberados sem biometria no 2º turno (normal: ~5%).",
                2,
                [_chave(s) for s in alvo],
                {"sg_uf": uf, "nr_zona": zona, "taxa": taxa},
            )
        )

    def _plantar_resultado_copiado(self, aid: str, uf: str, zona: int, pares: int) -> None:
        """No 2º turno, `pares` seções da zona recebem exatamente os votos dos
        dois finalistas de outra seção parecida (até 6 votos de diferença em
        cada um), compensando nos nulos. Cada valor aparece só duas vezes: o
        teste valor a valor não vê, o teste por zona sim."""
        a, b = FINALISTAS
        livres = [s for s in self.secoes if s.uf == uf and s.zona == zona and 2 in s.votos]
        usadas: set[int] = set()
        copias: list[tuple[Secao, Secao]] = []
        for i, origem in enumerate(livres):
            if len(copias) >= pares or i in usadas:
                continue
            vo = origem.votos[2]
            for j in range(i + 1, len(livres)):
                if j in usadas:
                    continue
                vd = livres[j].votos[2]
                da, db = vo[a] - vd[a], vo[b] - vd[b]
                if 1 <= abs(da) <= 6 and 1 <= abs(db) <= 6 and vd[NR_VOTAVEL_NULO] - da - db >= 0:
                    usadas.update((i, j))
                    copias.append((origem, livres[j]))
                    break
        for origem, destino in copias:
            vo, vd = origem.votos[2], destino.votos[2]
            vd[NR_VOTAVEL_NULO] -= (vo[a] - vd[a]) + (vo[b] - vd[b])
            vd[a], vd[b] = vo[a], vo[b]
        self.anomalias.append(
            AnomaliaPlantada(
                aid,
                "resultado_identico",
                f"{len(copias)} seções da zona {zona} ({uf}) com os votos dos dois finalistas "
                "copiados de outra seção da mesma zona no 2º turno.",
                2,
                [_chave(s) for par in copias for s in par],
                {"sg_uf": uf, "nr_zona": zona, "pares": len(copias)},
            )
        )

    def _plantar_anomalias(self) -> None:
        self._plantar_repeticao("A1", "RR", "MUCAJAÍ", 6, 20, 114, 15, 10)
        self._plantar_repeticao("A2", "AC", "RIO BRANCO", 9, 30, 45, 8, 20)
        self._plantar_delta_abstencao("A3", "AC", "FEIJÓ", 6)
        self._plantar_salto_zero("A4", "RR", "RORAINÓPOLIS", 2)
        self._plantar_agregacao("A5", "RR", "BOA VISTA", 1, 4)
        self._plantar_benford("A6", "RR", "CANTÁ", 10)
        self._plantar_repeticao_nacional("A7", 20, NR_VOTAVEL_NULO, por_zona=4, n_max=72)
        self._plantar_biometria("A8", "RR", 7, 5, 0.40)
        self._plantar_resultado_copiado("A9", "AC", 8, 8)

    # ------------------------------------------------------------------ saída
    def gerar(self) -> None:
        self._gerar_geografia()
        self._gerar_votos()
        if self.escala >= 0.5:
            self._plantar_anomalias()

    def _linhas_comuns(self, s: Secao, turno: int) -> dict[str, Any]:
        return {
            "DT_GERACAO": "26/10/2026",
            "HH_GERACAO": "12:00:00",
            "ANO_ELEICAO": ANO,
            "CD_TIPO_ELEICAO": 2,
            "NM_TIPO_ELEICAO": "Eleição Ordinária",
            "NR_TURNO": turno,
            "CD_ELEICAO": 9001 if turno == 1 else 9002,
            "DS_ELEICAO": "Eleição Geral Federal 2026 (SINTETICO)",
            "DT_ELEICAO": DATAS_TURNO[turno],
            "TP_ABRANGENCIA": "F",
            "SG_UF": s.uf,
            "SG_UE": "BR",
            "NM_UE": "BRASIL",
            "CD_MUNICIPIO": s.cd_municipio,
            "NM_MUNICIPIO": s.nm_municipio,
            "NR_ZONA": s.zona,
            "NR_SECAO": s.secao,
            "NR_LOCAL_VOTACAO": s.local,
            "NM_LOCAL_VOTACAO": f"ESCOLA SINTETICA {s.local}",
            "DS_LOCAL_VOTACAO_ENDERECO": f"RUA FICTICIA, {s.local}",
        }

    def linhas_votacao(self) -> list[dict[str, Any]]:
        nomes = {c[0]: c[1] for c in CANDIDATOS}
        nomes[NR_VOTAVEL_BRANCO] = "VOTO BRANCO"
        nomes[NR_VOTAVEL_NULO] = "VOTO NULO"
        linhas = []
        for turno in (1, 2):
            for s in self.secoes:
                if turno not in s.votos:
                    continue
                comum = self._linhas_comuns(s, turno)
                for nr, qt in s.votos[turno].items():
                    if qt == 0:  # o TSE omite linhas com zero votos
                        continue
                    linhas.append(
                        comum
                        | {
                            "CD_CARGO": 1,
                            "DS_CARGO": "Presidente",
                            "NR_VOTAVEL": nr,
                            "NM_VOTAVEL": nomes[nr],
                            "QT_VOTOS": qt,
                            "SQ_CANDIDATO": -1 if nr in (95, 96) else 900000000 + nr,
                        }
                    )
        # Linhas de outro cargo, para exercitar o filtro CD_CARGO = 1 do ETL.
        for s in self.secoes[:50]:
            linhas.append(
                self._linhas_comuns(s, 1)
                | {
                    "CD_CARGO": 3,
                    "DS_CARGO": "Governador",
                    "NR_VOTAVEL": 77,
                    "NM_VOTAVEL": "GOVERNADOR FICTICIO",
                    "QT_VOTOS": 99,
                    "SQ_CANDIDATO": 900000077,
                }
            )
        return linhas

    def linhas_detalhe(self) -> list[dict[str, Any]]:
        modelos = [(2015, "UE 2015"), (2020, "UE 2020"), (2022, "UE 2022")]
        linhas = []
        for turno in (1, 2):
            for s in self.secoes:
                if turno not in s.votos:
                    continue
                v = s.votos[turno]
                aptos = s.aptos_t2 if (turno == 2 and s.aptos_t2) else s.aptos
                comp = sum(v.values())
                br, nu = v[NR_VOTAVEL_BRANCO], v[NR_VOTAVEL_NULO]
                modelo = modelos[(s.secao + s.zona) % 3]
                hh = 17 + (s.secao % 3)
                linhas.append(
                    self._linhas_comuns(s, turno)
                    | {
                        "CD_CARGO": 1,
                        "DS_CARGO": "Presidente",
                        "QT_APTOS": aptos,
                        "QT_COMPARECIMENTO": comp,
                        "QT_ABSTENCOES": aptos - comp,
                        "QT_VOTOS_NOMINAIS": comp - br - nu,
                        "QT_VOTOS_BRANCOS": br,
                        "QT_VOTOS_NULOS": nu,
                        "QT_VOTOS_LEGENDA": 0,
                        "QT_VOTOS_ANULADOS_APU_SEP": 0,
                        "DT_RECEBIMENTO_BU_HOR_TSE": (
                            f"{DATAS_TURNO[turno]} {hh}:{s.secao % 60:02d}:00"
                        ),
                        "DT_PRIM_TOT_PARCIAL_HOR_TSE": (
                            f"{DATAS_TURNO[turno]} {hh}:{s.secao % 60:02d}:30"
                        ),
                        "DS_ORIGEM_VOTO": "Urna Eletrônica",
                        "ST_SECAO_INSTALADA": "Sim",
                        "ST_SECAO_ANULADA": "Não",
                        "CD_MODELO_URNA": modelo[0],
                        "DS_MODELO_URNA": modelo[1],
                    }
                )
        return linhas

    def linhas_bu(self, turno: int) -> list[dict[str, Any]]:
        """Boletim de Urna sintético (só Presidente). Hora local: a urna abre às
        8h de Brasília; RR fica 1h atrás e AC, 2h. Encerramento perto das 17h,
        com uma parte das seções atrasada por fila, sem efeito no voto."""
        rng = np.random.default_rng(self.seed * 10 + turno)
        fuso = {"RR": 1, "AC": 2}
        agregadas = {}
        for a in self.anomalias:
            if a.tipo == "agregacao_benigna" and turno == 2:
                for par in a.detalhes["pares"]:
                    h, g = par["hospede"], par["agregada"]
                    agregadas[(h["sg_uf"], h["cd_municipio"], h["nr_zona"], h["nr_secao"])] = str(
                        g["nr_secao"]
                    )
        plantada = getattr(self, "biometria_plantada", {}) if turno == 2 else {}
        nomes = {c[0]: c[1] for c in CANDIDATOS}
        dia = {1: "2026-10-04", 2: "2026-10-25"}[turno]
        linhas = []
        for s in self.secoes:
            if turno not in s.votos:
                continue
            v = s.votos[turno]
            comp = sum(v.values())
            aptos = s.aptos_t2 if (turno == 2 and s.aptos_t2) else s.aptos
            f = fuso.get(s.uf, 0)
            atraso = rng.exponential(4.0)
            if rng.random() < (0.06 if turno == 2 else 0.03):
                atraso = rng.uniform(20, 110)
            enc = 17 * 60 + atraso - f * 60
            chave = (s.uf, s.cd_municipio, s.zona, s.secao)
            taxa = plantada.get(chave)
            biom = round(comp * taxa) if taxa else int(rng.binomial(comp, 0.05))
            comum = {
                "ANO_ELEICAO": ANO,
                "NR_TURNO": turno,
                "SG_UF": s.uf,
                "CD_MUNICIPIO": s.cd_municipio,
                "NM_MUNICIPIO": s.nm_municipio,
                "NR_ZONA": s.zona,
                "NR_SECAO": s.secao,
                "NR_LOCAL_VOTACAO": s.local,
                "CD_CARGO_PERGUNTA": 1,
                "DS_CARGO_PERGUNTA": "Presidente",
                "QT_APTOS": aptos,
                "QT_COMPARECIMENTO": comp,
                "QT_ABSTENCOES": aptos - comp,
                "DS_TIPO_URNA": "Apurada",
                "DS_SECOES_AGREGADAS": agregadas.get(chave, "#NULO#"),
                "DT_ABERTURA": f"{dia} {8 - f:02d}:00:01",
                "DT_ENCERRAMENTO": f"{dia} {int(enc // 60):02d}:{int(enc % 60):02d}:"
                f"{int((enc * 60) % 60):02d}",
                "QT_ELEI_BIOM_SEM_HABILITACAO": biom,
                "DT_EMISSAO_BU": f"{dia} {int(enc // 60):02d}:{int(enc % 60):02d}:59",
            }
            for nr, q in v.items():
                if q > 0:
                    linhas.append(
                        comum
                        | {
                            "NR_VOTAVEL": nr,
                            "NM_VOTAVEL": nomes.get(nr, "BRANCO" if nr == 95 else "NULO"),
                            "QT_VOTOS": q,
                        }
                    )
        return linhas

    def linhas_candidatos(self) -> list[dict[str, Any]]:
        linhas = []
        for turno in (1, 2):
            for nr, nome, _ in CANDIDATOS:
                if turno == 2 and nr not in FINALISTAS:
                    continue
                sg, nm = PARTIDOS[nr]
                linhas.append(
                    {
                        "ANO_ELEICAO": ANO,
                        "NR_TURNO": turno,
                        "CD_CARGO": 1,
                        "DS_CARGO": "PRESIDENTE",
                        "SQ_CANDIDATO": 900000000 + nr,
                        "NR_CANDIDATO": nr,
                        "NM_CANDIDATO": nome,
                        "NM_URNA_CANDIDATO": nome.removesuffix(" (SINTETICO)"),
                        "DS_SITUACAO_CANDIDATURA": "APTO",
                        "NR_PARTIDO": nr,
                        "SG_PARTIDO": sg,
                        "NM_PARTIDO": nm,
                        "NM_FEDERACAO": "#NULO",
                        "SG_FEDERACAO": "#NULO",
                        "NM_COLIGACAO": sg,
                        "DS_COMPOSICAO_COLIGACAO": sg,
                        "DS_SIT_TOT_TURNO": "#NULO",
                    }
                )
        return linhas

    def manifesto(self) -> dict[str, Any]:
        return {
            "fonte": "sintetico",
            "seed": self.seed,
            "escala": self.escala,
            "ano": ANO,
            "n_secoes": len(self.secoes),
            "candidatos": [{"nr_votavel": c[0], "nm_votavel": c[1]} for c in CANDIDATOS],
            "finalistas": list(FINALISTAS),
            "anomalias": [asdict(a) for a in self.anomalias],
        }


BU_COLUNAS = (
    "ANO_ELEICAO",
    "NR_TURNO",
    "SG_UF",
    "CD_MUNICIPIO",
    "NM_MUNICIPIO",
    "NR_ZONA",
    "NR_SECAO",
    "NR_LOCAL_VOTACAO",
    "CD_CARGO_PERGUNTA",
    "DS_CARGO_PERGUNTA",
    "QT_APTOS",
    "QT_COMPARECIMENTO",
    "QT_ABSTENCOES",
    "DS_TIPO_URNA",
    "NR_VOTAVEL",
    "NM_VOTAVEL",
    "QT_VOTOS",
    "DS_SECOES_AGREGADAS",
    "DT_ABERTURA",
    "DT_ENCERRAMENTO",
    "QT_ELEI_BIOM_SEM_HABILITACAO",
    "DT_EMISSAO_BU",
)


def _csv_bytes(colunas: tuple[str, ...], linhas: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(
        buf,
        fieldnames=colunas,
        delimiter=CSV_DELIM,
        quoting=csv.QUOTE_NONNUMERIC,
        lineterminator="\r\n",
    )
    w.writeheader()
    w.writerows(linhas)
    return buf.getvalue().encode(CSV_ENCODING)


def escrever_fixtures(destino: Path, seed: int = 2026, escala: float = 1.0) -> dict[str, Any]:
    """Gera os .zip no layout do TSE (votação, detalhe, candidaturas) e o manifesto."""
    destino.mkdir(parents=True, exist_ok=True)
    g = GeradorFixtures(seed=seed, escala=escala)
    g.gerar()
    with zipfile.ZipFile(destino / nome_zip_votacao(ANO), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(membro_csv_votacao(ANO), _csv_bytes(VOTACAO_COLUNAS, g.linhas_votacao()))
    with zipfile.ZipFile(destino / nome_zip_detalhe(ANO), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(membro_csv_detalhe(ANO), _csv_bytes(DETALHE_COLUNAS, g.linhas_detalhe()))
    pasta_bu = destino / "buweb"
    pasta_bu.mkdir(exist_ok=True)
    for turno in (1, 2):
        nome_bu = f"bweb_{turno}t_SINT_000000000000"
        with zipfile.ZipFile(pasta_bu / f"{nome_bu}.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{nome_bu}.csv", _csv_bytes(BU_COLUNAS, g.linhas_bu(turno)))
    with zipfile.ZipFile(destino / nome_zip_candidatos(ANO), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            membro_csv_candidatos(ANO), _csv_bytes(CANDIDATOS_COLUNAS, g.linhas_candidatos())
        )
    manifesto = g.manifesto()
    (destino / "manifesto_fixtures.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifesto


def matriz_votos(g: GeradorFixtures, turno: int, nr: int) -> NDArray[np.int64]:
    """Utilitário de teste: votos de `nr` em todas as seções presentes no turno."""
    return np.array([s.votos[turno].get(nr, 0) for s in g.secoes if turno in s.votos])
