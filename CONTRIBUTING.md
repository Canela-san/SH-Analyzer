# Como contribuir

Relatos de defeito, ideias, correções no texto e código são bem-vindos, em português ou em inglês.

## Antes de escrever código

- **Um defeito:** abra uma [issue](https://github.com/Canela-san/SH-Analyzer/issues/new/choose) com o modelo "Defeito". No
  aplicativo, a ação "Relatar um problema…" (Ctrl+K) junta num `.zip` o registro e a versão, sem as suas capturas.
- **Uma função nova:** abra a issue antes do código. O [plano mestre](docs/master-plan.md) lista o que já está previsto.
- **Uma falha de segurança:** siga o [SECURITY.md](SECURITY.md), e não uma issue pública.

## O ambiente

Você precisa do [uv](https://docs.astral.sh/uv/) e do Python 3.13 ou mais novo. Nenhum teste precisa da placa.

```bash
uv run --extra gui --extra placa python -m sh_analyzer_gui   # abrir o aplicativo
scripts/ci.sh formatar                                       # o formato e a ordem dos imports
scripts/ci.sh rapido                                         # antes de cada commit
scripts/ci.sh                                                # tudo o que a CI do GitHub roda
```

## As regras do código

A [arquitetura](docs/software-architecture.md) explica as camadas e traz as receitas (um módulo novo, uma vista nova, uma
análise nova). As que a CI cobra:

- o motor (`src/supraharmonicos/`) não conhece a interface nem a placa, e não importa o Qt;
- a interface (`src/sh_analyzer_gui/`) fala com o motor só pela `supraharmonicos.api`;
- nenhuma conta pesada roda na thread da interface;
- o número de erros do pyright e o de funções complexas só podem cair;
- todo texto da tela passa pela tradução e tem o inglês em `recursos/traducoes/en.json`.

Os nomes e os comentários do código são em português ([ADR 0005](docs/adr/0005-portuguese-identifiers.md)).

## Os commits e o pull request

- Cada commit faz uma coisa e diz, em português, o que muda para quem usa ou mantém o programa.
- O pull request sai de um branch seu para o `main` e preenche o modelo.

**Pronto** quer dizer:

- [ ] a CI está verde;
- [ ] o que mudou tem teste, e um defeito corrigido tem um teste que falhava antes;
- [ ] o guia foi atualizado nos dois idiomas, se a tela mudou;
- [ ] um número medido (o tempo, a memória, o erro) acompanha o que diz ser mais rápido ou mais exato;
- [ ] nenhuma captura, senha ou dado pessoal foi junto.

## A licença da sua contribuição

O projeto é distribuído sob a [PolyForm Noncommercial 1.0.0](LICENSE), e o autor vende
[licenças comerciais](docs/commercial-use.md) dele. Ao enviar uma contribuição, você declara que pode enviá-la (ela é sua, ou
você tem autorização) e autoriza o autor do projeto a distribuí-la sob essa licença e também sob as licenças comerciais, sem
pagamento. Os direitos autorais da sua parte continuam seus, e o histórico do Git guarda o seu nome.

Se você não concorda com isso, abra uma issue com a ideia: ela ajuda do mesmo jeito.
