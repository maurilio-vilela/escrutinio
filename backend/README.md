# Back-end — eleicoes2026

API FastAPI, ETL e motor estatístico (DuckDB + SciPy). Ver `../docs/ARQUITETURA.md`.

```bash
uv sync                      # instala dependências
uv run uvicorn app.main:app --reload   # API em http://localhost:8000 (docs em /docs)
uv run pytest                # testes
uv run ruff check . && uv run mypy app   # lint e tipos
```
