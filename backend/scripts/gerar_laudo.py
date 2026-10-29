"""Gera um laudo pela linha de comando e grava em data/reports/laudo_<id>.md.

Uso:
  uv run python scripts/gerar_laudo.py                     # Brasil
  uv run python scripts/gerar_laudo.py --nivel uf --uf SP
Requer ANTHROPIC_API_KEY no ambiente ou no .env.
"""

import argparse
import logging
from dataclasses import asdict

import duckdb

from app.core.config import get_settings
from app.llm.chain import criar_modelo, gerar_laudo
from app.llm.repositorio import RepositorioLaudos
from app.schemas.relatorio import Escopo
from app.stats.runner import montar_relatorio


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--nivel", choices=["brasil", "uf", "municipio", "zona"], default="brasil")
    ap.add_argument("--uf")
    ap.add_argument("--municipio", type=int)
    ap.add_argument("--zona", type=int)
    ap.add_argument("--top", type=int, default=s.llm_top_n)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    modelo = criar_modelo(s)  # falha cedo se não houver chave
    con = duckdb.connect(str(s.duckdb_path), read_only=True)
    escopo = Escopo(nivel=args.nivel, sg_uf=args.uf, cd_municipio=args.municipio, nr_zona=args.zona)
    rel = montar_relatorio(con, escopo, top_n=args.top)
    con.close()

    repo = RepositorioLaudos(s.laudos_path)
    laudo_id = repo.criar(
        escopo.model_dump(),
        rel.escopo.descricao,
        rel.execucao.id,
        rel.execucao.fonte,
        s.llm_model,
        s.llm_effort,
        rel.model_dump_json(),
    )
    try:
        laudo = gerar_laudo(rel, modelo, s.llm_model)
    except BaseException:
        # Sem isto a linha ficaria "gerando" e bloquearia o recorte na API.
        repo.falhar(laudo_id, "Falha ao gerar o laudo. Tente novamente mais tarde.")
        raise
    repo.concluir(
        laudo_id,
        laudo.texto,
        asdict(laudo.grounding),
        laudo.tentativas,
        laudo.tokens_entrada,
        laudo.tokens_saida,
    )
    destino = s.data_dir / "reports" / f"laudo_{laudo_id}.md"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(laudo.texto, encoding="utf-8")
    g = laudo.grounding
    print(
        f"Laudo {laudo_id}: {rel.escopo.descricao}; grounding "
        f"{'aprovado' if g.aprovado else 'REPROVADO'} ({g.numeros_verificados} números); "
        f"{laudo.tentativas} tentativa(s); tokens {laudo.tokens_entrada}/{laudo.tokens_saida}"
    )
    print(f"Arquivo: {destino}")


if __name__ == "__main__":
    main()
