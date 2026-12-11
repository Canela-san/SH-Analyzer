"""O pacote MSIX da Microsoft Store (DIS-01): a mesma pasta do PyInstaller, com o manifesto e os ícones que o Windows pede. Os
instaladores da release não mudam; a loja é um caminho a mais, e o único gratuito sem o aviso do SmartScreen, porque é a
Microsoft que assina.

    python empacotamento/msix.py PASTA_DO_APP SAIDA --versao 1.4.3 --makeappx CAMINHO [--so-a-pasta]

**A identidade** (o nome do pacote, o ``CN=`` do editor e o nome dele na loja) é dada pela Microsoft no cadastro, em *Partner
Center → o aplicativo → Identidade do produto*. Ela entra por ``SH_LOJA_NOME``, ``SH_LOJA_EDITOR`` e ``SH_LOJA_EDITOR_VISIVEL``;
sem elas, vale a de teste, com a qual a CI assina (com um certificado dela), instala, abre e remove o pacote. O da loja vai sem
assinatura. O passo a passo do cadastro e os textos da página estão em ``empacotamento/LOJA.md``.

**Dentro do pacote,** o aplicativo roda como sempre (``runFullTrust``: o USB, o SSH da placa e os arquivos do usuário), abre os
``.shproj`` e não procura o instalador de uma versão nova: quem atualiza é a loja (``servicos/versao_nova.py``, ``loja``).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import quoteattr

RAIZ = Path(__file__).resolve().parents[1]
EXECUTAVEL = "sh-analyzer-gui.exe"
COMANDO = "sh-analyzer.exe"
"""O nome que abre o aplicativo num terminal (o *alias* do pacote); a CI o usa para conferir o instalado."""
ICONES = {  # o nome no manifesto: o lado em pixels (a escala de 100 %) e as outras escalas
    "Square44x44Logo": (44, (100, 200, 400)),
    "Square150x150Logo": (150, (100, 200, 400)),
    "StoreLogo": (50, (100, 200, 400)),
}
LADOS_NA_BARRA = (16, 24, 32, 48, 256)
"""Os ícones sem fundo da barra de tarefas e do Explorador (``targetsize-N_altform-unplated``)."""


@dataclass(frozen=True)
class Identidade:
    """O que a Microsoft atribui ao aplicativo no cadastro."""

    nome: str = "SHAnalyzer.Teste"
    editor: str = "CN=SH-Analyzer Teste"
    editor_visivel: str = "SH-Analyzer"

    @classmethod
    def do_ambiente(cls) -> Identidade:
        nomes = ("SH_LOJA_NOME", "SH_LOJA_EDITOR", "SH_LOJA_EDITOR_VISIVEL")
        valores = [os.environ.get(n, "").strip() for n in nomes]
        if not any(valores):
            return cls()
        if not all(valores):
            raise SystemExit(f"a identidade da loja pede as três variáveis: {', '.join(nomes)}")
        return cls(*valores)


def versao_de_quatro(versao: str) -> str:
    """``1.4.3`` → ``1.4.3.0``: a loja pede quatro números, o último sempre zero (ela o reserva para si)."""
    achado = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", versao)
    if achado is None:
        raise SystemExit(f"a versão {versao!r} não é X.Y.Z")
    return ".".join(achado.groups()) + ".0"


def manifesto(versao: str, identidade: Identidade) -> str:
    a = quoteattr
    return f"""<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
         xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
         xmlns:uap3="http://schemas.microsoft.com/appx/manifest/uap/windows10/3"
         xmlns:desktop="http://schemas.microsoft.com/appx/manifest/desktop/windows10"
         xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
         IgnorableNamespaces="uap uap3 desktop rescap">
  <Identity Name={a(identidade.nome)} Publisher={a(identidade.editor)}
            Version={a(versao_de_quatro(versao))} ProcessorArchitecture="x64" />
  <Properties>
    <DisplayName>SH-Analyzer</DisplayName>
    <PublisherDisplayName>{identidade.editor_visivel.replace("&", "&amp;").replace("<", "&lt;")}</PublisherDisplayName>
    <Description>Captura e análise de supraharmônicos (2 a 150 kHz)</Description>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>
  <Resources>
    <Resource Language="pt-BR" />
    <Resource Language="en-US" />
  </Resources>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.17763.0" MaxVersionTested="10.0.26100.0" />
  </Dependencies>
  <Capabilities>
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
  <Applications>
    <Application Id="SHAnalyzer" Executable="{EXECUTAVEL}" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="SH-Analyzer" Description="Captura e análise de supraharmônicos (2 a 150 kHz)"
                          BackgroundColor="transparent" Square150x150Logo="Assets\\Square150x150Logo.png"
                          Square44x44Logo="Assets\\Square44x44Logo.png" />
      <Extensions>
        <uap:Extension Category="windows.fileTypeAssociation">
          <uap:FileTypeAssociation Name="shproj">
            <uap:DisplayName>Projeto do SH-Analyzer</uap:DisplayName>
            <uap:SupportedFileTypes><uap:FileType>.shproj</uap:FileType></uap:SupportedFileTypes>
          </uap:FileTypeAssociation>
        </uap:Extension>
        <uap3:Extension Category="windows.appExecutionAlias" Executable="{EXECUTAVEL}"
                        EntryPoint="Windows.FullTrustApplication">
          <uap3:AppExecutionAlias><desktop:ExecutionAlias Alias="{COMANDO}" /></uap3:AppExecutionAlias>
        </uap3:Extension>
      </Extensions>
    </Application>
  </Applications>
</Package>
"""


def nomes_dos_icones() -> dict[str, int]:
    """O arquivo de cada ícone e o lado dele em pixels."""
    nomes = {}
    for nome, (lado, escalas) in ICONES.items():
        for escala in escalas:
            nomes[f"{nome}.png" if escala == 100 else f"{nome}.scale-{escala}.png"] = lado * escala // 100
    for lado in LADOS_NA_BARRA:
        nomes[f"Square44x44Logo.targetsize-{lado}_altform-unplated.png"] = lado
    return nomes


def montar(pasta_do_app: Path, pacote: Path, versao: str, identidade: Identidade) -> Path:
    """A pasta que o ``makeappx`` empacota: o aplicativo, os ícones e o ``AppxManifest.xml``."""
    if not (pasta_do_app / EXECUTAVEL).is_file():
        raise SystemExit(f"{pasta_do_app} não é a pasta do PyInstaller (sem o {EXECUTAVEL})")
    sys.path.insert(0, str(RAIZ / "empacotamento"))
    import receita

    shutil.copytree(pasta_do_app, pacote)
    recursos = pacote / "Assets"
    recursos.mkdir()
    lados = nomes_dos_icones()
    (pequeno, os_pequenos), (grande, _) = receita.LADOS_DO_ICONE
    pequenos = tuple(sorted({lado for lado in lados.values() if lado <= max(os_pequenos)}))
    grandes = tuple(sorted({lado for lado in lados.values() if lado > max(os_pequenos)}))
    desenhos = dict(receita._pngs(((pequeno, pequenos), (grande, grandes))))
    for nome, lado in lados.items():
        (recursos / nome).write_bytes(desenhos[lado])
    (pacote / "AppxManifest.xml").write_text(manifesto(versao, identidade), encoding="utf-8")
    return pacote


def indexar_os_icones(pacote: Path, makepri: Path) -> None:
    """O ``resources.pri``: o índice com que o Windows escolhe o ícone da escala da tela. Só os ícones entram nele (o
    ``makepri`` indexaria os milhares de arquivos do aplicativo)."""
    with tempfile.TemporaryDirectory() as temporaria:
        so_os_icones = Path(temporaria) / "icones"
        shutil.copytree(pacote / "Assets", so_os_icones / "Assets")
        shutil.copy(pacote / "AppxManifest.xml", so_os_icones)
        configuracao = Path(temporaria) / "priconfig.xml"
        subprocess.run([str(makepri), "createconfig", "/cf", str(configuracao), "/dq", "pt-BR", "/o"], check=True)
        subprocess.run(
            [str(makepri), "new", "/pr", str(so_os_icones), "/cf", str(configuracao)]
            + ["/mn", str(so_os_icones / "AppxManifest.xml"), "/of", str(pacote / "resources.pri"), "/o"],
            check=True,
        )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Monta o MSIX da Microsoft Store com a pasta do PyInstaller.")
    p.add_argument("pasta_do_app", type=Path)
    p.add_argument("saida", type=Path)
    p.add_argument("--versao", required=True, help="X.Y.Z")
    p.add_argument("--makeappx", type=Path, help="o makeappx.exe do Windows SDK (o makepri.exe fica ao lado dele)")
    p.add_argument("--so-a-pasta", action="store_true", help="monta a pasta do pacote e para")
    args = p.parse_args(argv)
    if args.makeappx is None and not args.so_a_pasta:
        p.error("diga o --makeappx, ou --so-a-pasta")
    args.saida.mkdir(parents=True, exist_ok=True)
    pacote = args.saida / "pacote"
    shutil.rmtree(pacote, ignore_errors=True)
    identidade = Identidade.do_ambiente()
    montar(args.pasta_do_app, pacote, args.versao, identidade)
    if args.so_a_pasta:
        sys.stdout.write(f"{pacote}\n")
        return 0
    indexar_os_icones(pacote, args.makeappx.with_name("makepri.exe"))
    destino = args.saida / f"sh-analyzer-{args.versao}-windows-x64.msix"
    subprocess.run([str(args.makeappx), "pack", "/o", "/d", str(pacote), "/p", str(destino)], check=True)
    shutil.rmtree(pacote)
    sys.stdout.write(f"{destino}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
