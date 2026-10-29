"""Laudo em PDF no formato ABNT (T32)."""

import re
from datetime import datetime

from app.llm.pdf_abnt import Identificacao, data_abnt, gerar_pdf, montar_html, referencias

IDENT = Identificacao(
    responsavel="Escrutínio",
    titulo="Laudo técnico",
    subtitulo="Eleições presidenciais de 2026: UF RR",
    local="Brasil",
    ano=2026,
    natureza="Relatório técnico-científico de auditoria estatística.",
)
DATA = datetime(2026, 10, 29, 12, 0)

LAUDO = """# Laudo técnico de auditoria: Roraima

## Resumo

Este laudo apresenta os resultados para Roraima (BRASIL, 2026).
Palavras-chave: auditoria estatística. eleições. Roraima.

## Introdução

O objetivo é explicar os resultados.
- Escopo: UF RR
- Seções: 1.519
Texto depois da lista.

## Resultados

### Último dígito

Nenhuma anomalia.

**Totais nos dois turnos**
| Item | 1º turno | 2º turno |
|---|---|---|
| Brancos | 2.618 | 2.176 |

## Considerações finais

Anomalia não é prova.
"""


def test_estrutura_abnt() -> None:
    h = montar_html(LAUDO, IDENT, DATA)
    # elementos pré-textuais, textuais e pós-textuais na ordem da NBR 10719
    ordem = [
        'class="capa"',
        'class="rosto"',
        ">RESUMO<",
        ">SUMÁRIO<",
        "1 INTRODUÇÃO",
        ">REFERÊNCIAS<",
    ]
    posicoes = [h.index(x) for x in ordem]
    assert posicoes == sorted(posicoes)
    # numeração progressiva (NBR 6024) e sumário com as mesmas seções
    assert "2 RESULTADOS" in h and "2.1 ÚLTIMO DÍGITO" in h and "3 CONSIDERAÇÕES FINAIS" in h
    assert h.count('href="#s2-1"') == 1
    # palavras-chave extraídas do resumo (NBR 6028)
    assert "<b>Palavras-chave:</b> auditoria estatística. eleições. Roraima." in h
    # tabela com título acima e fonte abaixo (IBGE)
    assert "Tabela 1 – Totais nos dois turnos" in h and "Fonte: elaborada" in h
    # lista colada ao parágrafo vira lista; o texto seguinte não entra no item
    assert "<li>Seções: 1.519</li>" in h and "<p>Texto depois da lista.</p>" in h


def test_referencias_nbr6023_em_ordem_alfabetica() -> None:
    refs = referencias(DATA)
    autores = [re.sub(r"<[^>]+>", "", r).split(".")[0] for r in refs]
    assert autores == sorted(autores)
    assert any("Acesso em: 29 out. 2026" in r for r in refs)
    assert data_abnt(datetime(2026, 5, 3)) == "3 maio 2026"


def test_pdf_a4_com_paginas() -> None:
    from weasyprint import HTML  # type: ignore[import-untyped]

    assert gerar_pdf(LAUDO, IDENT, DATA).startswith(b"%PDF")
    doc = HTML(string=montar_html(LAUDO, IDENT, DATA)).render()
    # capa, folha de rosto, resumo, sumário, 3 seções primárias e referências
    assert len(doc.pages) == 8
    larg_mm = doc.pages[0].width * 25.4 / 96
    alt_mm = doc.pages[0].height * 25.4 / 96
    assert round(larg_mm) == 210 and round(alt_mm) == 297  # A4
