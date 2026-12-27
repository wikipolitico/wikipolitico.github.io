"""Dá um link próprio a cada resposta das páginas de PAGINAS, com botões para mandar e copiar.

Quem recebe o link cai na resposta, e não no começo da página. O endereço sai do
nome escrito embaixo de cada item:

    - **"Frase."** Veja a [Página](pagina.md): resposta
    {: #nome-curto }

O nome não muda depois de publicado, nem se a frase mudar, porque o link já pode
estar em conversas. Resposta sem nome, com nome repetido ou separada das outras
por uma linha em branco gera um aviso, e o build com --strict falha.

A mensagem do WhatsApp leva a frase em forma de pergunta e o link. O botão de
copiar usa o atributo data-clipboard-text, que o próprio Material trata.
"""

import html
import logging
import re

log = logging.getLogger("mkdocs.hooks.respostas_com_link")

PAGINAS = {"respostas-para-debate.md", "respostas-a-critica-pela-esquerda.md"}
RE_RESPOSTA = re.compile(r'<li(?: id="([^"]+)")?>\s*(?:<p[^>]*>)?<strong>(.+?)</strong>.*?(?=</li>)', re.S)


def on_page_content(conteudo, page, config, files):
    pagina = page.file.src_uri
    if pagina not in PAGINAS:
        return conteudo
    botoes = config.theme.get_env().get_template("partials/resposta.html")
    nomes = set()

    def acrescentar(item):
        nome, frase = item.group(1), html.unescape(item.group(2)).strip('"').rstrip(".")
        if not nome or nome in nomes:
            log.warning(
                '%s: a resposta a "%s" está sem nome, com nome repetido ou ao lado de uma linha em branco.',
                pagina,
                frase,
            )
            return item.group(0)
        nomes.add(nome)
        pergunta = f'"{frase}"' if frase.endswith("?") else f'"{frase}"?'
        link = f"{page.canonical_url}#{nome}"
        return item.group(0) + botoes.render(frase=frase, pergunta=pergunta, link=link)

    return RE_RESPOSTA.sub(acrescentar, conteudo)
