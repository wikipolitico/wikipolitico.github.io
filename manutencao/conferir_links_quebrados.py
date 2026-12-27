"""Confere de novo os links que o lychee acusou e avisa dos que quebraram mesmo.

O lychee acusa mais de cem endereços toda semana, e quase todos abrem no Brasil:
o Planalto, sozinho, recusa uns 80 pedidos do servidor do GitHub. Se o workflow
falhasse com qualquer erro, falharia sempre. Como não falhava nunca, link morto
passava meses sem ninguém ver.

Aqui só os acusados são testados de novo, um a um, e cada um cai num grupo:

  quebrado       a página responde 404, 410 ou erro do servidor (5xx), o domínio
                 não existe ou o vídeo saiu do YouTube, três vezes seguidas
  sem resposta   o servidor não atende
  abriu          o erro era passageiro

O workflow falha, e o GitHub avisa por e-mail, quando o link continua quebrado uma
semana depois da primeira vez, ou sem resposta três semanas depois. A espera existe
porque site cai e volta: em 30/11/2026, O Cafezinho inteiro respondeu 404 por um
dia. A data da primeira vez fica num arquivo que uma verificação passa para a
seguinte. Não contam os sites de RECUSAM_O_GITHUB, que abrem no Brasil: deles, o
silêncio não quer dizer nada.

Para resolver um link: trocar pelo endereço novo ou marcar como fora do ar na
página e rodar gerar_links_fora_do_ar.py. Se ele abre no Brasil e só recusa o
GitHub, acrescentar o domínio a RECUSAM_O_GITHUB.

Uso:
    py manutencao/conferir_links_quebrados.py lychee/out.md links-quebrados.json
"""
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

CURL = "curl.exe" if os.name == "nt" else "curl"
NAVEGADOR = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/143.0 Safari/537.36")
PAUSAS = (20, 40)  # segundos antes da segunda e da terceira tentativa
# dias desde a primeira falha até avisar: a segunda e a quarta verificação seguidas,
# com um dia de folga porque o cron semanal atrasa ou adianta algumas horas
PRAZO = {"quebrado": 6, "sem resposta": 20}

# não atendem o servidor do GitHub, mas estavam no ar em 27/12/2026
RECUSAM_O_GITHUB = (
    "brasilagro.com.br",
    "fgv.br",
    "inep.gov.br",
    "inss.gov.br",
    "memoriasreveladas.gov.br",
    "mpba.mp.br",
    "mprj.mp.br",
    "planalto.gov.br",
    "unasus.gov.br",
    "washingtonpost.com",
    "wikileaks.org",
)

# as linhas do relatório em Markdown do lychee
RE_PAGINA = re.compile(r"^### \S+ in (\S+)")
RE_ACUSADO = re.compile(r"^\* \[[^\]]+\] <([^>]+)>(?: \(at (\d+):\d+\))?")
RE_TOTAL = re.compile(r"^\| \S+ (?:Errors|Timeouts)\s*\|\s*(\d+)")
RE_VIDEO = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/)|youtu\.be/)([\w-]{11})")


def ler_relatorio(texto):
    """Cada endereço acusado, com a página e a linha em que aparece."""
    acusados, pagina, total = {}, None, 0
    for linha in texto.splitlines():
        if m := RE_TOTAL.match(linha):
            total += int(m.group(1))
        elif m := RE_PAGINA.match(linha):
            pagina = m.group(1).replace("\\", "/")
        elif m := RE_ACUSADO.match(linha):
            acusados.setdefault(m.group(1), []).append((pagina, m.group(2) or "1"))
    if total and not acusados:
        raise SystemExit("o relatório do lychee mudou de formato: ajustar ler_relatorio")
    return acusados


def testar(url):
    """O grupo do endereço agora e o motivo."""
    # a página do YouTube responde 200 até para vídeo apagado; o oembed, não
    video = RE_VIDEO.search(url)
    alvo = ("https://www.youtube.com/oembed?format=json&url="
            f"https://www.youtube.com/watch?v={video.group(1)}") if video else url
    curl = subprocess.run(
        [CURL, "-s", "-L", "--compressed", "-m", "25", "-A", NAVEGADOR,
         "-o", os.devnull, "-w", "%{http_code}", alvo],
        capture_output=True, text=True,
    )
    codigo = curl.stdout.strip()
    if curl.returncode == 6:
        return "quebrado", "domínio não existe"
    if curl.returncode:
        return "sem resposta", f"sem resposta (curl {curl.returncode})"
    if video:
        fora = codigo in ("400", "403", "404")
        return ("quebrado", f"vídeo indisponível ({codigo})") if fora else ("abriu", codigo)
    if codigo in ("404", "410") or codigo.startswith("5"):
        return "quebrado", codigo
    return "abriu", codigo


def conferir(urls):
    """O grupo de cada endereço; quebrado, só se for nas três tentativas."""
    def rodada(lista):
        with concurrent.futures.ThreadPoolExecutor(12) as executor:
            return dict(zip(lista, executor.map(testar, lista)))

    situacao = rodada(list(urls))
    for pausa in PAUSAS:
        quebrados = [url for url, (grupo, _) in situacao.items() if grupo == "quebrado"]
        if not quebrados:
            break
        time.sleep(pausa)
        situacao.update(rodada(quebrados))
    return situacao


def separar(situacao, antes, hoje):
    """Quem passou do prazo, quem ainda está em observação e quem só recusa o GitHub."""
    vencidos, novos, recusam = [], [], []
    for url, (grupo, motivo) in sorted(situacao.items()):
        if grupo == "abriu":
            continue
        site = "." + (urlsplit(url).hostname or "")
        if grupo == "sem resposta" and site.endswith(tuple(f".{d}" for d in RECUSAM_O_GITHUB)):
            recusam.append(url)
            continue
        desde = date.fromisoformat(antes.get(url, hoje.isoformat()))
        venceu = (hoje - desde).days >= PRAZO[grupo]
        (vencidos if venceu else novos).append((url, motivo, desde))
    return vencidos, novos, recusam


def resumo(vencidos, novos, recusam, acusados):
    def item(url, motivo, desde):
        paginas = ", ".join(dict.fromkeys(pagina for pagina, _ in acusados[url]))
        return f"- {motivo}, desde {desde:%d/%m/%Y}: <{url}> em {paginas}"

    linhas = []
    if vencidos:
        linhas += [f"## {len(vencidos)} para resolver", "",
                   "Trocar pelo endereço novo ou marcar como fora do ar na página.", "",
                   *(item(*v) for v in vencidos), ""]
    else:
        linhas += ["## Nada para resolver", ""]
    if novos:
        linhas += [f"## {len(novos)} em observação", "",
                   "Podem voltar sozinhos. O workflow falha e avisa se continuarem quebrados "
                   "por uma semana ou sem resposta por três.", "",
                   *(item(*n) for n in novos), ""]
    if recusam:
        linhas += [f"{len(recusam)} endereços são de sites que recusam o servidor do GitHub e "
                   "abrem no Brasil.", "",
                   "<details><summary>Ver quais</summary>", "",
                   *(f"- <{url}>" for url in recusam), "", "</details>", ""]
    return "\n".join(linhas)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__.rsplit("Uso:", 1)[-1].strip())
    relatorio, historico = map(Path, sys.argv[1:])
    acusados = ler_relatorio(relatorio.read_text(encoding="utf-8"))
    antes = json.loads(historico.read_text(encoding="utf-8")) if historico.exists() else {}
    situacao = conferir(acusados)

    vencidos, novos, recusam = separar(situacao, antes, date.today())
    historico.write_text(
        json.dumps({url: desde.isoformat() for url, _, desde in vencidos + novos}, indent=2),
        encoding="utf-8")

    texto = resumo(vencidos, novos, recusam, acusados)
    print(texto)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as saida:
            saida.write(texto)
    if os.environ.get("GITHUB_ACTIONS"):  # aparecem no alto da página da execução
        for url, motivo, _ in vencidos:
            pagina, linha = acusados[url][0]
            print(f"::error file={pagina},line={linha},title=Link quebrado::{motivo}: {url}")
    return 1 if vencidos else 0


if __name__ == "__main__":
    sys.exit(main())
