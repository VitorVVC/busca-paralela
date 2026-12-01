"""Exporta o README em PDF com as tabelas e figuras usadas no Markdown."""
from html import escape
from pathlib import Path
import re

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Image, KeepTogether, Paragraph, Preformatted, SimpleDocTemplate, Table, TableStyle

RAIZ = Path(__file__).resolve().parent.parent
PARSER = MarkdownIt("commonmark").enable("table")
TINTA = colors.HexColor("#18283B")
AZUL = colors.HexColor("#185C79")
CINZA = colors.HexColor("#495D73")
CLARO = colors.HexColor("#EDF3F7")
LARGURA = A4[0] - 96

BASE = ParagraphStyle("texto", fontName="Helvetica", fontSize=10, leading=14,
                      textColor=TINTA, spaceAfter=8, allowWidows=0, allowOrphans=0)
TITULO = ParagraphStyle("titulo", parent=BASE, fontName="Helvetica-Bold", fontSize=25,
                        leading=29, spaceAfter=12, keepWithNext=True)
SECAO = ParagraphStyle("secao", parent=BASE, fontName="Helvetica-Bold", fontSize=16,
                       leading=19, textColor=AZUL, spaceBefore=12, spaceAfter=7, keepWithNext=True)
SUBSECAO = ParagraphStyle("subsecao", parent=BASE, fontName="Helvetica-Bold", fontSize=11.5,
                          leading=14, spaceBefore=7, spaceAfter=5, keepWithNext=True)
ITEM = ParagraphStyle("item", parent=BASE, leftIndent=13, bulletIndent=2, spaceAfter=5)
LEGENDA = ParagraphStyle("legenda", parent=BASE, fontSize=8.5, leading=11, textColor=CINZA,
                         spaceBefore=4, spaceAfter=10)
CELULA = ParagraphStyle("celula", parent=BASE, fontSize=8.5, leading=12, alignment=TA_LEFT)
CABECALHO = ParagraphStyle("cabecalho", parent=CELULA, fontName="Helvetica-Bold", textColor=colors.white)
CODIGO = ParagraphStyle("codigo", parent=BASE, fontName="Courier", fontSize=8, leading=12,
                        leftIndent=8, rightIndent=8, backColor=CLARO, borderPadding=6)


def inline(no):
    html = PARSER.renderer.renderInline(no.token.children, PARSER.options, {})
    html = html.replace("<code>", '<font face="Courier">').replace("</code>", "</font>")
    html = re.sub(r'<a href="([^"]+)">(.+?)</a>',
                  lambda m: f'<a href="{m[1]}" color="#185C79">{m[2]}</a>' if m[1].startswith("https://")
                  else f'<font color="#185C79">{m[2]}</font>', html)
    return html


def tabela(no):
    linhas = []
    for grupo in no.children:
        for linha in grupo.children:
            estilo = CABECALHO if grupo.type == "thead" else CELULA
            linhas.append([Paragraph(inline(celula.children[0]), estilo) for celula in linha.children])
    larguras = [.33, .27, .20, .20]
    if any("Arquivo medido" in p.text for p in linhas[0]):
        larguras = [.22, .38, .20, .20]
    grade = Table(linhas, colWidths=[LARGURA * w for w in larguras], repeatRows=1)
    grade.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [CLARO, colors.white]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    grade.spaceAfter = 10
    return grade


def blocos(arvore):
    for no in arvore.children:
        if no.type == "heading":
            estilo = {"h1": TITULO, "h2": SECAO, "h3": SUBSECAO}[no.tag]
            yield Paragraph(inline(no.children[0]), estilo)
        elif no.type == "paragraph":
            conteudo = no.children[0]
            filhos = conteudo.token.children
            if len(filhos) == 1 and filhos[0].type == "image":
                token = filhos[0]
                figura = Image(str(RAIZ / token.attrGet("src")))
                escala = min(LARGURA / figura.imageWidth, 230 / figura.imageHeight)
                figura.drawWidth = figura.imageWidth * escala
                figura.drawHeight = figura.imageHeight * escala
                yield KeepTogether([figura, Paragraph(escape(token.content), LEGENDA)])
            else:
                yield Paragraph(inline(conteudo), BASE)
        elif no.type == "bullet_list":
            for item in no.children:
                for paragrafo in item.children:
                    yield Paragraph(inline(paragrafo.children[0]), ITEM, bulletText="•")
        elif no.type == "table":
            yield tabela(no)
        elif no.type == "fence":
            yield Preformatted(no.content.strip(), CODIGO, maxLineLength=96)
        else:
            raise ValueError(f"Bloco Markdown não suportado: {no.type}")


def margem(canvas, documento):
    canvas.setStrokeColor(colors.HexColor("#B8CBD7"))
    canvas.line(48, 41, A4[0] - 48, 41)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(CINZA)
    canvas.drawString(48, 28, "UNIFOR  /  COMPUTAÇÃO PARALELA")
    canvas.drawRightString(A4[0] - 48, 28, str(documento.page))


def main():
    destino = RAIZ / "output/pdf/README.pdf"
    destino.parent.mkdir(parents=True, exist_ok=True)
    arvore = SyntaxTreeNode(PARSER.parse((RAIZ / "README.md").read_text(encoding="utf-8")))
    documento = SimpleDocTemplate(str(destino), pagesize=A4, leftMargin=42, rightMargin=42,
                                  topMargin=42, bottomMargin=59, title="Análise comparativa de algoritmos com uso de paralelismo",
                                  author="Vitor Vargas Cardoso")
    documento.build(list(blocos(arvore)), onFirstPage=margem, onLaterPages=margem)


if __name__ == "__main__":
    main()
