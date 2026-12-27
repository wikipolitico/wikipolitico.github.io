# Wiki Político

**Não é opinião. É o documento.**

Acervo para enfrentar, com fatos, as narrativas fabricadas pela grande mídia corporativa e pelas redes de desinformação. Cada afirmação vem com a fonte ao lado, de preferência a fonte primária. Publicado em https://wikipolitico.com.br.

## Como contribuir

- No fim de cada página do site há o botão "Sugerir link ou apontar erro", que abre uma sugestão aqui no GitHub.
- Mande o link, a página do site onde ele entra e o que ele desmente ou prova. Se houver documento primário (decisão judicial, dado oficial, documento público), mande também.
- Não servem: print sem fonte, boato, post de rede social sem origem e opinião sem fato.
- Toda sugestão é verificada e revisada antes de entrar, e pode ser publicada com outra redação.

## Como editar

- O conteúdo fica em `docs/`. Cada tema é um arquivo em `docs/temas/`.
- Cada envio para a branch `main` publica o site automaticamente pelo GitHub Actions.
- Para ver o site no seu computador antes de enviar:

  ```sh
  uv run --with-requirements requirements.txt mkdocs serve
  ```

## Manutenção

- Links fora do ar continuam no lugar deles, marcados logo depois com o aviso *fora do ar em DD/MM/AAAA* e um atalho para buscar a cópia no Internet Archive. Não há lista separada: o aviso na página é o único registro. Depois de marcar ou recuperar um link, rode `manutencao/gerar_links_fora_do_ar.py`, que regrava o `.lycheeignore`.
- [manutencao/links-redirecionando.md](manutencao/links-redirecionando.md): links que redirecionam para outra página e precisam de revisão.
- Toda segunda-feira o workflow "Verificar links" confere os links do site e testa de novo os que deram erro, com `manutencao/conferir_links_quebrados.py`. Quando um link continua quebrado por uma semana, ou sem resposta por três, o workflow falha e o GitHub avisa por e-mail a conta dona do repositório. A lista do que resolver fica no resumo da execução, na aba Actions. Os links já marcados como fora do ar estão em `.lycheeignore` e não são conferidos de novo.
- As visitas são medidas pelo [GoatCounter](https://wikipolitico.goatcounter.com), que não usa cookies nem guarda dados pessoais. O código da conta fica em `mkdocs.yml` (`extra.analytics.property`), e o script, em `overrides/partials/integrations/analytics/custom.html`.

## Licença

- **Textos:** [Creative Commons Atribuição-CompartilhaIgual 4.0](LICENSE) (CC BY-SA 4.0). Qualquer pessoa pode copiar, adaptar e publicar, inclusive com fim comercial, desde que cite o Wiki Político, com o link da página, e mantenha a mesma licença.
- **Código** (`hooks/`, `overrides/`, `manutencao/`, `.github/`, `mkdocs.yml` e `docs/stylesheets/`): [MIT](LICENSE-CODIGO).
- **Não entram na licença**, porque são de outros autores: os documentos de `docs/documentos/`, os trechos citados de reportagens, livros e vídeos e a fonte Roboto, que tem [licença própria](hooks/fontes/OFL.txt).
