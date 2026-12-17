# Lançar uma versão

A lista de cada versão, na ordem. A CI dos instaladores (`.github/workflows/instaladores.yml`) faz o pesado; isto é o
que fica com quem lança.

1. **A versão:** o `version` do `pyproject.toml`, sempre com os três números (`1.1.0`, `2.5.0`, `15.34.102`; nunca
   `1.1`), e o `version` e o `date-released` do `CITATION.cff`. A tag é a versão inteira com o `v`: `1.1.0` → `v1.1.0`
   (a CI recusa outra).
2. **As notas:** as novidades que o aplicativo mostra (`src/sh_analyzer_gui/recursos/novidades.md` e
   `novidades.en.md`), com a versão nova em cima das anteriores, e o `empacotamento/notas-da-versao.md` (o corpo da
   release), só com a versão nova: a página das releases já mostra as anteriores (um teste cobra os dois).
   Depois, `empacotamento/changelog.py` refaz o `CHANGELOG.md` a partir das novidades (um teste cobra que esteja em dia).
   E `scripts/ci.sh readme` refaz a foto do aplicativo no README, com a versão nova no rodapé (um teste cobra).
3. **A CI inteira verde** (`scripts/ci.sh`) e, de preferência, um "Run workflow" dos Instaladores no `main` antes da
   tag (o macOS e o AppImage são os que mais mudam por fora).
4. **A tag anotada** no commit da versão (o firmware que vai junto leva o `git describe`, que só vê as anotadas):

   ```bash
   git tag -a v1.1.0 -m "SH-Analyzer v1.1.0"
   git push origin v1.1.0
   ```

5. **O rascunho da release:** a CI o cria com o `.deb`, o `.tar.gz`, o `.exe`, o AppImage (e o `.zsync` dele), os `.dmg`, o SBOM
   (`sh-analyzer-vX.Y.Z.cdx.json`, CycloneDX: `empacotamento/sbom.sh`) e o `SHA256SUMS`, e guarda no GitHub o atestado
   de procedência de cada arquivo (`actions/attest-build-provenance`). O AppImage e os `.dmg` só entram se passaram
   nos testes deles: confira se estão lá (senão, o log do job diz por quê; repetir só
   os jobs que falharam completa o mesmo rascunho). Antes de publicar, confira um instalador
   baixado do rascunho: `gh attestation verify ARQUIVO --repo Canela-san/SH-Analyzer` e `sha256sum -c SHA256SUMS
   --ignore-missing`. Revise as notas e publique. Publicar dispara o `apt.yml`, que põe o `.deb` no repositório apt.
6. **O falso positivo do Defender** (o instalador não é assinado, e o PyInstaller às vezes é acusado): envie o
   `.exe` publicado em <https://www.microsoft.com/wdsi/filesubmission>, como **Software developer**, marcando
   "Incorrectly detected as malware/malicious" (mesmo sem acusação ainda: a análise prévia evita o aviso para os
   outros). A resposta chega por e-mail em alguns dias.
7. **A loja e o winget:** o `.msix` (o artefato `loja` dos Instaladores) e o manifesto do winget (o artefato do workflow
   **winget**, que roda ao publicar) vão no nome do dono do projeto: `empacotamento/LOJA.md`.
8. **Conferir de fora:** o `apt upgrade` num Ubuntu com a versão anterior, e o aviso de versão nova no Windows e no AppImage.
