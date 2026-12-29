"""Monta a prévia que aparece quando alguém manda o link de uma página.

O WhatsApp, o Telegram e as redes sociais leem o título, a descrição e a imagem
nas metatags que overrides/main.html escreve. Este hook prepara os três:

- título: o "# Título" da página;
- descrição: a frase da página nas listas da página inicial ou do índice da
  seção, como o do STF, que assim não precisa ser escrita duas vezes. Página sem
  frase usa o começo da caixa "Resumo" ou do primeiro parágrafo. Para escolher
  outra, pôr "description:" no cabeçalho da página. A mesma descrição vai para os
  buscadores;
- imagem: um cartão com o título, desenhado no build em assets/previas/.

Os endereços curtos e os antigos (plugin redirects, no mkdocs.yml) levam a prévia
da página que abrem, porque o WhatsApp não segue o redirecionamento.

O WhatsApp mostra uma ou duas linhas da descrição, cerca de 80 caracteres. Por
isso o começo da frase é o que conta.
"""

import functools
import html
import io
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DOCS = Path(__file__).resolve().parent.parent / "docs"
FONTES = Path(__file__).resolve().parent / "fontes"
PASTA = "assets/previas"
LEMA = "Não é opinião. É o documento."

# O fundo é o mesmo do logotipo, para ele não aparecer como um quadrado colado.
FUNDO, BRANCO, CINZA, VERMELHO = "#222222", "#ffffff", "#c4c4c4", "#e34948"
LARGURA, ALTURA = 1200, 630

LINK = r"\[[^\]]+\]\(([^)#\s]+\.md)\)"
RE_FRASES = (
    # - [Título](pagina.md): frase    ou    - [Nome](pagina.md) (Lula, 2006): frase
    re.compile(rf"^- {LINK}(?: \([^)]*\))?: (.+)$", re.M),
    # - **"Mentira."** Veja a [Título](pagina.md): resposta
    re.compile(rf"^- \*\*.+?\*\* Veja (?:[ao] )?{LINK}: (.+)$", re.M),
)
RE_RESUMO = re.compile(r'^!!! abstract "Resumo"\n+ {4}(.+)$', re.M)
RE_TITULO = re.compile(r"^# (.+)$", re.M)

_frases = {}  # página → frase nas listas
_titulos = {}  # página → título, para desenhar os cartões no fim
_metas = {}  # página → metatags da prévia, para os redirecionamentos


def _texto(markdown):
    """O texto sem os links, o negrito e o itálico."""
    return re.sub(r"\*+", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", markdown)).strip()


def _comeco(markdown):
    """O começo do resumo ou do primeiro parágrafo, em períodos inteiros."""
    resumo = RE_RESUMO.search(markdown)
    if resumo:
        paragrafo = resumo.group(1)
    else:
        corpo = RE_TITULO.split(markdown, maxsplit=1)[-1]
        paragrafo = next((linha for linha in corpo.split("\n") if linha.strip()), "")
        if not re.match(r"\w", paragrafo):  # lista, subtítulo ou caixa, não parágrafo
            return ""
    descricao = ""
    for periodo in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ú])", _texto(paragrafo)):
        descricao = f"{descricao} {periodo}".strip()
        if len(descricao) >= 70:
            break
    return descricao


def on_pre_build(config, **kwargs):
    _titulos.clear()
    _metas.clear()
    _frases.clear()
    indices = [DOCS / "index.md", *sorted((DOCS / "temas").rglob("index.md"))]
    for formato in RE_FRASES:
        for arquivo in indices:
            pasta = arquivo.parent.relative_to(DOCS)
            for link, frase in formato.findall(arquivo.read_text(encoding="utf-8")):
                # o índice de uma seção só descreve as páginas da própria seção
                if arquivo == indices[0] or "/" not in link:
                    _frases.setdefault((pasta / link).as_posix(), _texto(frase))


def on_page_markdown(markdown, page, config, files):
    pagina = page.file.src_uri
    titulo = RE_TITULO.search(markdown)
    titulo = _texto(titulo.group(1)) if titulo else page.title
    descricao = (
        page.meta.get("description")
        or _frases.get(pagina)
        or ("" if page.is_homepage else _comeco(markdown))
        or config["site_description"]
    )
    descricao = descricao[0].upper() + descricao[1:]
    if descricao[-1] not in ".!?…":
        descricao += "."
    _titulos[pagina] = titulo
    page.meta["description"] = html.escape(descricao)
    page.meta["previa"] = {
        "titulo": html.escape(titulo),
        "imagem": f"{config['site_url']}{PASTA}/{pagina.removesuffix('.md')}.png",
    }
    previa = page.meta["previa"]
    _metas[pagina] = (
        f"<title>{previa['titulo']} - {config['site_name']}</title>\n"
        f'    <meta name="description" content="{page.meta["description"]}">\n'
        f'    <meta property="og:site_name" content="{config["site_name"]}">\n'
        f'    <meta property="og:url" content="{page.canonical_url}">\n'
        f'    <meta property="og:title" content="{previa["titulo"]}">\n'
        f'    <meta property="og:description" content="{page.meta["description"]}">\n'
        f'    <meta property="og:image" content="{previa["imagem"]}">\n'
        '    <meta property="og:image:width" content="1200">\n'
        '    <meta property="og:image:height" content="630">\n'
        '    <meta name="twitter:card" content="summary_large_image">'
    )
    return markdown


def _ajustar(titulo):
    """A maior letra em que o título cabe, em uma linha ou em duas parecidas."""
    palavras = titulo.split()
    divisoes = [(" ".join(palavras[:n]), " ".join(palavras[n:])) for n in range(1, len(palavras))]
    for corpo in range(136, 40, -8):
        fonte = ImageFont.truetype(FONTES / "Roboto-Bold.ttf", corpo)
        if fonte.getlength(titulo) <= 1060:
            return fonte, (titulo,)
        if divisoes and corpo <= 112:
            linhas = min(divisoes, key=lambda par: max(map(fonte.getlength, par)))
            if max(map(fonte.getlength, linhas)) <= 1060:
                return fonte, linhas
    return fonte, (titulo,)


@functools.lru_cache(maxsize=None)
def _cartao(titulo):
    """O cartão em PNG. O cache evita redesenhar tudo a cada mudança no serve."""
    imagem = Image.new("RGB", (LARGURA, ALTURA), FUNDO)
    desenho = ImageDraw.Draw(imagem)
    meio = LARGURA // 2

    with Image.open(DOCS / "assets" / "logo-wikipolitico.png") as arquivo:
        logo = arquivo.convert("RGB").resize((190, 192), Image.Resampling.LANCZOS)
    imagem.paste(logo, (meio - 95, 0))

    fonte, linhas = _ajustar(titulo)
    altura = int(fonte.size * 1.16)
    y = 314 - altura * (len(linhas) - 1) // 2
    for linha in linhas:
        desenho.text((meio, y), linha, font=fonte, fill=BRANCO, anchor="mm")
        y += altura

    desenho.rectangle((meio - 60, 488, meio + 60, 495), fill=VERMELHO)
    lema = ImageFont.truetype(FONTES / "Roboto-Regular.ttf", 46)
    desenho.text((meio, 556), LEMA, font=lema, fill=CINZA, anchor="mm")

    saida = io.BytesIO()
    imagem.quantize(64, dither=Image.Dither.NONE).save(saida, "PNG", optimize=True)
    return saida.getvalue()


def on_post_build(config, **kwargs):
    for pagina, titulo in _titulos.items():
        destino = Path(config["site_dir"]) / PASTA / f"{pagina.removesuffix('.md')}.png"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(_cartao(titulo))
    for origem, destino in config.plugins["redirects"].config["redirect_maps"].items():
        arquivo = Path(config["site_dir"]) / origem.removesuffix(".md") / "index.html"
        pagina = arquivo.read_text(encoding="utf-8")
        metas = _metas[destino.partition("#")[0]]
        pagina = pagina.replace("<title>Redirecting...</title>", metas).replace('lang="en"', 'lang="pt-BR"')
        arquivo.write_text(pagina, encoding="utf-8")
