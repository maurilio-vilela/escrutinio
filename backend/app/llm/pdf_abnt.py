"""Laudo em PDF no formato de relatório técnico-científico da ABNT (T32).

Normas aplicadas
- NBR 10719 (relatório técnico-científico): capa, folha de rosto, resumo,
  sumário, parte textual (introdução, desenvolvimento, considerações finais)
  e referências.
- NBR 14724 (apresentação): A4; margens de 3 cm (superior e esquerda) e 2 cm
  (inferior e direita); fonte 12 no texto e 10 em tabelas e fontes; espaço
  1,5 no texto e simples em tabelas, resumo de referências e notas; folhas
  contadas a partir da folha de rosto e numeradas no canto superior direito
  a partir da primeira folha da parte textual.
- NBR 6024 (numeração progressiva): seções primárias em negrito e caixa
  alta, secundárias em caixa alta, terciárias em negrito; títulos sem
  indicativo numérico (resumo, sumário, referências) centralizados.
- NBR 6027 (sumário), NBR 6028 (resumo com palavras-chave), NBR 6023
  (referências) e NBR 10520 (citações autor-data).
- Normas de apresentação tabular do IBGE: título acima ("Tabela N – ..."),
  fonte abaixo.

O texto vem pronto do laudo (Markdown já validado); aqui só se diagrama.
Nenhum número é calculado.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import datetime

import markdown

MESES = (
    "jan.",
    "fev.",
    "mar.",
    "abr.",
    "maio",
    "jun.",
    "jul.",
    "ago.",
    "set.",
    "out.",
    "nov.",
    "dez.",
)

PALAVRAS_CHAVE_PADRAO = (
    "Auditoria estatística",
    "Eleições presidenciais",
    "Votação por seção",
    "Eleições 2026",
)


@dataclass(frozen=True)
class Identificacao:
    """Dados da capa e da folha de rosto."""

    responsavel: str
    titulo: str
    subtitulo: str
    local: str
    ano: int
    natureza: str


def data_abnt(d: datetime) -> str:
    """Data no formato da NBR 6023: 29 out. 2026."""
    return f"{d.day} {MESES[d.month - 1]} {d.year}"


def referencias(acesso: datetime) -> list[str]:
    """Referências fixas (NBR 6023), em ordem alfabética. HTML simples."""
    a = data_abnt(acesso)
    return [
        "BEBER, B.; SCACCO, A. What the numbers say: a digit-based test for election "
        "fraud. <b>Political Analysis</b>, v. 20, n. 2, p. 211-234, 2012.",
        "BENJAMINI, Y.; HOCHBERG, Y. Controlling the false discovery rate: a practical "
        "and powerful approach to multiple testing. <b>Journal of the Royal Statistical "
        "Society: Series B (Methodological)</b>, v. 57, n. 1, p. 289-300, 1995.",
        "BRASIL. Tribunal Superior Eleitoral. <b>Votação por seção eleitoral</b>: eleições "
        "2026. Brasília, DF: TSE, 2026. Conjunto de dados. Disponível em: "
        "https://dadosabertos.tse.jus.br/. Acesso em: " + a + ".",
        "EFRON, B. Large-scale simultaneous hypothesis testing: the choice of a null "
        "hypothesis. <b>Journal of the American Statistical Association</b>, v. 99, "
        "n. 465, p. 96-104, 2004.",
        "GOODMAN, L. A. Ecological regressions and behavior of individuals. "
        "<b>American Sociological Review</b>, v. 18, n. 6, p. 663-664, 1953.",
        "MACKINNON, J. G.; WHITE, H. Some heteroskedasticity-consistent covariance "
        "matrix estimators with improved finite sample properties. <b>Journal of "
        "Econometrics</b>, v. 29, n. 3, p. 305-325, 1985.",
        "NIGRINI, M. J. <b>Benford's Law</b>: applications for forensic accounting, "
        "auditing, and fraud detection. Hoboken: Wiley, 2012.",
    ]


# ------------------------------------------------------------------ Markdown
_RE_TITULO = re.compile(r"^#\s+(.+)$", re.M)
_RE_PALAVRAS = re.compile(r"^\s*\**palavras-chave\**\s*:\s*(.+)$", re.I | re.M)


def _secoes(texto: str) -> tuple[str | None, list[tuple[str, str]]]:
    """Separa o título (# ...) e as seções primárias (## ...)."""
    m = _RE_TITULO.search(texto)
    titulo = m.group(1).strip() if m else None
    if m:
        texto = texto[: m.start()] + texto[m.end() :]
    partes = re.split(r"^##\s+(.+)$", texto, flags=re.M)
    secoes = [(partes[i].strip(), partes[i + 1].strip()) for i in range(1, len(partes), 2)]
    return titulo, secoes


_RE_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def _separar_blocos(md: str) -> str:
    """Põe linha em branco antes de listas e tabelas coladas a um parágrafo:
    o conversor de Markdown exige essa linha, e o laudo nem sempre a tem."""
    saida: list[str] = []
    anterior = ""
    for linha in md.splitlines():
        item = bool(_RE_ITEM.match(linha))
        tabela = linha.lstrip().startswith("|")
        prev_item = bool(_RE_ITEM.match(anterior)) or anterior.startswith((" ", "\t"))
        prev_tabela = anterior.lstrip().startswith("|")
        recuada = linha.startswith((" ", "\t"))
        fim_de_lista = bool(_RE_ITEM.match(anterior)) and not item and not recuada
        if (
            anterior.strip()
            and linha.strip()
            and (
                (item and not prev_item and not prev_tabela)
                or (tabela and not prev_tabela)
                or fim_de_lista
                or (prev_tabela and not tabela)
            )
        ):
            saida.append("")
        saida.append(linha)
        anterior = linha
    return "\n".join(saida)


_LINK = re.compile(r'(<a\b[^>]*?\bhref=")([^"]*)(")', re.IGNORECASE)
_IMAGEM = re.compile(r"<img\b[^>]*>", re.IGNORECASE)


def _html_corpo(md: str) -> str:
    # O texto vem de um modelo de linguagem: HTML cru vira texto (o Markdown que
    # o laudo usa não precisa de "<"), imagens saem (o laudo não usa) e links só
    # ficam com http(s) ou âncora; nada externo é buscado (ver gerar_pdf).
    corpo = markdown.markdown(
        _separar_blocos(md.replace("<", "&lt;")),
        extensions=["tables", "sane_lists"],
        output_format="html",
    )
    corpo = _IMAGEM.sub("", corpo)
    return _LINK.sub(
        lambda m: (
            m.group(1) + (m.group(2) if re.match(r"(https?:|#)", m.group(2)) else "#") + m.group(3)
        ),
        corpo,
    )


def _sem_rede() -> object:
    """Fetcher do WeasyPrint que recusa qualquer recurso externo ou local. É
    uma subclasse de URLFetcher, a interface que o WeasyPrint 70 espera; com
    fail_on_errors=False o recurso recusado é só omitido, sem derrubar o PDF."""
    from weasyprint.urls import URLFetcher  # type: ignore[import-untyped]

    class SemRede(URLFetcher):  # type: ignore[misc]
        def fetch(self, url: str, headers: object = None) -> object:
            raise ValueError(f"recurso externo bloqueado no PDF: {url[:80]}")

    return SemRede(fail_on_errors=False)


def _legendar_tabelas(corpo: str, contador: list[int]) -> str:
    """Numera tabelas, põe o título acima e a fonte abaixo (normas do IBGE).

    O título é o parágrafo em negrito que precede a tabela, quando houver.
    """

    def trocar(m: re.Match[str]) -> str:
        contador[0] += 1
        n = contador[0]
        titulo_md = m.group("titulo")
        titulo = re.sub(r"</?strong>", "", titulo_md or "").strip().rstrip(":")
        cab = f"Tabela {n} – {titulo}" if titulo else f"Tabela {n}"
        return (
            f'<figure class="tabela"><figcaption>{cab}</figcaption>{m.group("tabela")}'
            '<p class="fonte">Fonte: elaborada pelo Escrutínio com dados do TSE (BRASIL, '
            "2026).</p></figure>"
        )

    padrao = re.compile(
        r"(?:<p>\s*(?P<titulo><strong>[^<]{1,200}</strong>)\s*</p>\s*)?"
        r"(?P<tabela><table>.*?</table>)",
        re.S,
    )
    return padrao.sub(trocar, corpo)


def _resumo(md: str) -> tuple[str, list[str]]:
    """Resumo (NBR 6028) e palavras-chave. Laudos antigos, com tópicos no
    resumo, são aceitos como estão."""
    m = _RE_PALAVRAS.search(md)
    palavras = (
        [p.strip(" .*") for p in re.split(r"[.;]", m.group(1)) if p.strip(" .*")]
        if m
        else list(PALAVRAS_CHAVE_PADRAO)
    )
    if m:
        md = md[: m.start()] + md[m.end() :]
    return _html_corpo(md.strip()), palavras


def _fechar_trecho(trecho: list[str], partes: list[str], tabelas: list[int]) -> None:
    """Converte o Markdown acumulado entre dois títulos e esvazia o trecho."""
    if trecho:
        partes.append(_legendar_tabelas(_html_corpo("\n".join(trecho)), tabelas))
        trecho.clear()


def montar_html(texto_md: str, ident: Identificacao, criado_em: datetime) -> str:
    titulo_md, secoes = _secoes(texto_md)
    resumo_html, palavras = "", list(PALAVRAS_CHAVE_PADRAO)
    corpo_secoes: list[tuple[str, str, str]] = []  # (id, rótulo, html)
    sumario: list[tuple[str, str, int]] = []  # (id, rótulo, nível)
    tabelas = [0]
    n1 = 0
    for nome, conteudo in secoes:
        if nome.strip().lower() == "resumo":
            resumo_html, palavras = _resumo(conteudo)
            continue
        n1 += 1
        sid = f"s{n1}"
        rotulo = f"{n1} {nome.upper()}"
        sumario.append((sid, rotulo, 1))
        # subseções ### -> n1.n2 ; #### -> n1.n2.n3. Os títulos entram já como
        # HTML, fora do Markdown (que escapa "<"): cada trecho entre títulos é
        # convertido separadamente.
        n2 = n3 = 0
        partes: list[str] = []
        trecho: list[str] = []

        for linha in conteudo.splitlines():
            m3 = re.match(r"^###\s+(.+)$", linha)
            m4 = re.match(r"^####\s+(.+)$", linha)
            if m3:
                _fechar_trecho(trecho, partes, tabelas)
                n2 += 1
                n3 = 0
                sub = f"{sid}-{n2}"
                rot = f"{n1}.{n2} {m3.group(1).strip().upper()}"
                sumario.append((sub, rot, 2))
                partes.append(f'<h3 id="{sub}">{html.escape(rot)}</h3>')
            elif m4:
                _fechar_trecho(trecho, partes, tabelas)
                n3 += 1
                sub = f"{sid}-{n2}-{n3}"
                rot = f"{n1}.{n2}.{n3} {m4.group(1).strip()}"
                sumario.append((sub, rot, 3))
                partes.append(f'<h4 id="{sub}">{html.escape(rot)}</h4>')
            else:
                trecho.append(linha)
        _fechar_trecho(trecho, partes, tabelas)
        corpo = "".join(partes)
        corpo_secoes.append((sid, rotulo, corpo))

    titulo = titulo_md or ident.titulo
    esc = html.escape
    sumario_html = (
        "".join(
            f'<li class="n{nivel}"><a href="#{sid}">{esc(rot)}</a></li>'
            for sid, rot, nivel in sumario
        )
        + '<li class="n1 sem-numero"><a href="#referencias">REFERÊNCIAS</a></li>'
    )
    texto_html = "".join(
        f'<section class="primaria"><h2 id="{sid}">{esc(rot)}</h2>{corpo}</section>'
        for sid, rot, corpo in corpo_secoes
    )
    refs = "".join(f"<p>{r}</p>" for r in referencias(criado_em))
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>{esc(titulo)}</title>
<style>{CSS}</style></head><body>
<section class="capa">
  <p class="responsavel">{esc(ident.responsavel.upper())}</p>
  <div class="titulo-capa"><p class="titulo">{esc(titulo.upper())}</p>
  <p class="subtitulo">{esc(ident.subtitulo)}</p></div>
  <p class="local-ano">{esc(ident.local)}<br>{ident.ano}</p>
</section>
<section class="rosto">
  <p class="responsavel">{esc(ident.responsavel.upper())}</p>
  <div class="titulo-capa"><p class="titulo">{esc(titulo.upper())}</p>
  <p class="subtitulo">{esc(ident.subtitulo)}</p></div>
  <p class="natureza">{esc(ident.natureza)}</p>
  <p class="local-ano">{esc(ident.local)}<br>{ident.ano}</p>
</section>
<section class="pre resumo"><h2 class="sem-numero">RESUMO</h2>
  <div class="texto-resumo">{resumo_html}</div>
  <p class="palavras"><b>Palavras-chave:</b> {esc(". ".join(palavras))}.</p>
</section>
<section class="pre"><h2 class="sem-numero">SUMÁRIO</h2><ol class="sumario">{sumario_html}</ol>
</section>
<main class="textual">{texto_html}</main>
<section class="primaria referencias"><h2 id="referencias" class="sem-numero">REFERÊNCIAS</h2>
  {refs}</section>
</body></html>"""


CSS = """
@page {
  size: A4;
  margin: 3cm 2cm 2cm 3cm;
}
@page rosto { counter-reset: page 1; }
@page textual {
  @top-right {
    content: counter(page);
    font: 10pt "Times New Roman", "Liberation Serif", serif;
    vertical-align: top;
    padding-top: 2cm;
  }
}
html { font: 12pt/1.5 "Times New Roman", "Liberation Serif", serif; color: #000; }
body { margin: 0; }
p { margin: 0; text-align: justify; text-indent: 1.25cm; }
.capa, .rosto { height: 24.6cm; display: flex; flex-direction: column;
  justify-content: space-between; text-align: center; }
.capa { page: capa; }
.rosto { page: rosto; break-before: page; }
.capa p, .rosto p { text-indent: 0; text-align: center; }
.responsavel { font-weight: bold; }
.titulo { font-weight: bold; }
.subtitulo { margin-top: 0.5em; }
.natureza { width: 8cm; margin-left: 8cm; text-align: left !important;
  font-size: 10pt; line-height: 1.0; }
.pre { page: pre; break-before: page; }
.textual, .referencias { page: textual; }
h2, h3, h4 { font-size: 12pt; line-height: 1.5; margin: 0 0 1.5em 0;
  break-after: avoid; text-align: left; }
h2 { font-weight: bold; }
h3 { font-weight: normal; margin-top: 1.5em; }
h4 { font-weight: bold; margin-top: 1.5em; }
h2.sem-numero { text-align: center; }
section.primaria { break-before: page; }
.texto-resumo p { text-indent: 0; line-height: 1.0; }
.texto-resumo ul { line-height: 1.0; }
.palavras { text-indent: 0; margin-top: 1.5em; }
ul, ol { margin: 0.4em 0 0.4em 1.25cm; padding: 0; }
li { text-align: justify; }
li p { text-indent: 0; }
ol.sumario { list-style: none; margin: 0; }
ol.sumario li { margin: 0; text-align: left; }
ol.sumario li.n1 { font-weight: bold; }
ol.sumario li.n2 { padding-left: 0; }
ol.sumario li.n3 { padding-left: 0; font-weight: bold; }
ol.sumario a { color: #000; text-decoration: none; }
ol.sumario a::after { content: leader('.') target-counter(attr(href), page); }
figure.tabela { margin: 1em 0; break-inside: avoid; }
figcaption { font-size: 10pt; line-height: 1.0; text-align: left; margin-bottom: 0.3em; }
table { width: 100%; border-collapse: collapse; font-size: 10pt; line-height: 1.0;
  border-top: 1px solid #000; border-bottom: 1px solid #000; }
thead th { border-bottom: 1px solid #000; }
th, td { padding: 3pt 4pt; text-align: left; vertical-align: top; }
td:not(:first-child), th:not(:first-child) { text-align: right; }
.fonte { font-size: 10pt; line-height: 1.0; text-indent: 0; margin-top: 0.3em; }
.referencias p { text-indent: 0; text-align: left; line-height: 1.0; margin-bottom: 12pt; }
strong, b { font-weight: bold; }
"""


def gerar_pdf(texto_md: str, ident: Identificacao, criado_em: datetime) -> bytes:
    # import tardio: só quem exporta PDF paga a carga da biblioteca
    from weasyprint import HTML  # type: ignore[import-untyped]

    pdf = HTML(string=montar_html(texto_md, ident, criado_em), url_fetcher=_sem_rede()).write_pdf()
    if not isinstance(pdf, bytes):
        raise RuntimeError("A geração do PDF não devolveu bytes.")
    return pdf
