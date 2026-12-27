"""Conserta a busca do site em português: acentos, palavras vazias e consulta com várias palavras.

A busca do Material roda o lunr num web worker, e o worker carrega o arquivo de
português (lunr.pt.min.js) para montar o pipeline. Este hook acrescenta ao fim
desse arquivo, já copiado para o site, um trecho que muda quatro coisas:

- acentos: "eleicoes" acha "eleições", e vice-versa. O acento sai do índice,
  antes do stemmer, para cada palavra das páginas, e da consulta, no QueryLexer
  do lunr, antes de a busca interpretar o texto digitado. Tirar o acento só no
  índice não basta: o Material compara os termos digitados com os termos do
  índice para marcar os que "faltam" no resultado, e marcaria como faltando toda
  palavra digitada com acento;
- palavras vazias: o lunr deixa "de", "do" e "que" fora do índice, mas o Material
  põe um "*" no fim de cada palavra digitada, e "de*" casa com "debate" e
  "deputado". Por isso "foro de são paulo" trazia 86 resultados, com páginas sem
  relação na frente. As palavras vazias saem também da consulta, com as de
  pergunta que faltam na lista do lunr ("quais", "onde");
- várias palavras: quem tem todas passa na frente de quem tem só algumas, e quem
  tem todas no título vem antes ainda. Exigir todas não serve, porque esconde a
  página certa quando uma palavra não está nela. De palavra com hífen, como
  "ex-presidiário", a busca procura só a parte longa, porque "ex" acha o site todo;
  a curta só conta para o resultado não avisar que ela está ausente;
- algarismos: com muitas datas no índice, o lunr confunde partes dele, e "lula 3"
  dava erro e não achava nada.

Em 208 buscas de teste, a página certa passou de 108 para 153 vezes em primeiro lugar.

O trecho vai no arquivo gerado, e não numa cópia em overrides/, para continuar
valendo quando o Material atualizar o lunr. Se o arquivo sumir (por exemplo, se
a busca deixar de usar português) ou mudar de formato, o hook avisa, e o build
com --strict falha.

As aspas, os parênteses e a pontuação colados nas palavras são separados pela
opção "separator" da busca, no mkdocs.yml.
"""

import logging
import re
import unicodedata
from pathlib import Path

log = logging.getLogger("mkdocs.hooks.busca_sem_acento")

MARCA = "/* wikipolitico: busca sem acento */"

# Faltam na lista do lunr. "Cadê" e "pros" ficam de fora por causa do Cade e do PROS.
MAIS_VAZIAS = "quais quanto quanta quantos quantas onde porque sobre pra pro ser ter"

JS = MARCA + r"""
(function (lunr) {
  if (!lunr || !lunr.pt || lunr.pt.semAcento) return;
  var tirar = function (s) { return String(s).normalize("NFD").replace(/[̀-ͯ]/g, ""); };
  var semAcento = function (token) { return token.update(tirar); };
  lunr.Pipeline.registerFunction(semAcento, "semAcento-pt");

  var original = lunr.pt;
  var pt = function () {
    original.call(this);
    this.pipeline.before(lunr.pt.stemmer, semAcento);
    if (this.searchPipeline) this.searchPipeline.before(lunr.pt.stemmer, semAcento);
  };
  Object.keys(original).forEach(function (k) { pt[k] = original[k]; });
  pt.semAcento = true;
  lunr.pt = pt;

  var vazias = new Set("PALAVRAS_VAZIAS".split(" "));
  var Lexer = lunr.QueryLexer;
  var LexerPt = function (str) {
    str = tirar(str).replace(/-+\*/g, "");  // o "*" de quem ainda digita "ex-" acharia tudo e travaria a busca
    Lexer.call(this, vazias.has(str.toLowerCase().replace(/^[+-]/, "")) ? "" : str);
  };
  LexerPt.prototype = Lexer.prototype;
  Object.keys(Lexer).forEach(function (k) { LexerPt[k] = Lexer[k]; });
  lunr.QueryLexer = LexerPt;

  // O lunr identifica cada nó do índice colando a letra e o número do nó seguinte.
  // Quando a letra é um algarismo, nós diferentes ficam iguais. A vírgula separa.
  lunr.TokenSet.prototype.toString = function () {
    var ramos = this.edges;
    return this._str || Object.keys(ramos).sort().reduce(function (texto, letra) {
      return texto + letra + ramos[letra].id + ",";
    }, this.final ? "1" : "0");
  };

  // A consulta chega como "foro* paulo* -bolsonaro".
  var buscar = lunr.Index.prototype.search;
  lunr.Index.prototype.search = function (consulta) {
    var curtas = [];
    consulta = tirar(consulta)
      .replace(/(^|\s)[^\s-]\S*-[^\s*]\S*/g, function (palavra) {
        var partes = palavra.trim().split("-");
        var longas = partes.filter(function (p) { return p.length > 4; });
        if (!longas.length) return " " + partes.join(" ");
        curtas = curtas.concat(partes.filter(function (p) { return p.length < 5; }));
        return " " + longas.join(" ");
      })
      .replace(/(^|\s)(\+?\d)\*/g, "$1$2");  // o "2" de "caixa 2" não é o começo de "2020"

    var comCurtas = {};
    if (curtas.length) buscar.call(this, curtas.join(" ")).forEach(function (r) { comCurtas[r.ref] = r.matchData; });
    var palavras = consulta.split(/\s+/)
      .filter(function (p) { return p && p[0] !== "-"; })
      .map(function (p) { return p.replace(/[+*]/g, "").toLowerCase(); });

    return buscar.call(this, consulta).map(function (r) {
      var achadas = r.matchData.metadata;
      if (comCurtas[r.ref]) r.matchData.combine(comCurtas[r.ref]);
      curtas.forEach(function (p) { if (vazias.has(p)) achadas[p] = {}; });  // o "sem" de "sem-terra" não está no índice
      var temTodas = function (noTitulo) {
        return palavras.every(function (p) {
          return Object.keys(achadas).some(function (a) {
            return a.startsWith(p) && (!noTitulo || achadas[a].title);
          });
        });
      };
      if (temTodas(false)) r.score *= 300;  // de 50 a 300, a ordem quase não muda
      if (temTodas(true)) r.score *= 10;
      return r;
    });
  };
})(self.lunr);
"""


def _sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c))


def on_post_build(config, **kwargs):
    alvo = Path(config["site_dir"]) / "assets" / "javascripts" / "lunr" / "min" / "lunr.pt.min.js"
    if not alvo.exists():
        log.warning("Arquivo %s não encontrado: a busca vai diferenciar acentos.", alvo)
        return
    texto = alvo.read_text(encoding="utf-8")
    if MARCA in texto:
        return
    vazias = re.search(r'generateStopWordFilter\("([^"]+)"', texto)
    if not vazias:
        log.warning("Lista de palavras vazias não encontrada em %s: a busca vai trazer resultados sem relação.", alvo)
        return
    js = JS.replace("PALAVRAS_VAZIAS", _sem_acento(f"{vazias.group(1)} {MAIS_VAZIAS}"))
    alvo.write_text(texto.rstrip() + "\n" + js, encoding="utf-8")
