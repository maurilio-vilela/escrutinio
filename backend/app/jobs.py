"""Execução de ETL e estatística em segundo plano a partir da API (T15).

Cada job roda as mesmas CLIs do Makefile como subprocesso (isolamento de
memória e o lock de escrita do DuckDB fica no processo filho). Só um job roda
por vez. O job sempre escreve no banco que a API está servindo.
"""

from __future__ import annotations

import subprocess
import sys
import threading
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from app.core.config import BACKEND_DIR, get_settings

TipoJob = Literal["download", "etl", "stats", "pipeline"]
OrigemJob = Literal["tse", "fixtures"]
StatusJob = Literal["pendente", "executando", "concluido", "erro"]

SCRIPTS = BACKEND_DIR / "scripts"


class JobEmAndamento(RuntimeError):
    """Já existe um job em execução."""


@dataclass
class Job:
    id: str
    tipo: TipoJob
    origem: OrigemJob
    status: StatusJob = "pendente"
    criado_em: datetime = field(default_factory=lambda: datetime.now(UTC))
    iniciado_em: datetime | None = None
    concluido_em: datetime | None = None
    etapa: str | None = None
    codigo_saida: int | None = None
    erro: str | None = None
    log_path: Path | None = None

    def ultimas_linhas(self, n: int = 40) -> list[str]:
        if not self.log_path or not self.log_path.exists():
            return []
        with self.log_path.open(encoding="utf-8", errors="replace") as f:
            return [linha.rstrip("\n") for linha in deque(f, maxlen=n)]


def etapas(tipo: TipoJob, origem: OrigemJob, db: Path) -> list[tuple[str, list[str]]]:
    """Comandos de cada etapa do job."""
    py = sys.executable
    etl = [py, str(SCRIPTS / "run_etl.py"), "--origem", origem, "--db", str(db)]
    stats = [py, str(SCRIPTS / "run_stats.py"), "--origem", origem, "--db", str(db)]
    if origem == "tse":
        preparo = ("download", [py, str(SCRIPTS / "download_tse.py")])
    else:
        preparo = ("fixtures", [py, str(SCRIPTS / "gerar_fixtures.py")])
    if tipo == "download":
        if origem != "tse":
            raise ValueError("Download só se aplica à origem 'tse'.")
        return [preparo]
    if tipo == "etl":
        return [("etl", etl)]
    if tipo == "stats":
        return [("stats", stats)]
    return [preparo, ("etl", etl), ("stats", stats)]


class GerenciadorJobs:
    def __init__(self, historico: int = 50) -> None:
        self._jobs: dict[str, Job] = {}
        self._ordem: deque[str] = deque(maxlen=historico)
        self._lock = threading.Lock()
        self._ativo: str | None = None

    def listar(self) -> list[Job]:
        return [self._jobs[i] for i in reversed(self._ordem) if i in self._jobs]

    def obter(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def ativo(self) -> Job | None:
        return self._jobs.get(self._ativo) if self._ativo else None

    def iniciar(self, tipo: TipoJob, origem: OrigemJob) -> Job:
        s = get_settings()
        # Um job de dados sintéticos nunca grava na base servida como dados reais.
        banco = s.fixtures_duckdb_path if origem == "fixtures" else s.duckdb_path
        comandos = etapas(tipo, origem, banco)  # valida antes de reservar
        with self._lock:
            if self._ativo is not None:
                raise JobEmAndamento(self._ativo)
            job = Job(id=uuid.uuid4().hex[:12], tipo=tipo, origem=origem)
            logs = s.data_dir / "logs"
            logs.mkdir(parents=True, exist_ok=True)
            job.log_path = logs / f"job_{job.id}.log"
            self._jobs[job.id] = job
            self._ordem.append(job.id)
            self._ativo = job.id
        threading.Thread(target=self._executar, args=(job, comandos), daemon=True).start()
        return job

    def _executar(self, job: Job, comandos: list[tuple[str, list[str]]]) -> None:
        job.status = "executando"
        job.iniciado_em = datetime.now(UTC)
        assert job.log_path is not None
        try:
            with job.log_path.open("w", encoding="utf-8") as log:
                for nome, cmd in comandos:
                    job.etapa = nome
                    log.write(f"=== etapa: {nome}\n$ {' '.join(cmd)}\n")
                    log.flush()
                    proc = subprocess.run(
                        cmd, cwd=BACKEND_DIR, stdout=log, stderr=subprocess.STDOUT, check=False
                    )
                    job.codigo_saida = proc.returncode
                    if proc.returncode != 0:
                        job.status = "erro"
                        job.erro = f"A etapa '{nome}' terminou com código {proc.returncode}."
                        return
            job.status = "concluido"
        except Exception as e:  # registra qualquer falha inesperada no job
            job.status = "erro"
            job.erro = f"{type(e).__name__}: {e}"
        finally:
            job.concluido_em = datetime.now(UTC)
            with self._lock:
                self._ativo = None


gerenciador = GerenciadorJobs()
