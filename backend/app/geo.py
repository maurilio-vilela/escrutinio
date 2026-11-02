"""Malhas geográficas do IBGE e correspondência TSE → IBGE (T20).

As malhas (GeoJSON, qualidade mínima) e os nomes vêm das APIs públicas do
IBGE e ficam em cache em `data/geo/`. O TSE usa códigos de município próprios;
a correspondência é feita pelo nome normalizado (sem acentos e pontuação)
dentro da mesma UF. Os municípios sem par são informados na resposta.
"""

from __future__ import annotations

import difflib
import json
import logging
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger(__name__)

IBGE = "https://servicodados.ibge.gov.br/api"
URL_UFS_MALHA = (
    f"{IBGE}/v3/malhas/paises/BR?formato=application/vnd.geo%2Bjson&qualidade=minima"
    "&intrarregiao=UF"
)
URL_UFS = f"{IBGE}/v1/localidades/estados"


def url_malha_uf(uf: str) -> str:
    return (
        f"{IBGE}/v3/malhas/estados/{uf}?formato=application/vnd.geo%2Bjson"
        "&qualidade=minima&intrarregiao=municipio"
    )


def url_municipios_uf(uf: str) -> str:
    return f"{IBGE}/v1/localidades/estados/{uf}/municipios"


class ErroGeo(RuntimeError):
    """Não foi possível obter a malha do IBGE (sem rede e sem cache)."""


# Mudanças de nome que a similaridade de texto não resolve: (UF, nome TSE) -> nome IBGE.
ALIASES: dict[tuple[str, str], str] = {
    ("RN", "BOA SAUDE"): "JANUARIO CICCO",
    ("GO", "BOM JESUS"): "BOM JESUS DE GOIAS",
    ("RR", "SAO LUIZ"): "SAO LUIZ DO ANAUA",
}
LIMIAR_SIMILARIDADE = 0.85


def normalizar(nome: str) -> str:
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9 ]", " ", s.upper())
    return re.sub(r"\s+", " ", s).strip()


class FonteGeo:
    def __init__(self, cache: Path, client: httpx.Client | None = None) -> None:
        self.cache = cache
        self.client = client

    def _json(self, url: str, arquivo: str) -> Any:
        destino = self.cache / arquivo
        if destino.exists():
            return json.loads(destino.read_text(encoding="utf-8"))
        cliente = self.client or httpx.Client(timeout=60)
        try:
            r = cliente.get(url, follow_redirects=True)
            r.raise_for_status()
        except httpx.HTTPError as e:
            log.warning("Malha %s do IBGE indisponível: %s", arquivo, e)
            raise ErroGeo(
                "O mapa está indisponível no momento. Tente novamente em instantes."
            ) from e
        finally:
            if self.client is None:
                cliente.close()
        dados = r.json()
        if not isinstance(dados, (dict, list)) or (
            isinstance(dados, dict) and "features" not in dados
        ):
            log.warning("Malha %s do IBGE em formato inesperado; não guardada", arquivo)
            raise ErroGeo("O mapa está indisponível no momento. Tente novamente em instantes.")
        # Escrita atômica: uma leitura simultânea nunca vê o arquivo pela metade.
        self.cache.mkdir(parents=True, exist_ok=True)
        # Um temporário por escritor: duas primeiras buscas simultâneas não
        # truncam o arquivo uma da outra.
        with tempfile.NamedTemporaryFile(
            "w",
            dir=self.cache,
            prefix=f".{arquivo}.",
            suffix=".tmp",
            delete=False,
            encoding="utf-8",
        ) as f:
            json.dump(dados, f, ensure_ascii=False)
        Path(f.name).replace(destino)
        return dados

    def ufs(self) -> dict[str, Any]:
        """Malha do Brasil por UF, com `sg_uf` e `nm_uf` nas propriedades."""
        malha = self._json(URL_UFS_MALHA, "brasil_ufs.geojson")
        estados = {str(e["id"]): e for e in self._json(URL_UFS, "estados.json")}
        for f in malha["features"]:
            e = estados.get(str(f["properties"]["codarea"]), {})
            f["properties"] = {
                "cd_ibge": f["properties"]["codarea"],
                "sg_uf": e.get("sigla"),
                "nm": e.get("nome"),
            }
        return dict(malha)

    def correspondencia(self, uf: str, nomes_tse: dict[int, str]) -> dict[str, int]:
        """Código IBGE -> código TSE dos municípios da UF, só pelos nomes (sem malha)."""
        nomes_ibge = {
            str(m["id"]): m["nome"] for m in self._json(url_municipios_uf(uf), f"nomes_{uf}.json")
        }
        return _corresponder(uf, nomes_tse, nomes_ibge)

    def municipios(self, uf: str, nomes_tse: dict[int, str]) -> dict[str, Any]:
        """Malha dos municípios da UF, com o código TSE correspondente (ou null)."""
        malha = self._json(url_malha_uf(uf), f"municipios_{uf}.geojson")
        nomes_ibge = {
            str(m["id"]): m["nome"] for m in self._json(url_municipios_uf(uf), f"nomes_{uf}.json")
        }
        par = _corresponder(uf, nomes_tse, nomes_ibge)
        casados: set[int] = set(par.values())
        for f in malha["features"]:
            cd = str(f["properties"]["codarea"])
            f["properties"] = {
                "cd_ibge": cd,
                "nm": nomes_ibge.get(cd, ""),
                "sg_uf": uf,
                "cd_municipio_tse": par.get(cd),
            }
        sem_par = sorted(n for cd, n in nomes_tse.items() if cd not in casados)
        malha["correspondencia"] = {
            "municipios_ibge": len(malha["features"]),
            "municipios_tse": len(nomes_tse),
            "casados": len(casados),
            "tse_sem_par": sem_par,
        }
        return dict(malha)


def _corresponder(uf: str, nomes_tse: dict[int, str], nomes_ibge: dict[str, str]) -> dict[str, int]:
    """Código IBGE -> código TSE: nome exato normalizado, depois alias, depois similaridade.

    A similaridade só é tentada entre os que sobraram sem par na mesma UF, e só
    aceita o melhor candidato acima do limiar.
    """
    ibge_por_nome = {normalizar(n): cd for cd, n in nomes_ibge.items()}
    par: dict[str, int] = {}
    restantes: dict[int, str] = {}
    for tse, nome in nomes_tse.items():
        chave = normalizar(nome)
        chave = ALIASES.get((uf, chave), chave)
        cd = ibge_por_nome.get(chave)
        if cd is not None and cd not in par:
            par[cd] = tse
        else:
            restantes[tse] = chave
    livres = {normalizar(nomes_ibge[cd]): cd for cd in nomes_ibge if cd not in par}
    for tse, chave in restantes.items():
        melhor = difflib.get_close_matches(chave, list(livres), n=1, cutoff=LIMIAR_SIMILARIDADE)
        if melhor:
            par[livres.pop(melhor[0])] = tse
    return par
