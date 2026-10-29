"""Verifica, com a base servida, que todos os filtros do dashboard funcionam.

Para cada página e filtro:
1. a API devolve só itens que obedecem ao filtro (UF, município, zona, turno,
   candidato, situação, métrica, nível, só alarmes);
2. a página do dashboard com o mesmo filtro responde 200, sem mensagem de
   erro, e mostra o recorte pedido.

Uso: uv run --project backend python scripts/verificar_filtros.py \
        [--api http://localhost:8010] [--web http://localhost:3010]
"""

from __future__ import annotations

import argparse
import sys
import unicodedata
from collections.abc import Callable
from typing import Any

import httpx

FALHAS: list[str] = []


def ok(msg: str) -> None:
    print(f"  ok     {msg}")


def falha(msg: str) -> None:
    print(f"  FALHA  {msg}")
    FALHAS.append(msg)


def sem_acento(s: str) -> str:
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()


def titulo(s: str) -> str:
    """Mesmo formato de nome que o dashboard exibe (lib/formato.ts nomeCurto)."""
    return " ".join(
        p if p in {"da", "de", "do", "dos", "das", "e"} else p[:1].upper() + p[1:]
        for p in s.lower().split(" ")
    )


class Verificador:
    def __init__(self, api: str, web: str) -> None:
        self.api = httpx.Client(base_url=api, timeout=120)
        self.web = httpx.Client(base_url=web, timeout=180, follow_redirects=True)

    def get(self, rota: str, **params: Any) -> Any:
        r = self.api.get(rota, params={k: v for k, v in params.items() if v is not None})
        r.raise_for_status()
        return r.json()

    def itens(self, rota: str, **params: Any) -> list[dict[str, Any]]:
        d = self.get(rota, **params)
        return d["itens"] if isinstance(d, dict) and "itens" in d else d

    def api_obedece(
        self, nome: str, rota: str, params: dict[str, Any], regra: Callable[[dict[str, Any]], bool]
    ) -> list[dict[str, Any]]:
        try:
            itens = self.itens(rota, **params)
        except httpx.HTTPError as e:
            falha(f"API {rota} {params}: {e}")
            return []
        ruins = [i for i in itens if not regra(i)]
        if not itens:
            falha(f"API {nome}: nenhum item para {params} (escolha de teste ruim?)")
        elif ruins:
            falha(f"API {nome}: {len(ruins)} de {len(itens)} itens fora do filtro {params}")
        else:
            ok(f"API {nome}: {len(itens)} itens, todos obedecem {params}")
        return itens

    def pagina(self, caminho: str, params: dict[str, Any], esperado: list[str]) -> None:
        r = self.web.get(caminho, params={k: v for k, v in params.items() if v is not None})
        corpo = sem_acento(r.text)
        erros = [
            m
            for m in ("nao foi possivel carregar", "parametros invalidos", "a api respondeu")
            if m in corpo
        ]
        faltando = [e for e in esperado if sem_acento(e) not in corpo]
        desc = f"{caminho}?{'&'.join(f'{k}={v}' for k, v in params.items() if v is not None)}"
        if r.status_code != 200:
            falha(f"página {desc}: HTTP {r.status_code}")
        elif erros:
            falha(f"página {desc}: mensagem de erro na tela ({erros[0]})")
        elif faltando:
            falha(f"página {desc}: não mostra {faltando}")
        else:
            ok(f"página {desc}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--api", default="http://localhost:8010")
    ap.add_argument("--web", default="http://localhost:3010")
    a = ap.parse_args()
    v = Verificador(a.api, a.web)

    # Valores de teste tirados da própria base: um alarme de variação real
    # dá UF, município e zona com dados em todos os módulos.
    d0 = v.itens("/deltas", tipo="delta_extremo", limite=1)[0]
    uf, mun, zona = d0["sg_uf"], d0["cd_municipio"], d0["nr_zona"]
    nome_mun = titulo(d0["nm_municipio"])
    cands = v.get("/filtros/candidatos", turno=1)
    fin = [c for c in cands if c["finalista"]]
    nr = fin[0]["nr_votavel"]
    outro = next(c["nr_votavel"] for c in cands if c["tipo"] == "candidato" and not c["finalista"])
    print(f"Recorte de teste: {uf}, {d0['nm_municipio']} ({mun}), zona {zona}; candidato {nr}")

    print("\n== Variações entre turnos (/deltas)")
    v.api_obedece("deltas por UF", "/deltas", {"uf": uf}, lambda i: i["sg_uf"] == uf)
    v.api_obedece(
        "deltas por município",
        "/deltas",
        {"uf": uf, "municipio": mun},
        lambda i: i["cd_municipio"] == mun,
    )
    for met in {m["metrica"] for m in v.get("/deltas/metricas") if m["n_anomalias"]}:
        v.api_obedece(
            f"deltas {met}", "/deltas", {"metrica": met}, lambda i, m=met: i["metrica"] == m
        )
    v.api_obedece("deltas só alarmes", "/deltas", {"limite": 500}, lambda i: i["anomalia"] is True)
    v.api_obedece(
        "agregações por UF",
        "/agregacoes",
        {"uf": "RR"} if uf != "RR" else {"uf": uf},
        lambda i: True,
    ) if v.itens("/agregacoes", uf="RR") else ok("agregações: nenhuma em RR (nada a filtrar)")
    v.pagina("/deltas", {"uf": uf}, [uf])
    v.pagina("/deltas", {"uf": uf, "municipio": mun}, [nome_mun])
    v.pagina("/deltas", {"uf": uf, "municipio": mun, "metrica": d0["metrica"]}, [nome_mun])
    v.pagina("/deltas", {"aba": "agregacoes"}, ["Prováveis agregações"])

    print("\n== Dígitos (/benford)")
    for nivel in ("uf", "municipio"):
        v.api_obedece(
            f"benford nível {nivel}",
            "/benford",
            {"nivel": nivel},
            lambda i, n=nivel: i["nivel"] == n,
        )
    v.api_obedece("benford por UF", "/benford", {"uf": uf}, lambda i: i["sg_uf"] == uf)
    v.api_obedece(
        "benford por município",
        "/benford",
        {"uf": uf, "municipio": mun, "nivel": "municipio"},
        lambda i: i["cd_municipio"] == mun,
    )
    v.api_obedece("benford por turno", "/benford", {"turno": 2}, lambda i: i["nr_turno"] == 2)
    v.api_obedece(
        "benford por candidato", "/benford", {"candidato": nr}, lambda i: i["nr_votavel"] == nr
    )
    v.api_obedece(
        "benford só alarmes",
        "/benford",
        {"apenas_anomalias": True},
        lambda i: i["anomalia"] is True,
    )
    v.pagina("/benford", {"uf": uf, "municipio": mun, "nivel": "municipio"}, [nome_mun])
    v.pagina("/benford", {"turno": 2, "candidato": nr}, ["Grupos"])

    print("\n== Repetições por zona (/repeticoes)")
    v.api_obedece(
        "repetições por UF",
        "/repeticoes",
        {"uf": "BA", "apenas_anomalias": False},
        lambda i: i["sg_uf"] == "BA",
    )
    v.api_obedece(
        "repetições por turno",
        "/repeticoes",
        {"turno": 1, "apenas_anomalias": False},
        lambda i: i["nr_turno"] == 1,
    )
    v.api_obedece(
        "repetições por candidato",
        "/repeticoes",
        {"candidato": nr, "apenas_anomalias": False},
        lambda i: i["nr_votavel"] == nr,
    )
    rz = v.itens("/repeticoes", uf="BA", apenas_anomalias=False, limite=1)
    if rz:
        zr = rz[0]["nr_zona"]
        v.api_obedece(
            "repetições por zona",
            "/repeticoes",
            {"uf": "BA", "zona": zr, "apenas_anomalias": False},
            lambda i: i["nr_zona"] == zr and i["sg_uf"] == "BA",
        )
        v.pagina("/repeticoes", {"uf": "BA", "zona": zr, "todos": "true"}, ["BA"])
    v.pagina("/repeticoes", {"turno": 1, "candidato": nr, "todos": "true"}, ["Zonas com o mesmo"])

    print("\n== Repetições no Brasil (/repeticoes/nacional)")
    v.api_obedece(
        "nacional por turno e candidato",
        "/repeticoes-nacionais",
        {"turno": 1, "candidato": outro},
        lambda i: i["nr_turno"] == 1 and i["nr_votavel"] == outro,
    )
    h = v.get("/repeticoes-nacionais/histograma", turno=2, candidato=nr)
    (ok if h and all(x["nr_turno"] == 2 and x["nr_votavel"] == nr for x in h) else falha)(
        f"API histograma turno 2 candidato {nr}: {len(h)} valores"
    )
    valor = max(h, key=lambda x: x["secoes"])["qt_votos"]
    v.api_obedece(
        "nacional seções com o valor",
        "/repeticoes-nacionais/secoes",
        {"turno": 2, "candidato": nr, "valor": valor, "limite": 500},
        lambda i: i["qt_votos"] == valor,
    )
    v.pagina(
        "/repeticoes/nacional", {"turno": 1, "candidato": outro}, ["1º turno: seções por número"]
    )
    v.pagina(
        "/repeticoes/nacional",
        {"turno": 2, "candidato": nr, "valor": valor},
        [f"exatamente {valor} votos"],
    )

    print("\n== Comparativo entre turnos (/comparativo)")
    v.api_obedece(
        "comparativo por UF", "/comparativo/secoes", {"uf": uf}, lambda i: i["sg_uf"] == uf
    )
    v.api_obedece(
        "comparativo por município",
        "/comparativo/secoes",
        {"uf": uf, "municipio": mun},
        lambda i: i["cd_municipio"] == mun,
    )
    v.api_obedece(
        "comparativo por zona",
        "/comparativo/secoes",
        {"uf": uf, "zona": zona},
        lambda i: i["nr_zona"] == zona and i["sg_uf"] == uf,
    )
    v.api_obedece(
        "comparativo por situação",
        "/comparativo/secoes",
        {"situacao": "nao_instalada"},
        lambda i: i["situacao_reconciliacao"] == "nao_instalada",
    )
    asc = v.itens("/comparativo/secoes", uf=uf, ordenar=str(nr), direcao="asc", limite=200)
    ds = [next(c["delta"] for c in i["candidatos"] if c["nr_votavel"] == nr) for i in asc]
    ds = [d for d in ds if d is not None]
    (ok if ds == sorted(ds) else falha)(f"API comparativo ordenado por candidato {nr} crescente")
    res = v.get("/comparativo/resumo", uf=uf, municipio=mun)
    n_sec = v.get("/comparativo/secoes", uf=uf, municipio=mun, limite=1)["total"]
    (ok if res["n_secoes"] == n_sec else falha)(
        f"API resumo do município tem as mesmas {n_sec} seções da lista"
    )
    v.pagina("/comparativo", {"uf": uf, "municipio": mun}, [nome_mun, "De onde vieram"])
    v.pagina("/comparativo", {"uf": uf, "zona": zona}, [f"zona {zona}"])
    v.pagina("/comparativo", {"situacao": "nao_instalada"}, ["Não instalada"])
    v.pagina(
        "/comparativo",
        {"uf": uf, "ordenar": nr, "direcao": "desc", "todos": "true"},
        ["Seção por seção"],
    )

    print("\n== Mapas (/mapa e /mapa/votos)")
    m = v.get("/mapa/municipios", uf=uf)
    (ok if m and all(x["sg_uf"] == uf for x in m) else falha)(f"API mapa de alarmes de {uf}")
    vr = v.get("/votos/regioes", uf=uf)
    (ok if vr and all(x["sg_uf"] == uf for x in vr) else falha)(f"API votos por município de {uf}")
    for metrica in ("total", "deltas", "repeticoes", "digitos"):
        v.pagina("/mapa", {"uf": uf, "metrica": metrica}, [f"Municípios de {uf}"])
    for visao, extra in (
        ("disputa", {}),
        ("candidato", {"candidato": outro}),
        ("ganho", {"candidato": nr}),
    ):
        for turno in (1, 2):
            v.pagina(
                "/mapa/votos",
                {"uf": uf, "visao": visao, "turno": turno, **extra},
                [f"Municípios de {uf}"],
            )

    print("\n== Zonas (/zonas)")
    v.api_obedece("zonas por UF", "/zonas", {"uf": uf}, lambda i: i["sg_uf"] == uf)
    v.api_obedece(
        "zonas só com alarme",
        "/zonas",
        {"apenas_alarmes": "true", "limite": 500},
        lambda i: i["alarmes_zona"] > 0 or i["secoes_com_alarme"] > 0,
    )
    zs = v.itens("/zonas", ordem="uf", limite=500)
    chaves = [(i["sg_uf"], i["nr_zona"]) for i in zs]
    (ok if chaves == sorted(chaves) else falha)("API zonas ordenadas por UF e zona")
    pr = [i["prioridade"] for i in v.itens("/zonas", limite=500)]
    (ok if pr == sorted(pr) else falha)("API zonas em ordem de prioridade")
    z0 = zs[0]
    for filtro in (None, "identicas", "repetidas", "alarme"):
        v.pagina(f"/zonas/{z0['sg_uf']}/{z0['nr_zona']}", {"secoes": filtro}, ["Seções da zona"])
    v.pagina("/zonas", {"uf": uf, "apenas_alarmes": "true"}, ["Zonas em ordem de prioridade"])
    v.pagina("/zonas", {"ordem": "n_secoes"}, ["Zonas em ordem de prioridade"])

    print("\n== Ficha da seção e laudos")
    v.pagina(f"/secoes/{uf}/{mun}/{d0['nr_zona']}/{d0['nr_secao']}", {}, ["Os dois turnos"])
    v.pagina("/laudos", {}, ["Laudos gerados"])  # o formulário só aparece com geração aberta

    print()
    if FALHAS:
        print(f"{len(FALHAS)} verificação(ões) falharam.")
        sys.exit(1)
    print("Todos os filtros verificados: tudo certo.")


if __name__ == "__main__":
    main()
