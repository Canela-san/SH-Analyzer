# Segurança

## As versões que recebem correção

Só a [última versão](https://github.com/Canela-san/SH-Analyzer/releases/latest).

## Como relatar uma falha

Não abra uma issue com os detalhes: ela é pública.

1. Na aba [Security](https://github.com/Canela-san/SH-Analyzer/security) do repositório, use "Report a vulnerability". Só o
   autor lê o relato.
2. Se o botão não aparecer, abra uma issue dizendo apenas "preciso relatar uma falha de segurança", sem mais nada, e o autor
   responde com um canal particular.

Conte a versão, o sistema, os passos e o que alguém mal-intencionado conseguiria fazer. O projeto é mantido por uma pessoa
só: a resposta costuma levar até uma semana.

## O que interessa

- um arquivo (`.bin`, `.csv`, `.h5`, `.shproj`, um pacote `.zpaq.tar`) que executa código ou escreve fora da pasta esperada;
- a conexão com a placa: a chave do SSH, as senhas, os comandos enviados;
- a atualização e a conferência dos instaladores.

As extensões e o console Python rodam com as permissões de quem usa o aplicativo: isso é de propósito, e o aplicativo avisa. Um
jeito de rodá-los **sem** que a pessoa peça é uma falha.

## Como conferir um instalador

Cada versão traz o `SHA256SUMS` e um atestado de que saiu deste repositório:

```bash
gh attestation verify ARQUIVO --repo Canela-san/SH-Analyzer
```
