"""Persistência dos laudos em SQLite (T17).

Arquivo separado do banco analítico: a API só lê o DuckDB e os jobs o escrevem
com exclusividade; os laudos precisam de escrita a qualquer momento.
Cada laudo guarda o JSON exato enviado ao modelo, para auditoria do próprio laudo.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

_DDL = """
CREATE TABLE IF NOT EXISTS laudos (
    id TEXT PRIMARY KEY,
    criado_em TEXT NOT NULL,
    concluido_em TEXT,
    status TEXT NOT NULL,
    escopo TEXT NOT NULL,
    escopo_descricao TEXT NOT NULL,
    execucao_id TEXT NOT NULL,
    fonte TEXT NOT NULL,
    modelo TEXT NOT NULL,
    esforco TEXT NOT NULL,
    json_entrada TEXT NOT NULL,
    texto TEXT,
    grounding TEXT,
    tentativas INTEGER,
    tokens_entrada INTEGER,
    tokens_saida INTEGER,
    erro TEXT
)
"""

_RESUMO = (
    "id, criado_em, concluido_em, status, escopo, escopo_descricao, execucao_id, fonte, "
    "modelo, esforco, grounding, tentativas, tokens_entrada, tokens_saida, erro"
)


# Duração máxima de uma geração: 2 tentativas x 3 chamadas x 600 s = 1 h, mais
# 30 min de folga. Uma linha "gerando" mais velha que isso é de um processo que
# morreu.
GERACAO_MAX = timedelta(minutes=90)


def _agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _limite_geracao() -> str:
    return (datetime.now(UTC) - GERACAO_MAX).isoformat(timespec="seconds")


class RepositorioLaudos:
    def __init__(self, caminho: Path) -> None:
        self.caminho = caminho
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with self._con() as con:
            con.execute(_DDL)

    @contextmanager
    def _con(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.caminho, timeout=10)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def criar(
        self,
        escopo: dict[str, Any],
        escopo_descricao: str,
        execucao_id: str,
        fonte: str,
        modelo: str,
        esforco: str,
        json_entrada: str,
    ) -> str:
        laudo_id = uuid.uuid4().hex[:12]
        with self._con() as con:
            con.execute(
                "INSERT INTO laudos (id, criado_em, status, escopo, escopo_descricao, "
                "execucao_id, fonte, modelo, esforco, json_entrada) "
                "VALUES (?, ?, 'gerando', ?, ?, ?, ?, ?, ?, ?)",
                [
                    laudo_id,
                    _agora(),
                    json.dumps(escopo),
                    escopo_descricao,
                    execucao_id,
                    fonte,
                    modelo,
                    esforco,
                    json_entrada,
                ],
            )
        return laudo_id

    def concluir(
        self,
        laudo_id: str,
        texto: str,
        grounding: dict[str, Any],
        tentativas: int,
        tokens_entrada: int,
        tokens_saida: int,
    ) -> None:
        with self._con() as con:
            con.execute(
                "UPDATE laudos SET status = 'concluido', concluido_em = ?, texto = ?, "
                "grounding = ?, tentativas = ?, tokens_entrada = ?, tokens_saida = ? "
                "WHERE id = ?",
                [
                    _agora(),
                    texto,
                    json.dumps(grounding, ensure_ascii=False),
                    tentativas,
                    tokens_entrada,
                    tokens_saida,
                    laudo_id,
                ],
            )

    def falhar(self, laudo_id: str, erro: str) -> None:
        with self._con() as con:
            con.execute(
                "UPDATE laudos SET status = 'erro', concluido_em = ?, erro = ? WHERE id = ?",
                [_agora(), erro, laudo_id],
            )

    def existente(self, escopo: dict[str, Any], execucao_id: str) -> dict[str, Any] | None:
        """Laudo em geração, ou pronto e com os números conferidos, para o mesmo
        escopo e a mesma execução. Um laudo reprovado na conferência não bloqueia
        uma nova tentativa."""
        with self._con() as con:
            r = con.execute(
                f"SELECT {_RESUMO} FROM laudos WHERE escopo = ? AND execucao_id = ? "
                "AND ((status = 'gerando' AND criado_em >= ?) OR (status = 'concluido' "
                "AND json_extract(grounding, '$.aprovado') = 1)) "
                "ORDER BY criado_em DESC LIMIT 1",
                [json.dumps(escopo), execucao_id, _limite_geracao()],
            ).fetchone()
        return _decodificar(dict(r)) if r else None

    def reconciliar_orfaos(self) -> int:
        """Marca como erro as linhas "gerando" mais velhas que GERACAO_MAX, de
        gerações cujo processo morreu. Linhas recentes podem ser de outro
        processo vivo (o CLI) e ficam."""
        with self._con() as con:
            cur = con.execute(
                "UPDATE laudos SET status = 'erro', concluido_em = ?, "
                "erro = 'Geração interrompida. Tente novamente.' "
                "WHERE status = 'gerando' AND criado_em < ?",
                [_agora(), _limite_geracao()],
            )
            return int(cur.rowcount)

    def criados_desde(self, desde: datetime) -> int:
        with self._con() as con:
            r = con.execute(
                "SELECT count(*) FROM laudos WHERE criado_em >= ?",
                [desde.isoformat(timespec="seconds")],
            ).fetchone()
        return int(r[0]) if r else 0

    def obter(self, laudo_id: str) -> dict[str, Any] | None:
        with self._con() as con:
            r = con.execute("SELECT * FROM laudos WHERE id = ?", [laudo_id]).fetchone()
        return _decodificar(dict(r)) if r else None

    def listar(self, limite: int = 50) -> list[dict[str, Any]]:
        with self._con() as con:
            rows = con.execute(
                f"SELECT {_RESUMO} FROM laudos ORDER BY criado_em DESC LIMIT ?", [limite]
            ).fetchall()
        return [_decodificar(dict(r)) for r in rows]


def _decodificar(r: dict[str, Any]) -> dict[str, Any]:
    for campo in ("escopo", "grounding", "json_entrada"):
        if r.get(campo):
            r[campo] = json.loads(r[campo])
    return r
