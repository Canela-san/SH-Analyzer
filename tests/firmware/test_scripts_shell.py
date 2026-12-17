"""Testes de ``scripts/BeagleBone_Setup.sh``, a interface entre o computador e a BeagleBone.

Rodam o script de verdade (bash), com programas FALSOS no PATH onde o real não pode ser usado (``ssh``, ``sudo``,
``date -s`` e ``sshfs``): o ssh falso roda o comando "remoto" aqui mesmo, num home falso. Marcados ``e2e``.
(O ``compactar_amostras`` virou Python: ``tests/motor/test_compactacao.py``.)
"""

import glob
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "BeagleBone_Setup.sh"
GIT = [
    "git",
    "-c",
    "user.name=Teste",
    "-c",
    "user.email=teste@exemplo",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "tag.gpgsign=false",
]

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(sys.platform != "linux" or shutil.which("bash") is None, reason="precisa de Linux com bash"),
]


def _executavel(caminho: Path, conteudo: str) -> Path:
    caminho.write_text(conteudo)
    caminho.chmod(0o755)
    return caminho


def _senhas_na_ram(bancada) -> list[str]:
    """As pastas de senha do sudo que o script deixa na "RAM" da placa durante um comando (têm de sumir no fim).
    Nos testes, a RAM é uma pasta do teste (SH_ANALYZER_RAM), e não /dev/shm, que os testes em paralelo dividem."""
    return sorted(glob.glob(str(bancada.ram / "sh-analyzer.*")))


@pytest.fixture
def bancada(tmp_path):
    """Um repositório de brinquedo com o script e um firmware/ mínimo, e um ssh falso que roda o comando "remoto"
    num home falso (``bancada.home``), lendo o stdin como o ssh de verdade."""
    if shutil.which("git") is None or shutil.which("tar") is None:
        pytest.skip("precisa de git e tar")
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "firmware").mkdir()
    shutil.copy2(SCRIPT, repo / "scripts" / SCRIPT.name)
    (repo / ".gitignore").write_text("firmware/VERSAO\nfirmware/ler_adc\n")
    (repo / "firmware" / "ler_adc.c").write_text("int main(void) { return 0; }\n")
    (repo / "firmware" / "Makefile").write_text("all:\n")
    _executavel(
        repo / "firmware" / "setup.sh",
        '#!/bin/bash\necho "setup rodou em $(basename "$PWD")"\n'
        'echo "senha do sudo pelo askpass: $("$SUDO_ASKPASS")"\n'
        'echo "PRU_C_DIR=${PRU_C_DIR:-}"\n',
    )
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run([*GIT, "add", "-A"], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "inicial"], cwd=repo, check=True)
    subprocess.run([*GIT, "tag", "-a", "v9.9", "-m", "v9.9"], cwd=repo, check=True)  # anotada, como as do projeto
    (repo / "firmware" / "ler_adc").write_text("binário compilado no PC: não pode ir\n")  # ignorado pelo git
    home = tmp_path / "home_bbb"
    home.mkdir()
    falsos = tmp_path / "falsos"
    falsos.mkdir()
    _executavel(falsos / "ssh", f'#!/bin/bash\ncd "{home}" && exec bash -c "${{@: -1}}"\n')

    b = SimpleNamespace()
    b.repo, b.home, b.falsos, b.tmp, b.ram = repo, home, falsos, tmp_path, tmp_path / "ram"
    b.ram.mkdir()

    def rodar(*args, **env_extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BBB_")}
        env.update(
            {
                "PATH": f"{falsos}:{os.environ['PATH']}",
                "XDG_CONFIG_HOME": str(tmp_path / "config"),
                "SH_ANALYZER_RAM": str(b.ram),
                "NO_COLOR": "1",
                **env_extra,
            }
        )
        return subprocess.run(
            ["bash", str(repo / "scripts" / SCRIPT.name), *args],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    def commit(mensagem):
        subprocess.run([*GIT, "commit", "-q", "-am", mensagem], cwd=repo, check=True)

    b.rodar, b.commit = rodar, commit
    return b


# ---------------------------------------------------------------------------
# Acesso: IP, usuário e senha informados uma vez
# ---------------------------------------------------------------------------


def test_askpass_responde_so_a_pedidos_de_senha():
    env = {**os.environ, "_SH_ANALYZER_ASKPASS": "1", "_SH_ANALYZER_SENHA": "s3nh@ com espaço"}
    r = subprocess.run(
        ["bash", str(SCRIPT), "debian@192.168.6.2's password: "],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert r.returncode == 0 and r.stdout == "s3nh@ com espaço\n"
    r = subprocess.run(
        ["bash", str(SCRIPT), "Enter passphrase for key '/home/x/.ssh/id_ed25519': "],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert r.returncode == 1 and r.stdout == ""  # a frase de uma chave não é a senha da placa


def test_opcao_vence_variavel_que_vence_o_arquivo_do_configurar(bancada):
    registro = bancada.tmp / "ssh_chamado"
    _executavel(
        bancada.falsos / "ssh",
        f'#!/bin/bash\nprintf "%s|%s\\n" "${{@: -2:1}}" "$_SH_ANALYZER_SENHA" >> "{registro}"\n'
        'echo "ssh: connect to host x port 22: No route to host" >&2\nexit 255\n',
    )
    config = bancada.tmp / "config" / "sh-analyzer" / "beaglebone.conf"
    config.parent.mkdir(parents=True)
    config.write_text("# comentário\nip=10.1.1.1\nusuario=fulano\nsenha=do arquivo\n")

    r = bancada.rodar("status")
    assert r.returncode == 1 and "não consegui entrar em fulano@10.1.1.1" in r.stderr
    assert "192.168.7.2" in r.stderr  # a dica do outro endereço da USB
    assert registro.read_text().splitlines()[-1] == "fulano@10.1.1.1|do arquivo"
    bancada.rodar("status", BBB_IP="10.2.2.2", BBB_SENHA="da variável")
    assert registro.read_text().splitlines()[-1] == "fulano@10.2.2.2|da variável"
    bancada.rodar("--ip", "10.3.3.3", "status", BBB_IP="10.2.2.2")
    assert registro.read_text().splitlines()[-1].startswith("fulano@10.3.3.3|")


def test_padroes_da_imagem_debian(bancada):
    registro = bancada.tmp / "ssh_chamado"
    _executavel(
        bancada.falsos / "ssh",
        f'#!/bin/bash\nprintf "%s|%s\\n" "${{@: -2:1}}" "$_SH_ANALYZER_SENHA" >> "{registro}"\nexit 255\n',
    )
    bancada.rodar("hora")
    assert registro.read_text().splitlines()[0] == "debian@192.168.6.2|temppwd"


def test_senha_recusada_e_chave_trocada_tem_dica(bancada):
    _executavel(
        bancada.falsos / "ssh", '#!/bin/bash\necho "debian@192.168.6.2: Permission denied (password)." >&2\nexit 255\n'
    )
    r = bancada.rodar("setup")
    assert r.returncode == 1 and "configurar" in r.stderr
    _executavel(
        bancada.falsos / "ssh", '#!/bin/bash\necho "WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!" >&2\nexit 255\n'
    )
    r = bancada.rodar("ssh")
    assert r.returncode == 1 and "ssh-keygen -R 192.168.6.2" in r.stderr


# ---------------------------------------------------------------------------
# hora (o antigo set_date.sh)
# ---------------------------------------------------------------------------


def test_hora_desconta_o_tempo_do_sudo_e_diz_o_erro(bancada):
    """O sudo falso demora 1 s e o date falso anota a hora que seria gravada, em vez de mudar o relógio."""
    gravada = bancada.tmp / "hora_gravada"
    _executavel(bancada.falsos / "sudo", '#!/bin/bash\nwhile [ "$1" != bash ]; do shift; done\nsleep 1\nexec "$@"\n')
    _executavel(
        bancada.falsos / "date",
        f'#!/bin/bash\nif [ "$1 $2" = "-u -s" ]; then echo "${{3#@}}" > "{gravada}"; '
        'exit 0; fi\nexec /usr/bin/date "$@"\n',
    )
    antes = float(subprocess.run(["/usr/bin/date", "-u", "+%s.%N"], capture_output=True, text=True, check=False).stdout)
    r = bancada.rodar("hora")
    assert r.returncode == 0, r.stdout + r.stderr
    assert 1.0 <= float(gravada.read_text()) - antes < 3.0  # a hora enviada mais o segundo gasto no sudo
    assert "acertado:" in r.stdout and "já estava certo" in r.stdout  # o relógio "de lá" é o daqui
    assert _senhas_na_ram(bancada) == []  # a senha do sudo não ficou na RAM


# ---------------------------------------------------------------------------
# enviar: só firmware/, com a versão e o plano B (sem copiar capturas)
# ---------------------------------------------------------------------------


def test_envia_so_o_firmware_versionado_com_a_versao(bancada):
    r = bancada.rodar("enviar")
    assert r.returncode == 0, r.stderr
    remoto = bancada.home / "firmware"
    assert sorted(p.name for p in remoto.iterdir()) == ["Makefile", "VERSAO", "ler_adc.c", "setup.sh"]
    assert (remoto / "VERSAO").read_text() == "v9.9\n"
    assert (remoto / "setup.sh").stat().st_mode & 0o111  # continua executável
    assert not (bancada.home / "firmware-anteriores").exists()
    assert "primeira cópia" in r.stdout and "firmware v9.9 na BeagleBone" in r.stdout
    assert "Próximo passo" in r.stdout and "setup" in r.stdout


def test_segundo_envio_guarda_o_plano_b_sem_as_capturas(bancada):
    assert bancada.rodar("enviar").returncode == 0
    remoto = bancada.home / "firmware"
    (remoto / "ler_adc").write_text("binário compilado na BeagleBone\n")
    (remoto / "T0.bin").write_bytes(b"\x00" * 4096)  # uma captura na pasta do firmware
    (remoto / "capturas").mkdir()
    (remoto / "capturas" / "x.bin").write_bytes(b"\x00" * 16)
    (bancada.repo / "firmware" / "ler_adc.c").write_text("int main(void) { return 1; }\n")
    bancada.commit("ler_adc novo")
    r = bancada.rodar("enviar")
    assert r.returncode == 0, r.stderr
    (plano_b,) = (bancada.home / "firmware-anteriores").iterdir()
    assert plano_b.name.endswith("_v9.9")
    assert sorted(p.name for p in plano_b.iterdir()) == ["Makefile", "VERSAO", "ler_adc", "ler_adc.c", "setup.sh"]
    assert "return 0" in (plano_b / "ler_adc.c").read_text()  # o código antigo, inteiro
    assert "return 1" in (remoto / "ler_adc.c").read_text()
    assert (remoto / "VERSAO").read_text().startswith("v9.9-1-g")
    assert (remoto / "T0.bin").stat().st_size == 4096 and (remoto / "capturas" / "x.bin").exists()  # nada apagado


def test_o_plano_b_guarda_as_subpastas_e_compila_de_la(bancada):
    """AQ-02: o ler_adc.c inclui os modulos/. O plano B é rodado da pasta dele (``cd <plano B> && ./setup.sh``): com os
    arquivos todos no alto, o ``make`` de lá não acharia os módulos."""
    modulos = bancada.repo / "firmware" / "modulos"
    modulos.mkdir()
    (modulos / "comum.c").write_text("/* antigo */\n")
    subprocess.run([*GIT, "add", "-A"], cwd=bancada.repo, check=True)
    bancada.commit("os módulos")
    assert bancada.rodar("enviar").returncode == 0
    (modulos / "comum.c").write_text("/* novo */\n")
    bancada.commit("outro módulo")
    assert bancada.rodar("enviar").returncode == 0
    (plano_b,) = (bancada.home / "firmware-anteriores").iterdir()
    assert (plano_b / "modulos" / "comum.c").read_text() == "/* antigo */\n"
    assert (bancada.home / "firmware" / "modulos" / "comum.c").read_text() == "/* novo */\n"


def test_recusa_firmware_com_mudancas_nao_commitadas(bancada):
    (bancada.repo / "firmware" / "ler_adc.c").write_text("int main(void) { return 2; }\n")
    r = bancada.rodar("enviar")
    assert r.returncode == 1 and "mudanças não commitadas" in r.stderr and "ler_adc.c" in r.stderr
    assert not (bancada.home / "firmware").exists()
    r = bancada.rodar("enviar", "--forcar")
    assert r.returncode == 0, r.stderr
    assert (bancada.home / "firmware" / "VERSAO").read_text() == "v9.9-dirty\n"


def test_simular_nao_escreve_nem_envia(bancada):
    r = bancada.rodar("enviar", "--simular")
    assert r.returncode == 0 and "--simular" in r.stdout and "ler_adc.c" in r.stdout
    assert not (bancada.home / "firmware").exists() and not (bancada.repo / "firmware" / "VERSAO").exists()


# ---------------------------------------------------------------------------
# setup e ssh: o sudo de lá sem perguntar, e sem deixar a senha para trás
# ---------------------------------------------------------------------------


def test_pasta_com_til_e_setup_com_a_senha_do_sudo(bancada):
    r = bancada.rodar("enviar", "--setup", BBB_PASTA="~/sh/firmware", BBB_SENHA="abc 123")
    assert r.returncode == 0, r.stderr
    assert (bancada.home / "sh" / "firmware" / "VERSAO").exists()  # o '~/' vira o home, não uma pasta '~'
    assert "setup rodou em firmware" in r.stdout
    assert "senha do sudo pelo askpass: abc 123" in r.stdout  # o setup.sh não pergunta nada
    assert _senhas_na_ram(bancada) == []


def test_setup_traz_as_variaveis_do_compilador_do_shell_interativo(bancada):
    """A imagem da BeagleBone define o caminho do compilador da PRU só no shell interativo (~/.bashrc, depois do teste
    de interativo): o 'ssh comando' do setup não o via, e o clpru não achava o stdint.h."""
    (bancada.home / ".bashrc").write_text(
        "case $- in *i*) ;; *) return ;; esac\n"
        'echo "bem-vindo à BeagleBone"\n'
        'export PRU_C_DIR="/usr/share/ti/cgt-pru/include;/usr/share/ti/cgt-pru/lib"\n'
    )
    r = bancada.rodar("enviar", "--setup", HOME=str(bancada.home))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PRU_C_DIR=/usr/share/ti/cgt-pru/include;/usr/share/ti/cgt-pru/lib" in r.stdout
    assert "bem-vindo" not in r.stdout  # o que o .bashrc imprime não atrapalha


def test_setup_sem_firmware_la_diz_para_enviar(bancada):
    r = bancada.rodar("setup")
    assert r.returncode == 1 and "envie o firmware antes" in r.stdout + r.stderr


def test_ssh_com_comando_roda_na_pasta_do_firmware(bancada):
    assert bancada.rodar("enviar").returncode == 0
    r = bancada.rodar("ssh", 'echo "em $(basename "$PWD")";', 'echo "sudo: $("$SUDO_ASKPASS")"', BBB_SENHA_SUDO="xyz")
    assert r.returncode == 0, r.stderr
    assert "em firmware" in r.stdout and "sudo: xyz" in r.stdout
    assert _senhas_na_ram(bancada) == []
    r = bancada.rodar("ssh", "exit 7")
    assert r.returncode == 7  # o código de saída de lá


# ---------------------------------------------------------------------------
# status, montar e erros de uso
# ---------------------------------------------------------------------------


def test_status_mostra_o_painel(bancada):
    assert bancada.rodar("enviar").returncode == 0
    (bancada.home / "firmware" / "T7a.bin").write_bytes(b"\x00" * 8192)
    r = bancada.rodar("status")
    assert r.returncode == 0, r.stderr
    assert "Relógio" in r.stdout and "(certo)" in r.stdout
    assert "v9.9" in r.stdout and "o mesmo do repositório" in r.stdout
    assert "ler_adc não compilado" in r.stdout  # o envio não leva o binário
    assert "1 arquivo(s) .bin" in r.stdout
    sem_comando = bancada.rodar()  # sem comando = status
    assert sem_comando.returncode == 0 and "Relógio" in sem_comando.stdout


def test_montar_recusa_pasta_no_repositorio_e_passa_as_opcoes(bancada):
    registro = bancada.tmp / "sshfs_chamado"
    _executavel(bancada.falsos / "sshfs", f'#!/bin/bash\nprintf "%s\\n" "$@" "askpass=$SSH_ASKPASS" > "{registro}"\n')
    r = bancada.rodar("montar", "./BeagleBone")
    assert r.returncode == 1 and "dentro do repositório" in r.stderr and not registro.exists()
    ponto = bancada.tmp / "montagem"
    r = bancada.rodar("montar", str(ponto))
    assert r.returncode == 0, r.stderr
    alvo, pasta, o, opcoes, askpass = registro.read_text().splitlines()
    assert (alvo, pasta, o) == ("debian@192.168.6.2:", str(ponto), "-o")
    for opcao in ("reconnect", "ServerAliveInterval=15", "ServerAliveCountMax=3", "idmap=user", "ControlMaster=no"):
        assert opcao in opcoes.split(",")
    assert askpass.endswith("BeagleBone_Setup.sh")  # a senha também na reconexão
    r = bancada.rodar("desmontar", str(ponto))
    assert r.returncode == 0 and "não está montado" in r.stdout


def test_opcao_e_comando_desconhecidos_sao_erro(bancada):
    r = bancada.rodar("--nao-existe")
    assert r.returncode == 1 and "opção desconhecida" in r.stderr
    r = bancada.rodar("voar")
    assert r.returncode == 1 and "comando desconhecido" in r.stderr
    r = bancada.rodar("ajuda")
    assert r.returncode == 0 and "preparar" in r.stdout and "montar" in r.stdout


def test_preparar_acerta_a_hora_envia_e_roda_o_setup(bancada):
    _executavel(bancada.falsos / "sudo", '#!/bin/bash\nwhile [ "$1" != bash ]; do shift; done\nexec "$@"\n')
    _executavel(
        bancada.falsos / "date", '#!/bin/bash\nif [ "$1 $2" = "-u -s" ]; then exit 0; fi\nexec /usr/bin/date "$@"\n'
    )
    r = bancada.rodar("preparar")
    assert r.returncode == 0, r.stdout + r.stderr
    for trecho in (
        "Relógio",
        "acertado:",
        "firmware v9.9 na BeagleBone",
        "setup rodou em firmware",
        "senha do sudo pelo askpass: temppwd",
        "Pronto.",
    ):
        assert trecho in r.stdout, trecho
    assert _senhas_na_ram(bancada) == []


# ---------------------------------------------------------------------------
# firmware/Makefile: o clpru acha o stdint.h mesmo sem a variável do shell interativo
# ---------------------------------------------------------------------------


def _make_pru(tmp_path, clpru_em: Path, **env_extra) -> subprocess.CompletedProcess:
    """'make -n pru' com um clpru falso em ``clpru_em`` (no PATH) e sem as variáveis do shell interativo."""
    usr_bin = tmp_path / "path"
    usr_bin.mkdir(exist_ok=True)
    if not (usr_bin / "clpru").exists():
        (usr_bin / "clpru").symlink_to(clpru_em)
    env = {k: v for k, v in os.environ.items() if k not in ("PRU_CGT", "PRU_C_DIR", "C_DIR")}
    env.update({"PATH": f"{usr_bin}:{env['PATH']}", **env_extra})
    return subprocess.run(
        ["make", "-n", "pru"], cwd=RAIZ / "firmware", env=env, capture_output=True, text=True, timeout=30, check=False
    )


def _instalacao_ti(raiz: Path) -> Path:
    """Uma instalação de brinquedo do compilador da TI: bin/clpru, include/stdint.h e lib/rtspruv3_le.lib."""
    for sub in ("bin", "include", "lib"):
        (raiz / sub).mkdir(parents=True)
    _executavel(raiz / "bin" / "clpru", "#!/bin/sh\n")
    (raiz / "include" / "stdint.h").write_text("/* da PRU */\n")
    (raiz / "lib" / "rtspruv3_le.lib").write_bytes(b"")
    return raiz.resolve()


@pytest.fixture
def com_make():
    if shutil.which("make") is None:
        pytest.skip("precisa do make")


def test_makefile_acha_a_instalacao_ti_pelo_link_do_clpru(tmp_path, com_make):
    """Num 'ssh comando' (o BeagleBone_Setup.sh setup), a PRU_C_DIR do shell interativo não existe."""
    ti = _instalacao_ti(tmp_path / "ti" / "cgt-pru")
    r = _make_pru(tmp_path, ti / "bin" / "clpru")
    assert r.returncode == 0, r.stderr
    assert f"--include_path={ti}/include pru_main.c" in r.stdout
    assert f"-z -i{ti}/lib -i{ti}/include AM335x_PRU.cmd" in r.stdout


def test_makefile_nao_usa_o_usr_include_do_linux(tmp_path, com_make):
    """O clpru da imagem da BeagleBone fica em /usr/bin, e o /usr/include ao lado tem o stdint.h da glibc (o clpru
    parava em "bits/libc-header-start.h"): sem a biblioteca rtspru em lib/, a pasta não é a da TI."""
    usr = tmp_path / "usr"
    (usr / "bin").mkdir(parents=True)
    (usr / "include").mkdir()
    (usr / "include" / "stdint.h").write_text("/* da glibc */\n")
    _executavel(usr / "bin" / "clpru", "#!/bin/sh\n")
    r = _make_pru(tmp_path, usr / "bin" / "clpru")
    if "--include_path=" in r.stdout:  # uma instalação da TI de verdade nesta máquina
        assert str(usr.resolve()) not in r.stdout
    else:
        assert "não foi achada" in r.stderr and "PRU_CGT" in r.stderr
    ti = _instalacao_ti(tmp_path / "opt" / "ti-cgt-pru")
    r = _make_pru(tmp_path, usr / "bin" / "clpru", PRU_CGT=str(ti))  # a do ambiente vale primeiro
    assert f"--include_path={ti}/include" in r.stdout and f"-i{ti}/lib" in r.stdout
    assert "não foi achada" not in r.stderr


# ---------------------------------------------------------------------------
# ./coletar.sh bancada, calibrar, aliasing, ruido e teto (firmware/coleta/campanha.sh e teto.sh)
# ---------------------------------------------------------------------------

LER_ADC_FALSO = r"""#!/bin/bash
# ler_adc falso: a PRU alcança 200 MHz / (595 + 2 (S + H + A)); acima disso, conta amostras atrasadas. A folga da
# grade de tempo (firmware de 22/10/2026) é o que sobra do período nesse quadro.
taxa=$1; canais=$2; shift 2
while [ $# -gt 0 ]; do
    case "$1" in
        -o) saida=$2; shift ;; --atraso-cs) cs=$2; shift ;; --blocos) blocos=$2; shift ;;
        --duracao) duracao=$2; blocos=9; shift ;; --spi) spi=$2; shift ;; -d) descricao=$2; shift ;;
        --faixa-adc) faixa=$2; shift ;; --grandeza) grandeza=$2; shift ;; --sonda) sonda=$2; shift ;;
        -t) titulo=$2; shift ;; --forcar-taxa) forcar=1; shift; continue ;;
    esac
    shift
done
# Os limites do cabeçalho v8, em bytes, como o ler_adc (até 03/11/2026 eram 63 e 255, e o calibrar passava deles).
if [ "$(printf %s "${titulo:-}" | wc -c)" -gt 127 ] || [ "$(printf %s "${descricao:-}" | wc -c)" -gt 271 ]; then
    echo "Erro: --titulo ou --descricao passa do limite do cabeçalho." >&2
    exit 2
fi
IFS=, read -r s h a <<< "${cs:-3,1,3}"         # sem --atraso-cs: o padrão do firmware
sleep "${LER_ADC_DEMORA:-0}"
quadro=$((595 + 2 * (s + h + a)))
case "${spi:-}" in rapido*) quadro=467 ;; esac          # o SPI rápido (~428 kS/s no máximo)
maximo=$((200000000 / quadro))
if [ "$taxa" -gt "$maximo" ] && [ -z "${forcar:-}" ]; then   # como o ler_adc desde 23/10/2026
    echo "Erro: $taxa Hz passam do teto da PRU; use --forcar-taxa." >&2
    exit 255
fi
atrasadas=0; real=$taxa
if [ "$taxa" -gt "$maximo" ]; then atrasadas=123; real=$maximo; fi
echo "taxa=$taxa canais=$canais blocos=$blocos cs=$cs faixa=$faixa${duracao:+ duracao=$duracao}${spi:+ spi=$spi}${grandeza:+ grandeza=$grandeza}${sonda:+ sonda=$sonda}${descricao:+ d=$descricao}" > "$saida"
# O resumo final no formato do ler_adc desde 23/10/2026 (as linhas que o coleta/comum.sh lê).
echo "✓ Captura concluída"
if [ "$atrasadas" -eq 0 ]; then estado="tudo certo"; else estado="PROBLEMAS"; fi
printf '  Integridade  %s: %d amostras atrasadas, 0 buffers sobrescritos, 0 quadros com ruído no SDO\n' "$estado" "$atrasadas"
if [ "$blocos" -lt 2 ]; then
    echo '  Grade        folga ainda não publicada (a PRU a publica depois de cada bloco)'
elif [ "$atrasadas" -eq 0 ]; then
    folga=$((200000000 / taxa - quadro))
    printf '  Grade        exata: folga mínima %d ciclos (%d ns), período constante até %d S/s\n' \
        "$folga" $((5 * folga)) $((200000000 / quadro))
else
    echo "  Grade        123 amostras fora da grade, a pior 77 ciclos (385 ns) atrasada"
fi
case "${spi:-}" in
    rapido*) echo "  SPI          rápido, fase B gravada; divergências de leitura: 0 na fase A e 7 na C" ;;
    *) echo "  SPI          lento (~10,7 MHz)" ;;
esac
if [ "$blocos" -ge 2 ]; then
    printf '  Taxa medida  %d S/s pelo relógio do ARM (%+.2f %% da pedida)\n' "$real" \
        "$(awk -v r="$real" -v t="$taxa" 'BEGIN { print 100 * (r / t - 1) }')"
fi
# LER_ADC_REGISTRO: as capturas feitas com a carga da parte H ligada, uma por linha. A carga é um filho do coletar.sh
# além deste processo: ele a põe em segundo plano e chama o ler_adc em seguida, e o filho existe desde o '&', com o
# nome que tiver (o bash recém-criado, o nice, o dd). O pai deste processo é o subshell do $(...), e o avô, o
# coletar.sh; se o bash não puser o subshell, o pai já é o coletar.sh (por isso os filhos dos dois).
# [13/11/2026] Era um 'pgrep -x dd' da máquina inteira, e falhou duas vezes seguidas na CI: com a máquina ocupada, a
# carga ainda não era o dd nas dezenas de milissegundos que este falso leva (a captura de verdade dura 60 s). E o dd
# de outro teste da --grade, rodando em paralelo, contava como se fosse o deste.
if [ -n "${LER_ADC_REGISTRO:-}" ]; then
    avo=$(ps -o ppid= -p "$PPID")
    if pgrep -P "$PPID,${avo// /}" | grep -qvx -e "$$" -e "$PPID"; then
        echo "carga ligada: ${saida##*/}" >> "$LER_ADC_REGISTRO"
    fi
fi
# LER_ADC_CORTADA: um trecho do nome da captura que um sinal "cortou" (o ler_adc sai com 5, com o resumo impresso).
case "$saida" in *"${LER_ADC_CORTADA:-@nenhuma@}"*) exit 5 ;; esac
"""


@pytest.fixture
def varredura(tmp_path):
    pasta = tmp_path / "firmware"
    pasta.mkdir()
    shutil.copy2(RAIZ / "firmware" / "coletar.sh", pasta / "coletar.sh")
    shutil.copytree(RAIZ / "firmware" / "coleta", pasta / "coleta")
    (pasta / "VERSAO").write_text("v9.9\n")
    _executavel(pasta / "ler_adc", LER_ADC_FALSO)
    falsos = tmp_path / "falsos"
    falsos.mkdir()
    _executavel(
        falsos / "sudo", '#!/bin/bash\nwhile [[ "${1:-}" == -* ]]; do shift; done\n[ $# -gt 0 ] || exit 0\nexec "$@"\n'
    )

    env = {k: v for k, v in os.environ.items() if k != "SUDO_ASKPASS"}
    env.update({"PATH": f"{falsos}:{os.environ['PATH']}", "LC_ALL": "C", "NO_COLOR": "1"})

    def rodar(*args, entrada=""):
        r = subprocess.run(
            ["bash", str(pasta / "coletar.sh"), *args],
            cwd=tmp_path,
            env=env,
            input=entrada,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        resultados = sorted(pasta.glob("T7e_*"))
        return r, (resultados[-1] if resultados else None)

    rodar.pasta, rodar.env = pasta, env
    return rodar


def _resumo(pasta: Path) -> list[dict]:
    import csv

    with open(pasta / "resumo.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_coletar_bancada_captura_o_plano_inteiro_e_resume(varredura):
    r, pasta = varredura("bancada", entrada="\np\n")  # D: feita; C: pulada ("p")
    assert r.returncode == 0, r.stdout + r.stderr
    linhas = _resumo(pasta)
    partes = [linha["parte"] for linha in linhas]
    assert partes.count("A") == 26 and partes.count("B") == 52 and partes.count("D") == 5 and "C" not in partes
    assert len({linha["arquivo"] for linha in linhas}) == len(linhas)  # nenhuma captura repetida no plano
    por_nome = {linha["arquivo"]: linha for linha in linhas}
    assert por_nome["A_cs200-100-100_100000_tom.bin"]["amostras_atrasadas"] == "0"
    lento = por_nome["B_cs200-100-100_500000_tom.bin"]  # o padrão não chega a 500 kS/s
    assert lento["amostras_atrasadas"] == "123" and int(lento["taxa_arm_hz"]) < 150000
    assert por_nome["B_cs3-1-3_250000_tom.bin"]["amostras_atrasadas"] == "0"
    dois = pasta / "D_cs20-10-10_250000_tom_2canais.bin"
    assert dois.read_text().split() == [
        "taxa=250000",
        "canais=0,1",
        "blocos=3",
        "cs=20,10,10",
        "faixa=0:5.12,1:5.12",
        "spi=lenta",
    ]
    log = (pasta / "log.txt").read_text()
    assert "firmware v9.9" in log and "pausa" in log and "Integridade" in log
    assert "Pronto" in r.stdout and "trazer 'T7e_*'" in r.stdout


def test_coletar_bancada_curto_com_1_bloco_e_simular(varredura):
    r, pasta = varredura("bancada", "--simular")
    assert r.returncode == 0 and "101 capturas" in r.stdout and pasta is None  # nada capturado
    r, pasta = varredura("bancada", "--partes", "C", entrada="\n")
    assert r.returncode == 0, r.stdout + r.stderr
    linhas = _resumo(pasta)
    assert len(linhas) == 18 and {linha["entrada"] for linha in linhas} == {"curto"}
    assert all(linha["taxa_arm_hz"] == "?" for linha in linhas)  # 1 bloco: o ARM não mede a taxa
    assert "blocos=1" in (pasta / "C_cs3-1-3_100000_curto.bin").read_text()


def test_coletar_bancada_para_sem_terminal_na_pausa_e_continua_de_onde_parou(varredura):
    """Como em 21/10: a conexão caiu na pausa da parte D. Sem terminal, a varredura para ali, com o que
    foi feito salvo; --continuar pula o que tem linha no resumo e refaz a que o ler_adc não terminou."""
    r, pasta = varredura("bancada", entrada="")  # sem terminal: o read da pausa falha
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Parado" in r.stdout and "--continuar" in r.stdout
    linhas = _resumo(pasta)
    assert len(linhas) == 78 and {linha["parte"] for linha in linhas} == {"A", "B"}
    assert "sem terminal" in (pasta / "log.txt").read_text()

    texto = (pasta / "resumo.csv").read_text().splitlines()  # uma captura que o ler_adc não terminou: refeita
    cortada = texto[5].split(",")
    cortada[-14] = "?"  # amostras_atrasadas (folga, atraso, SPI e sinal vêm depois)
    texto[5] = ",".join(cortada)
    (pasta / "resumo.csv").write_text("\n".join(texto) + "\n")

    r, continuada = varredura("bancada", "--continuar", entrada="\n\n")
    assert r.returncode == 0, r.stdout + r.stderr
    assert continuada == pasta  # a mesma pasta, não uma nova
    assert "77 de 101 já feitas" in r.stdout and "[ 79/101]" in r.stdout and "[  1/101]" not in r.stdout
    linhas = _resumo(pasta)
    nomes = [linha["arquivo"] for linha in linhas]
    assert len(set(nomes)) == 101 and nomes.count(cortada[1]) == 2
    assert "CONTINUAÇÃO" in (pasta / "log.txt").read_text()
    r, _ = varredura("bancada", "--continuar")
    assert "Nada a fazer" in r.stdout


def test_coletar_bancada_nao_morre_com_a_queda_da_conexao(varredura):
    """SIGHUP (o ssh caiu) no meio das capturas: elas seguem até o fim da parte."""
    env = {**varredura.env, "LER_ADC_DEMORA": "0.05"}
    proc = subprocess.Popen(
        ["bash", str(varredura.pasta / "coletar.sh"), "bancada", "--partes", "A"],
        cwd=varredura.pasta.parent,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    import time

    limite = time.monotonic() + 60
    while not list(varredura.pasta.glob("T7e_*/*.bin")) and time.monotonic() < limite:  # já nas capturas (e no trap),
        time.sleep(0.02)  # e não um tempo fixo
    proc.send_signal(signal.SIGHUP)
    proc.communicate(timeout=120)
    assert proc.returncode == 0
    (pasta,) = varredura.pasta.glob("T7e_*")
    assert len(_resumo(pasta)) == 26


def test_coletar_bancada_parte_e_valida_o_firmware_com_capturas_longas(varredura):
    """A parte E (só quando pedida): capturas que cruzam 2^31 ciclos da PRU várias vezes, com --duracao."""
    r, pasta = varredura("bancada", "--simular")
    assert "E " not in r.stdout.replace("partes", "")  # fora do padrão (ABDC)
    r, pasta = varredura("bancada", "--partes", "E")
    assert r.returncode == 0, r.stdout + r.stderr
    nomes = [linha["arquivo"] for linha in _resumo(pasta)]
    assert nomes == [
        "E_cs200-100-100_100000_tom_35s.bin",
        "E_cs6-2-6_100000_tom_35s.bin",
        "E_cs6-2-6_250000_tom_35s.bin",
        "E_cs6-2-6_250000_tom_600s.bin",
    ]
    assert (pasta / nomes[-1]).read_text().split()[-2:] == ["duracao=600s", "spi=lenta"]  # o SPI das campanhas antigas


def test_coletar_bancada_validar_roda_so_a_parte_e_numa_pasta_sem_varredura_anterior(varredura):
    """As capturas antigas foram para o computador: --validar não precisa de nenhuma pasta T7e_* anterior."""
    assert not list(varredura.pasta.glob("T7e_*"))
    r, pasta = varredura("bancada", "--validar")
    assert r.returncode == 0, r.stdout + r.stderr
    assert [linha["parte"] for linha in _resumo(pasta)] == ["E"] * 4
    r, _ = varredura("bancada", "--partes", "EX")
    assert r.returncode == 1 and "aceita as letras" in r.stderr


@pytest.mark.parametrize("mudado", ["ler_adc.c", "memoria_pru.h", "modulos/parsing.c", "modulos/parsing.h"])
def test_o_ler_adc_mais_velho_que_qualquer_fonte_dele_pede_para_compilar(tmp_path, mudado):
    """AQ-02: o envio só troca os arquivos que mudaram; um módulo novo com o ler_adc.c de antes também pede o make."""
    (tmp_path / "modulos").mkdir()
    for nome in ("ler_adc.c", "memoria_pru.h", "modulos/parsing.c", "modulos/parsing.h", "ler_adc"):
        (tmp_path / nome).write_text("")
        os.utime(tmp_path / nome, (1_000_000_000, 1_000_000_000))
    comum = RAIZ / "firmware" / "coleta" / "comum.sh"

    def antigo() -> int:
        return subprocess.run(
            ["bash", "-c", f'source "{comum}" && ler_adc_antigo "$1"', "_", str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        ).returncode

    assert antigo() == 1
    os.utime(tmp_path / mudado, (1_000_000_100, 1_000_000_100))
    assert antigo() == 0


def test_coletar_bancada_validar_recusa_o_firmware_sem_a_correcao(varredura):
    """Validar com o firmware antigo gastaria 12 min à toa: confere o código, a compilação e (na BeagleBone) a PRU."""
    asm = varredura.pasta / "spi_core.asm"
    fw = varredura.pasta / "fw_pru.out"
    asm.write_text("; rebase antigo: SUB r22, r22, r12\n")
    r, pasta = varredura("bancada", "--validar")
    assert r.returncode == 1 and "não tem a correção" in r.stderr and pasta is None
    asm.write_text("; [CORRIGIDO em 21/10/2026] o rebase zera o contador\n")
    fw.write_bytes(b"\x00")
    os.utime(fw, (1_000_000_000, 1_000_000_000))  # compilado antes da última mudança
    r, pasta = varredura("bancada", "--validar")
    assert r.returncode == 1 and "mais antigo" in r.stderr and pasta is None
    os.utime(fw, None)  # compilado agora
    r, pasta = varredura("bancada", "--validar")
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(_resumo(pasta)) == 4


def test_coletar_bancada_limite_varre_os_ticks_um_a_um_e_usa_o_padrao_do_firmware(varredura):
    """--limite: 303 a 333 kS/s em passos de 1 tick (5 ns) para 3,1,3 e 6,2,6, 60 s perto do limite, 10 min no padrão
    (sem --atraso-cs), 2 canais e o curto."""
    r, pasta = varredura("bancada", "--limite", "--simular")
    assert "132 capturas" in r.stdout and "L: 122" in r.stdout
    r, pasta = varredura("bancada", "--limite", entrada="\n\n")
    assert r.returncode == 0, r.stdout + r.stderr
    linhas = _resumo(pasta)
    por_parte = {p: [linha for linha in linhas if linha["parte"] == p] for p in "LMNQR"}
    assert [len(por_parte[p]) for p in "LMNQR"] == [122, 6, 1, 1, 2]
    taxas = [int(linha["taxa_pedida_hz"]) for linha in por_parte["L"][:61]]
    assert [200_000_000 // t for t in taxas] == list(range(660, 599, -1))  # cada taxa é exatamente 1 tick a mais
    acima = [linha for linha in por_parte["L"] if linha["esperas_cs"] == "3,1,3" and linha["amostras_atrasadas"] != "0"]
    assert acima and min(200_000_000 // int(linha["taxa_pedida_hz"]) for linha in acima) == 600
    assert max(200_000_000 // int(linha["taxa_pedida_hz"]) for linha in acima) == 608  # o quadro de 609 do falso
    longa = (pasta / "N_cspadrao_312500_tom_600s.bin").read_text().split()
    assert longa == [
        "taxa=312500",
        "canais=1",
        "blocos=9",
        "cs=",
        "faixa=1:5.12",
        "duracao=600s",
        "spi=lenta",
    ]  # sem --atraso-cs
    assert "blocos=2" in (pasta / por_parte["L"][0]["arquivo"]).read_text()
    assert por_parte["Q"][0]["canais"] == "0,1" and {linha["entrada"] for linha in por_parte["R"]} == {"curto"}


def test_coletar_bancada_grade_roda_a_campanha_t7f_no_padrao(varredura):
    """--grade (firmware de 22/10/2026): capturas longas no padrão, uma com o ARM ocupado, 2 canais e o teto com
    período constante, numa pasta T7f_; a folga e o pior atraso vão para o resumo."""
    r, pasta = varredura("bancada", "--grade", "--simular")
    assert r.returncode == 0 and "T7f" in r.stdout and "56 capturas" in r.stdout
    registro = varredura.pasta.parent / "registro.txt"
    registro.touch()  # sem carga nenhuma, o ler_adc falso não escreve nele
    env = {**varredura.env, "LER_ADC_REGISTRO": str(registro)}
    r = subprocess.run(
        ["bash", str(varredura.pasta / "coletar.sh"), "bancada", "--grade"],
        cwd=varredura.pasta.parent,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    (pasta,) = varredura.pasta.glob("T7f_*")
    linhas = _resumo(pasta)
    assert [linha["parte"] for linha in linhas[:5]] == ["G", "G", "G", "H", "K"]
    assert [linha["arquivo"] for linha in linhas[:3]] == [
        "G_cspadrao_312500_tom_60s.bin",
        "G_cspadrao_100000_tom_60s.bin",
        "G_cspadrao_312500_tom_300s.bin",
    ]
    assert (pasta / "K_cspadrao_312500_tom_2canais_60s.bin").read_text().split()[:4] == [
        "taxa=312500",
        "canais=0,1",
        "blocos=9",
        "cs=",
    ]
    teto = [linha for linha in linhas if linha["parte"] == "J"]
    assert [200_000_000 // int(linha["taxa_pedida_hz"]) for linha in teto] == list(range(640, 589, -1))
    assert linhas[0]["folga_ciclos"] == "31" and linhas[0]["atraso_max_ciclos"] == ""  # 640 - 609 do falso
    acima = [linha for linha in teto if linha["amostras_atrasadas"] != "0"]
    assert acima and all(linha["atraso_max_ciclos"] == "77" and linha["folga_ciclos"] == "" for linha in acima)
    assert "folga 31 ciclos" in r.stdout and "trazer 'T7f_*'" in r.stdout
    # A carga só na parte H (a 4ª captura), e desligada depois dela.
    assert registro.read_text().splitlines() == [f"carga ligada: {linhas[3]['arquivo']}"]


def test_coletar_bancada_continuar_retoma_as_partes_da_varredura_anterior(varredura):
    """Um --continuar sozinho retoma a --grade (as partes vêm do log.txt), não a varredura padrão."""
    r, pasta = varredura("bancada", "--grade", entrada="")
    assert r.returncode == 0, r.stdout + r.stderr
    (pasta,) = varredura.pasta.glob("T7f_*")
    texto = (pasta / "resumo.csv").read_text().splitlines()
    (pasta / "resumo.csv").write_text("\n".join(texto[:-3]) + "\n")  # as 3 últimas não chegaram a ser gravadas
    r = subprocess.run(
        ["bash", str(varredura.pasta / "coletar.sh"), "bancada", "--continuar"],
        cwd=varredura.pasta.parent,
        env=varredura.env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "53 de 56 já feitas" in r.stdout and "T7f" in r.stdout
    assert len(_resumo(pasta)) == 56


def test_coletar_bancada_spi_compara_os_modos_e_mede_o_teto_do_rapido(varredura):
    """--spi (T7g): o padrão e o rápido nas 3 fases a 312,5 kS/s, 60 s a 400 kS/s com 1 e 2 canais, o teto do rápido
    de 520 a 460 ticks e o curto (com uma pausa); o modo do SPI e as divergências vão para o resumo."""
    r, _ = varredura("bancada", "--spi", "--simular")
    assert r.returncode == 0 and "T7g" in r.stdout and "69 capturas" in r.stdout and "SPI rapido:a" in r.stdout
    r, _ = varredura("bancada", "--spi", entrada="\n")
    assert r.returncode == 0, r.stdout + r.stderr
    (pasta,) = varredura.pasta.glob("T7g_*")
    linhas = _resumo(pasta)
    assert [linha["parte"] for linha in linhas[:6]] == ["P", "P", "P", "P", "S", "S"]
    assert [linha["spi"] for linha in linhas[:4]] == ["lenta", "rapido:a", "rapido:b", "rapido:c"]
    assert linhas[0]["divergencias_a"] == "" and linhas[1]["divergencias_c"] == "7"
    assert (pasta / "P_cspadrao_312500_tom_spirapido-a.bin").read_text().split()[-1] == "spi=rapido:a"
    assert (pasta / "S_cspadrao_400000_tom_2canais_60s_spirapido.bin").exists()
    teto = [linha for linha in linhas if linha["parte"] == "T"]
    assert [200_000_000 // int(linha["taxa_pedida_hz"]) for linha in teto] == list(range(520, 459, -1))
    acima = [linha for linha in teto if linha["amostras_atrasadas"] != "0"]
    assert (
        acima and max(200_000_000 // int(linha["taxa_pedida_hz"]) for linha in acima) == 466
    )  # o quadro de 467 do falso
    assert [linha["spi"] for linha in linhas if linha["parte"] == "U"] == ["lenta", "rapido"]
    assert "divergências A 0, C 7" in r.stdout


def test_coletar_calibrar_pede_cada_quadrada_em_cada_taxa_e_faixa(varredura):
    """O padrão: 8 quadradas (múltiplos ímpares de 256 Hz, até 25344 Hz) e 9 variantes de amplitude e offset, cada uma
    a 312,5 kS/s (SPI lento) e a 400 kS/s (rápido) nas faixas ±10,24 V e ±2,56 V, 30 s, com UMA pausa por quadrada;
    a f₁ vai na descrição, a faixa no nome, e o fim dá um medir_fase.py por faixa."""
    r, _ = varredura("calibrar", "--simular")
    assert r.returncode == 0 and "Calibração por ondas quadradas" in r.stdout and "68 capturas" in r.stdout
    r, _ = varredura("calibrar", entrada="\n" * 17)
    assert r.returncode == 0, r.stdout + r.stderr
    (pasta,) = varredura.pasta.glob("CAL_*")
    linhas = _resumo(pasta)
    assert len(linhas) == 68 and [linha["spi"] for linha in linhas] == ["lenta", "rapido"] * 34
    # Todas as capturas saem: até 03/11/2026, o título das variantes (até 68 bytes) passava dos 63 do cabeçalho v7, e
    # o ler_adc recusava 17 das 34 de cada faixa.
    assert all(linha["codigo_saida"] == "0" for linha in linhas), [linha["arquivo"] for linha in linhas]
    assert (
        r.stdout.count("ONDA QUADRADA de") == 17 and "ONDA QUADRADA de 25344 Hz, 20 Vpp, High-Z, offset 0 V" in r.stdout
    )
    assert "ONDA QUADRADA de 1280 Hz, 10 Vpp, High-Z, offset 0 V" in r.stdout
    assert "ONDA QUADRADA de 256 Hz, 16 Vpp, High-Z, offset -2 V" in r.stdout and "osciloscópio" not in r.stdout
    assert (pasta / "F_cspadrao_400000_quadrada20736Hz16Vpp+2V_f20.48_30s_spirapido.bin").exists()
    padrao = (pasta / "F_cspadrao_312500_quadrada1280Hz_f20.48_30s_spilenta.bin").read_text()
    rapido = (pasta / "F_cspadrao_400000_quadrada1280Hz_f5.12_30s_spirapido.bin").read_text()
    meia = (pasta / "F_cspadrao_312500_quadrada1280Hz10Vpp_f20.48_30s_spilenta.bin").read_text()
    assert "d=quadrada f=1280Hz" in padrao and "spi=lenta" in padrao and "faixa=1:20.48" in padrao
    assert "grandeza=1:tensao" in padrao and "sonda=" not in padrao
    assert "spi=rapido" in rapido and "duracao=30s" in rapido and "faixa=1:5.12" in rapido
    assert "d=quadrada f=1280Hz10Vpp" in meia
    assert "medir_fase.py $DIA/" + pasta.name + "/F_*_f20.48_*.bin --csv" in r.stdout
    assert "F_*_f5.12_*.bin" in r.stdout and "--entrada" not in r.stdout


def test_coletar_calibrar_com_a_entrada_no_osciloscopio_e_na_corrente(varredura):
    """--referencia pede a forma de onda da entrada em cada pausa (com o nome que o medir_fase.py casa) e põe o
    --entrada nos comandos; na corrente ela é obrigatória, as variantes não têm offset e a faixa padrão é a menor."""
    r, _ = varredura("calibrar", "--referencia", "--quadradas", "256,1280:10", "--faixa", "20.48", entrada="\n" * 2)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (
        "a THDP0200 na entrada da sonda" in r.stdout
        and "salve a forma de onda como ref_quadrada1280Hz10Vpp.csv" in r.stdout
    )
    assert "--entrada $DIA/" in r.stdout and "Copie os ref_*.csv" in r.stdout
    r, _ = varredura("calibrar", "--grandeza", "corrente", "--canal", "0", "--sonda", "sct013_100a_sn001", "--simular")
    assert r.returncode == 0 and "26 capturas" in r.stdout and "canal 0 (corrente)" in r.stdout
    assert "faixas 5.12, com a entrada no osciloscópio" in r.stdout and "quadrada25344Hz14Vpp," in r.stdout
    assert "Vpp+" not in r.stdout and "Vpp-" not in r.stdout  # nenhum offset pelo TC
    r, _ = varredura(
        "calibrar",
        "--grandeza",
        "corrente",
        "--canal",
        "0",
        "--sonda",
        "sct013_100a_sn001",
        "--quadradas",
        "256",
        entrada="\n",
    )
    assert r.returncode == 0, r.stdout + r.stderr
    (pasta,) = sorted(varredura.pasta.glob("CAL_*"))[-1:]
    captura = (pasta / "F_cspadrao_312500_quadrada256Hz_canais0_f5.12_30s_spilenta.bin").read_text()
    assert "canais=0" in captura and "grandeza=0:corrente" in captura and "sonda=0:sct013_100a_sn001" in captura
    assert "no circuito de corrente (o condutor pelo sensor do canal 0)" in r.stdout and "TCP0030A" in r.stdout
    assert "ref_quadrada256Hz.csv" in r.stdout and "--entrada $DIA/" in r.stdout


def test_coletar_calibrar_continuar_herda_as_opcoes_e_recusa_as_erradas(varredura):
    r, _ = varredura(
        "calibrar",
        "--faixa",
        "20.48",
        "--quadradas",
        "256,1280:10",
        "--taxas",
        "400000",
        "--segundos",
        "5",
        entrada="\n",
    )
    assert r.returncode == 0 and "sem terminal na pausa da quadrada de 1280 Hz" in r.stdout
    (pasta,) = varredura.pasta.glob("CAL_*")
    assert [linha["arquivo"] for linha in _resumo(pasta)] == ["F_cspadrao_400000_quadrada256Hz_f20.48_5s_spirapido.bin"]
    r, _ = varredura("calibrar", "--continuar", entrada="\n")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "1 de 2 já feitas" in r.stdout and r.stdout.count("ONDA QUADRADA de") == 1
    assert [linha["arquivo"] for linha in _resumo(pasta)][
        1
    ] == "F_cspadrao_400000_quadrada1280Hz10Vpp_f20.48_5s_spirapido.bin"
    for opcoes, erro in (
        (("--taxas", "500000"), "passa do teto da PRU com o SPI rapido"),
        (("--taxas", "400000:lenta"), "passa do teto da PRU com o SPI lenta"),
        (("--taxas", "400000:meio"), "use rapido ou lenta"),
        (("--quadradas", "256:x"), "não é f₁[:Vpp[:offset]]"),
        (("--canal", "9"), "um canal de 0 a 7"),
        (("--grandeza", "temperatura"), "use tensao ou corrente"),
        (("--faixa", "3.3"), "use 20.48"),
        (("--repeticoes", "2"), "não vale no modo calibrar"),
    ):
        r, _ = varredura("calibrar", *opcoes, "--simular")
        assert r.returncode == 1 and erro in r.stderr, (opcoes, r.stderr)
    r, _ = varredura("cadeia", "--simular")  # o nome antigo
    assert r.returncode == 2 and "modo desconhecido" in r.stderr


def test_coletar_calibrar_com_canal_de_referencia_e_diafonia(varredura):
    """--canal-referencia: os dois canais juntos (o medido na faixa dele, a referência em ±10,24 V), sem forçar o
    osciloscópio na corrente (a razão cancela a forma da entrada); --diafonia acrescenta 3 quadradas com o condutor
    fora da garra (uma pausa para isso); o fim dá o medir_fase.py --canal-referencia com o resistor e as espiras."""
    r, _ = varredura(
        "calibrar", "--grandeza", "corrente", "--canal", "0", "--canal-referencia", "1", "--diafonia", "--simular"
    )
    assert r.returncode == 0 and "32 capturas" in r.stdout, r.stdout + r.stderr
    assert "referência no canal 1 (faixa 20.48)" in r.stdout and "com a entrada no osciloscópio" not in r.stdout
    r, _ = varredura(
        "calibrar",
        "--grandeza",
        "corrente",
        "--canal",
        "0",
        "--canal-referencia",
        "1",
        "--diafonia",
        "--quadradas",
        "256,6912",
        "--taxas",
        "400000",
        "--resistencia",
        "10.02",
        "--espiras",
        "20",
        entrada="\n" * 6,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    (pasta,) = varredura.pasta.glob("CAL_*")
    nomes = [linha["arquivo"] for linha in _resumo(pasta)]
    assert nomes[:2] == [
        "F_cspadrao_400000_quadrada256Hz_2canais_f5.12_30s_spirapido.bin",
        "F_cspadrao_400000_quadrada6912Hz_2canais_f5.12_30s_spirapido.bin",
    ]
    assert nomes[2:] == [f"W_cspadrao_400000_quadrada{f}Hz_2canais_f5.12_30s_spirapido.bin" for f in (256, 6912, 20736)]
    captura = (pasta / nomes[0]).read_text()
    assert "canais=0,1" in captura and "faixa=0:5.12,1:20.48" in captura and "grandeza=0:corrente,1:tensao" in captura
    assert "a DIAFONIA: tire o condutor de dentro da garra do sensor do canal 0" in r.stdout
    assert "o resistor (a tensão dele pelo divisor no canal 1)" in r.stdout and "TCP0030A" not in r.stdout
    assert "--canal 0 --canal-referencia 1" in r.stdout and "--resistencia 10.02 --espiras 20" in r.stdout
    # [11/11/2026] O canal de corrente tem 50,9 mV/A (e não os 60 µV/A que davam --ganho 16667): o ganho do comando
    # da análise é 1/0,0509, e o nível esperado no pino com o gerador de 50 Ω em 20 Vpp, 10,02 Ω e 20 espiras é
    # 20/(50 + 10,02) x 20 x 0,0509 = 0,34 Vpp.
    assert "--ganho 19.65" in r.stdout and "16667" not in r.stdout
    assert "--esperado-vpp 0.34" in r.stdout and "±2,56 V satura acima de 50 A·espira de pico" in r.stdout
    assert "--diafonia $DIA/" + pasta.name + "/W_*_f5.12_*.bin" in r.stdout and "medir_shunt.py" in r.stdout
    for opcoes, erro in (
        (("--diafonia",), "precisa de --canal-referencia"),
        (("--canal-referencia", "1"), "é o próprio canal medido"),
        (("--canal-referencia", "1", "--faixa-referencia", "3.3"), "--faixa-referencia '3.3'"),
        (("--canal-referencia", "2", "--espiras", "0"), "--espiras '0'"),
    ):
        r, _ = varredura("calibrar", "--canal", "1", *opcoes, "--simular")
        assert r.returncode == 1 and erro in r.stderr, (opcoes, r.stderr)


def test_coletar_continuar_refaz_a_captura_que_um_sinal_cortou(varredura):
    """O ler_adc sai com 5 quando um sinal (Ctrl+C, kill) corta a captura antes dos blocos pedidos: ela tem o resumo
    inteiro (os contadores), mas menos amostras que as do plano, e o --continuar tem de refazê-la."""
    opcoes = ("--faixa", "20.48", "--quadradas", "256", "--taxas", "400000,312500:lenta", "--segundos", "5")
    varredura.env["LER_ADC_CORTADA"] = "_312500_"
    r, _ = varredura("calibrar", *opcoes, entrada="\n")
    assert r.returncode == 0 and "cortada antes do fim" in r.stdout, r.stdout + r.stderr
    (pasta,) = varredura.pasta.glob("CAL_*")
    assert [linha["codigo_saida"] for linha in _resumo(pasta)] == ["0", "5"]
    del varredura.env["LER_ADC_CORTADA"]
    r, _ = varredura("calibrar", "--continuar", entrada="\n")
    assert r.returncode == 0 and "1 de 2 já feitas" in r.stdout, r.stdout + r.stderr
    linhas = _resumo(pasta)
    assert [linha["codigo_saida"] for linha in linhas] == ["0", "5", "0"] and "_312500_" in linhas[2]["arquivo"]
    r, _ = varredura("calibrar", "--continuar")
    assert "Nada a fazer" in r.stdout


def test_coletar_calibrar_para_na_pausa_sem_terminal(varredura):
    r, _ = varredura("calibrar", entrada="")
    assert r.returncode == 0 and "sem terminal na pausa da quadrada de 256 Hz" in r.stdout
    (pasta,) = varredura.pasta.glob("CAL_*")
    assert _resumo(pasta) == []


def test_coletar_bancada_spi_recusa_o_firmware_sem_o_spi_rapido(varredura):
    (varredura.pasta / "spi_core.asm").write_text(
        "; [CORRIGIDO em 21/10/2026]\n; GRADE EXATA\n; QUADRO DE DURAÇÃO FIXA\n"
    )
    r = subprocess.run(
        ["bash", str(varredura.pasta / "coletar.sh"), "bancada", "--spi"],
        cwd=varredura.pasta.parent,
        env=varredura.env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 1 and "não tem o SPI rápido" in r.stderr
    assert not list(varredura.pasta.glob("T7g_*"))


def test_coletar_bancada_grade_recusa_o_firmware_sem_a_espera_de_precisao(varredura):
    asm = varredura.pasta / "spi_core.asm"
    asm.write_text("; [CORRIGIDO em 21/10/2026] o rebase zera o contador\n")
    r = subprocess.run(
        ["bash", str(varredura.pasta / "coletar.sh"), "bancada", "--grade"],
        cwd=varredura.pasta.parent,
        env=varredura.env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 1 and "não tem a grade exata" in r.stderr
    # o firmware do T7f (grade exata, mas o quadro ainda dependia do dado): medir de novo seria perder 16 min
    asm.write_text("; [CORRIGIDO em 21/10/2026] ...\n; REVISÃO DE 22/10/2026: GRADE EXATA\n")
    r = subprocess.run(
        ["bash", str(varredura.pasta / "coletar.sh"), "bancada", "--grade"],
        cwd=varredura.pasta.parent,
        env=varredura.env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 1 and "quadro de duração fixa" in r.stderr
    assert not list(varredura.pasta.glob("T7f_*"))


# Um ler_adc falso que grava um .bin DE VERDADE (cabeçalho e amostras, pelo capturas_sinteticas): um seno de
# SINAL_VPP volts pico a pico no pino (padrão 0,8) a SINAL_F Hz (os dois aceitam uma lista, um valor por chamada),
# com o ruído do ADC e o offset da placa; FALSO_MUDO=1
# imita o ADC sem resposta (amostras todas 0 e o código 4). Cada chamada vai para FALSO_REGISTRO.
LER_ADC_BINARIO = r"""#!{python}
import os, sys
sys.path.insert(0, {testes!r})
import numpy as np
from capturas_sinteticas import escrever_bin

args = sys.argv[1:]
registro = os.environ.get("FALSO_REGISTRO", os.devnull)
chamada = sum(1 for _ in open(registro)) if os.path.isfile(registro) else 0
with open(registro, "a") as f:
    f.write(" ".join(args) + "\n")


def da_vez(nome, padrao):
    # "a,b,c": um valor por chamada do ler_adc (o último vale para as seguintes), como um gerador que alguém acerta
    valores = os.environ.get(nome, padrao).split(",")
    return float(valores[min(chamada, len(valores) - 1)])


taxa, canais = int(args[0]), [int(c) for c in args[1].split(",")]
opcoes, i = {{}}, 2
while i < len(args):
    if args[i] == "--forcar-taxa":
        i += 1
        continue
    opcoes[args[i]] = args[i + 1]
    i += 2
faixas = dict((int(c), float(v)) for c, v in (p.split(":") for p in opcoes.get("--faixa-adc", "").split(",") if p))
# FALSO_CABECALHO_V8: um cabeçalho v8 (ou, com o valor 9, v9: 4096 bytes), com o sistema de FALSO_SISTEMA (as chaves de capturas_sinteticas.SISTEMA_PADRAO
# que mudam, em JSON) e a versão do firmware de FALSO_VERSAO.
v8 = {{}}
if os.environ.get("FALSO_CABECALHO_V8"):
    import json
    v8 = dict(versao=int(os.environ["FALSO_CABECALHO_V8"]) if os.environ["FALSO_CABECALHO_V8"] == "9" else 8,
              grade=(18, 0, 7, int(os.environ.get("FALSO_PROTOCOLO", "5"))),
              versao_firmware=os.environ.get("FALSO_VERSAO", "v9.9"),
              sistema=json.loads(os.environ.get("FALSO_SISTEMA", "{{}}")))
blocos = int(opcoes.get("--blocos", "2"))
n = 32768 * blocos // len(canais)
t = np.arange(n) / (taxa / len(canais))
vpp, freq = da_vez("SINAL_VPP", "0.8"), da_vez("SINAL_F", "60")
ruido = np.random.default_rng(len(args)).normal(0, 6e-5, n)
sinais = [vpp / 2 * np.sin(2 * np.pi * freq * t) + ruido + 0.0026 for _ in canais]
escrever_bin(opcoes["-o"], sinais, canais=tuple(canais), grandezas=(0,) * len(canais), sondas=("",) * len(canais),
             fs_total=taxa, faixas_adc_total_v=[faixas.get(c, 20.48) for c in canais], **v8)
if os.environ.get("FALSO_MUDO") == "1":
    with open(opcoes["-o"], "r+b") as f:
        f.seek(1024)
        f.write(bytes(2 * n * len(canais)))
    print("Erro: o ADC não está respondendo: as 65536 primeiras amostras do bloco 1 valem todas 0x0000.", file=sys.stderr)
    print("✗ Captura interrompida: o ADC não respondeu")
    sys.exit(4)
print("✓ Captura concluída")
print("  Integridade  tudo certo: 0 amostras atrasadas, 0 buffers sobrescritos, 0 quadros com ruído no SDO")
print("  Grade        exata: folga mínima 18 ciclos (90 ns), período constante até 414938 S/s")
print("  SPI          rápido, fase B gravada; divergências de leitura: 0 na fase A e 0 na C")
if blocos >= 2 or "--duracao" in opcoes:
    print(f"  Taxa medida  {{taxa}} S/s pelo relógio do ARM (+0.00 % da pedida)")
"""


@pytest.fixture
def coleta(varredura, tmp_path):
    """A mesma pasta de firmware falsa da varredura, com o ler_adc que grava .bin de verdade."""
    _executavel(
        varredura.pasta / "ler_adc", LER_ADC_BINARIO.format(python=sys.executable, testes=str(RAIZ / "tests" / "apoio"))
    )
    registro = tmp_path / "chamadas.txt"

    def rodar(*args, entrada="", **env_extra):
        env = {**varredura.env, "FALSO_REGISTRO": str(registro), **{k: str(v) for k, v in env_extra.items()}}
        r = subprocess.run(
            ["bash", str(varredura.pasta / "coletar.sh"), *args],
            cwd=tmp_path,
            env=env,
            input=entrada,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        return r

    rodar.pasta, rodar.registro = varredura.pasta, registro
    return rodar


def test_coletar_sem_modo_mostra_os_modos_e_recusa_modo_desconhecido(varredura):
    r = subprocess.run(
        ["bash", str(varredura.pasta / "coletar.sh")], capture_output=True, text=True, env=varredura.env, check=False
    )
    assert r.returncode == 0
    for modo in ("conferir", "calibrar", "sonda", "aliasing", "ruido", "teto", "bancada"):
        assert f"  {modo} " in r.stdout
    r = subprocess.run(
        ["bash", str(varredura.pasta / "coletar.sh"), "calibrar_sonda"],
        capture_output=True,
        text=True,
        env=varredura.env,
        check=False,
    )
    assert r.returncode == 2 and "modo desconhecido" in r.stderr
    for modo in ("aliasing", "ruido", "calibrar", "bancada", "teto", "conferir"):
        r = subprocess.run(
            ["bash", str(varredura.pasta / "coletar.sh"), modo, "--help"],
            capture_output=True,
            text=True,
            env=varredura.env,
            check=False,
        )
        assert r.returncode == 0 and r.stdout.startswith("Uso: ./coletar.sh " + modo), modo


def test_coletar_conferir_mede_o_sinal_e_sugere_a_faixa(coleta):
    """Um seno de 0,8 Vpp no pino em ±10,24 V: captura íntegra, o nível, o offset, e a sugestão de ±2,56 V."""
    r = coleta("conferir", "--esperado-vpp", "0.8", SINAL_F="1220.703125")  # 100 ciclos inteiros: o offset sem viés
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Pronto para capturar" in r.stdout and "captura íntegra, grade exata (folga 18 ciclos)" in r.stdout
    assert "canal 1: 0.80" in r.stdout and "offset +2.6" in r.stdout
    assert "--faixa-adc 1:5.12" in r.stdout and "bate com o esperado" in r.stdout
    assert (coleta.pasta / "conferencia.bin").stat().st_size > 1024
    assert "--faixa-adc 1:20.48" in coleta.registro.read_text()


def test_coletar_conferir_acusa_o_sinal_errado_na_entrada(coleta):
    """O caso de 23/10: o gerador mandava 16 Vpp para o divisor (19,357), mas chegava ~95 vezes menos."""
    r = coleta("conferir", "--esperado-vpp", "16", "--ganho", "19.357", SINAL_VPP="0.0087")
    assert r.returncode == 1
    assert "esperado 16 Vpp" in r.stdout and "confira o plugue" in r.stdout and "1 problema(s)" in r.stdout


def test_coletar_conferir_acusa_o_adc_mudo_e_a_saturacao(coleta):
    r = coleta("conferir", FALSO_MUDO="1")
    assert r.returncode == 1 and "o ADC não está respondendo" in r.stdout and "fonte de 5 V" in r.stdout
    r = coleta("conferir", "--faixa", "5.12", SINAL_VPP="8")
    assert r.returncode == 1 and "saturou" in r.stdout


def test_coletar_aliasing_escolhe_a_faixa_e_captura_nas_3_taxas(coleta):
    """Sem opções: a faixa automática (0,8 Vpp cabe em ±2,56 V), 10 s em 400, 390,625 e 320 kS/s com o SPI rápido,
    sem --forcar-taxa, e no fim o comando do adc_tool.py aliasing."""
    r = coleta("aliasing", "--simular")
    assert r.returncode == 0 and "3 capturas" in r.stdout and "faixa: automática" in r.stdout
    r = coleta("aliasing", "--grandeza", "1:tensao", "--sonda", "1:cadeia_tensao_fase")
    assert r.returncode == 0, r.stdout + r.stderr
    (pasta,) = coleta.pasta.glob("ALS_*")
    linhas = _resumo(pasta)
    assert [linha["taxa_pedida_hz"] for linha in linhas] == ["400000", "390625", "320000"]
    assert all(linha["amostras_atrasadas"] == "0" and linha["spi"] == "rapido" for linha in linhas)
    assert "faixa automática: 5.12 V" in r.stdout and (pasta / "faixa_automatica.bin").exists()
    chamadas = coleta.registro.read_text().splitlines()
    assert "--faixa-adc 1:20.48" in chamadas[0]  # a captura curta da faixa automática
    assert all(
        "--faixa-adc 1:5.12" in c
        and "--duracao 10s" in c
        and "--forcar-taxa" not in c
        and "--sonda 1:cadeia_tensao_fase" in c
        for c in chamadas[1:]
    )
    assert "adc_tool.py aliasing" in r.stdout and "X_*_sinal_*.bin" in r.stdout


def test_coletar_aliasing_com_opcoes_e_continuar(coleta):
    r = coleta(
        "aliasing",
        "--taxas",
        "400000,320000",
        "--segundos",
        "5",
        "--faixa",
        "20.48",
        "--repeticoes",
        "2",
        "--canais",
        "0,1",
    )
    assert r.returncode == 0, r.stdout + r.stderr
    (pasta,) = coleta.pasta.glob("ALS_*")
    nomes = [linha["arquivo"] for linha in _resumo(pasta)]
    assert nomes == [
        "X_cspadrao_400000_sinal_r1_2canais_5s_spirapido.bin",
        "X_cspadrao_320000_sinal_r1_2canais_5s_spirapido.bin",
        "X_cspadrao_400000_sinal_r2_2canais_5s_spirapido.bin",
        "X_cspadrao_320000_sinal_r2_2canais_5s_spirapido.bin",
    ]
    assert "aliasing_r1.csv" in r.stdout and "aliasing_r2.csv" in r.stdout
    r = coleta("aliasing", "--continuar")  # as opções vêm do log.txt: o mesmo plano, já feito
    assert "Nada a fazer" in r.stdout and "4 de 4 já feitas" in r.stdout
    r = coleta("aliasing", "--taxas", "500000")
    assert r.returncode == 1 and "teto da PRU" in r.stderr
    r = coleta("aliasing", "--partes", "A")
    assert r.returncode == 1 and "não vale no modo aliasing" in r.stderr


def test_coletar_ruido_pede_o_curto_e_captura_cada_faixa(coleta):
    r = coleta("ruido", entrada="\n", SINAL_VPP="0")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "CURTO" in r.stdout and "medir_captura.py" in r.stdout and "sinal" not in r.stdout
    (pasta,) = coleta.pasta.glob("RUIDO_*")
    linhas = _resumo(pasta)
    assert [linha["arquivo"] for linha in linhas] == [
        f"Z_cspadrao_400000_curto_f{f}_spirapido.bin" for f in ("20.48", "10.24", "5.12")
    ]
    chamadas = coleta.registro.read_text().splitlines()
    assert [c.split("--faixa-adc ")[1].split()[0] for c in chamadas] == ["1:20.48", "1:10.24", "1:5.12"]
    assert all("--blocos 4" in c for c in chamadas)


# ---------------------------------------------------------------------------
# [11/11/2026] A conferência do sinal de cada captura (o nível e a frequência, medidos no próprio .bin)
# ---------------------------------------------------------------------------
DIVISOR = 19.357  # o divisor do canal de tensão: 20 Vpp no gerador são 1,033 Vpp no pino
F0_ADC = 22811.0  # os dois polos reais do filtro do ADS8688 (T3f)
CALIBRAR_256 = ("calibrar", "--quadradas", "256", "--taxas", "400000", "--faixa", "5.12", "--segundos", "5")


def _comum(pasta: Path, comando: str) -> str:
    r = subprocess.run(
        ["bash", "-c", f'source "{pasta}/coleta/comum.sh"; {comando}'],
        capture_output=True,
        text=True,
        env={**os.environ, "LC_ALL": "C", "NO_COLOR": "1"},
        timeout=60,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


PONTOS_POR_PERIODO = 2**18


def _periodo_da_quadrada_filtrada(f1: float, amplitude: float = 1.0):
    """Um período de uma quadrada de ±amplitude e f₁ Hz depois de H(f) = 1/(1 + j·f/f0)², pela série de Fourier até
    3 MHz (a física: o filtro de 2ª ordem do ADS8688, com os dois polos em f0), em ``PONTOS_POR_PERIODO`` pontos.

    A série inteira de uma vez por uma ``irfft``: o termo 4A/(nπ)·|h|·sin(2πnf₁t + ∠h) é Re(−j·a·e^{j2πnf₁t}), com
    a = 4A·h/(nπ). Somada harmônico por harmônico, a de 256 Hz (5 859 harmônicos) levava 2 min."""
    import numpy as np

    n = np.arange(1, int(3e6 / f1), 2)
    h = 1 / (1 + 1j * n * f1 / F0_ADC) ** 2
    espectro = np.zeros(PONTOS_POR_PERIODO // 2 + 1, complex)
    espectro[n] = -1j * PONTOS_POR_PERIODO / 2 * 4 * amplitude / (n * np.pi) * h
    return np.fft.irfft(espectro, PONTOS_POR_PERIODO)


def _quadrada_filtrada(f1: float, t, amplitude: float = 1.0):
    """A mesma quadrada nos instantes ``t``: o período interpolado (2¹⁸ pontos por período; a diferença para a série
    somada termo a termo fica abaixo de 1e-9)."""
    import numpy as np

    periodo = 1 / f1
    grade = np.arange(PONTOS_POR_PERIODO) * (periodo / PONTOS_POR_PERIODO)
    return np.interp(np.mod(t, periodo), grade, _periodo_da_quadrada_filtrada(f1, amplitude), period=periodo)


@pytest.mark.parametrize("f1", [256, 6912, 20736, 25344])
def test_medir_sinal_e_queda_da_quadrada_contra_a_quadrada_filtrada(varredura, tmp_path, f1):
    """O nível esperado de cada quadrada do calibrar é 20 Vpp pelo divisor vezes o que o filtro do ADC deixa do pico
    a pico (queda_da_quadrada); o medido vem do medir_sinal. Os dois contra uma quadrada filtrada de verdade."""
    import numpy as np
    from capturas_sinteticas import escrever_bin

    v = _periodo_da_quadrada_filtrada(f1)
    queda = (v.max() - v.min()) / 2
    assert float(_comum(varredura.pasta, f"queda_da_quadrada {f1}")) == pytest.approx(queda, rel=0.01)
    t = np.arange(65536) / 400e3
    arquivo = escrever_bin(
        tmp_path / "q.bin",
        [_quadrada_filtrada(f1, t, 0.5) + 0.003],
        canais=(1,),
        grandezas=(0,),
        sondas=("",),
        fs_total=400000,
        faixas_adc_total_v=[5.12],
    )
    campos = _comum(varredura.pasta, f'medir_sinal "{arquivo}" 1 0 5.12 400000').split()
    vpp, saturadas, frequencia = float(campos[4]), int(campos[5]), float(campos[7])
    assert frequencia == pytest.approx(f1, rel=1e-3) and saturadas == 0
    assert vpp == pytest.approx(queda, rel=0.03)  # ±0,5 V: 1 Vpp vezes a queda (as amostras não pegam o pico exato)
    assert float(campos[2]) == pytest.approx(0.003, abs=0.002)  # a média: o offset


def test_coletar_calibrar_confere_o_nivel_e_a_frequencia_e_grava_no_resumo(coleta):
    """20 Vpp pelo divisor são 1,033 Vpp no pino: a captura passa, e o que foi medido fica na tela e no resumo.csv
    (o operador não precisa lembrar a frequência da quadrada)."""
    r = coleta(*CALIBRAR_256, entrada="\n", SINAL_VPP=20 / DIVISOR, SINAL_F=256)
    assert r.returncode == 0 and "O sinal não é o esperado" not in r.stdout, r.stdout + r.stderr
    assert " Vpp, 256.0 Hz" in r.stdout
    (pasta,) = coleta.pasta.glob("CAL_*")
    (linha,) = _resumo(pasta)
    assert linha["sinal"] == "ok" and float(linha["vpp_pino_v"]) == pytest.approx(1.033, abs=0.003)
    assert f"· {float(linha['vpp_pino_v']):.3f} Vpp, 256.0 Hz" in r.stdout  # o que está na tela é o do resumo
    assert float(linha["freq_medida_hz"]) == pytest.approx(256, rel=1e-3)


def test_coletar_calibrar_para_no_gerador_com_a_amplitude_errada_e_repete_a_captura(coleta):
    """O erro de bancada da 1ª medida da sonda de corrente: o gerador em 0,5 Vpp em vez de 20 Vpp, e nada avisou até a
    análise. Agora a 1ª captura depois da pausa mede o nível, para e pergunta; com o gerador acertado, a repetição
    passa e é ela que fica."""
    r = coleta(*CALIBRAR_256, entrada="\n\n", SINAL_VPP=f"{0.5 / DIVISOR},{20 / DIVISOR}", SINAL_F=256)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "O sinal não é o esperado" in r.stdout and "esperado ~1.033 Vpp no pino, medido 0.026" in r.stdout
    assert "(-97 %)" in r.stdout  # 0,5 Vpp em vez de 20 Vpp: 40 vezes menos
    assert "confira a amplitude do gerador" in r.stdout and "fora do esperado" not in r.stdout
    (pasta,) = coleta.pasta.glob("CAL_*")
    (linha,) = _resumo(pasta)  # uma linha só: a da captura repetida
    assert linha["sinal"] == "ok" and float(linha["vpp_pino_v"]) == pytest.approx(1.033, abs=0.003)
    assert len(coleta.registro.read_text().splitlines()) == 2 and "sinal [nivel]" in (pasta / "log.txt").read_text()


def test_coletar_calibrar_seguir_assim_mesmo_marca_a_captura_e_sem_terminal_nao_trava(coleta):
    r = coleta(*CALIBRAR_256, entrada="\ns\n", SINAL_VPP=0.5 / DIVISOR, SINAL_F=256)
    assert r.returncode == 0 and "1 captura(s) com o sinal fora do esperado" in r.stdout, r.stdout + r.stderr
    (pasta,) = coleta.pasta.glob("CAL_*")
    assert [linha["sinal"] for linha in _resumo(pasta)] == ["nivel"]
    # Sem ninguém no terminal (a conexão caiu), a coleta segue, com a captura marcada.
    r = coleta(*CALIBRAR_256, "--quadradas", "768", entrada="\n", SINAL_VPP=0.5 / DIVISOR, SINAL_F=768)
    assert r.returncode == 0 and "fora do esperado" in r.stdout, r.stdout + r.stderr


def test_coletar_calibrar_acusa_a_frequencia_errada_e_p_pula_a_parte(coleta):
    r = coleta(*CALIBRAR_256, entrada="\np\n", SINAL_VPP=20 / DIVISOR, SINAL_F=1000)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "a frequência no canal 1: esperada 256 Hz, medida 1000.0 Hz" in r.stdout
    (pasta,) = coleta.pasta.glob("CAL_*")
    assert _resumo(pasta) == [] and not list(pasta.glob("F_*.bin"))  # a captura errada não fica


def test_coletar_calibrar_na_corrente_acusa_o_sinal_fraco_e_confere_o_esperado_vpp(coleta):
    """Na corrente o nível depende do laço: sem --esperado-vpp, o que dá para acusar é o sinal que mal sai do zero
    (o gerador em 0,5 Vpp dava ~0,2 % da faixa); com ele, o nível é conferido como na tensão."""
    corrente = (
        "calibrar",
        "--grandeza",
        "corrente",
        "--canal",
        "0",
        "--sonda",
        "sct013_100a_sn001",
        "--quadradas",
        "256",
        "--taxas",
        "400000",
        "--segundos",
        "5",
    )
    r = coleta(*corrente, entrada="\ns\n", SINAL_VPP=0.0085, SINAL_F=256)
    assert r.returncode == 0 and "sinal fraco no canal 0" in r.stdout and "0.17 % da faixa" in r.stdout, r.stdout
    r = coleta(*corrente, "--esperado-vpp", "0.34", entrada="\n", SINAL_VPP=0.34, SINAL_F=256)
    assert r.returncode == 0 and "O sinal não é o esperado" not in r.stdout, r.stdout + r.stderr
    r = coleta(*corrente, "--esperado-vpp", "0.34", entrada="\ns\n", SINAL_VPP=0.17, SINAL_F=256)
    assert "esperado ~0.340 Vpp no pino, medido 0.17" in r.stdout and "(-50 %)" in r.stdout
    r = coleta(*corrente, "--esperado-vpp", "x", "--simular")
    assert r.returncode == 1 and "--esperado-vpp 'x'" in r.stderr


def test_coletar_acusa_a_saturacao_e_o_sinal_numa_entrada_que_devia_estar_em_curto(coleta):
    r = coleta(*CALIBRAR_256, "--esperado-vpp", "8", entrada="\ns\n", SINAL_VPP=8, SINAL_F=256)
    assert "o canal 1 saturou" in r.stdout, r.stdout + r.stderr
    r = coleta("ruido", "--faixas", "5.12", entrada="\ns\n", SINAL_VPP=0.8)
    assert r.returncode == 0 and "que deveria estar em curto" in r.stdout, r.stdout + r.stderr
    (pasta,) = coleta.pasta.glob("RUIDO_*")
    assert [linha["sinal"] for linha in _resumo(pasta)] == ["sem_curto"]


def test_coletar_bancada_confere_o_tom_de_10_khz(coleta):
    """As varreduras do T7 pedem um tom de 10 kHz, 20 Vpp: no pino, 20/19,357 vezes o ganho do filtro em 10 kHz
    (1/(1 + (10/22,811)²) = 0,839)."""
    no_pino = 20 / DIVISOR / (1 + (10000 / F0_ADC) ** 2)
    r = coleta("bancada", "--partes", "P", SINAL_VPP=no_pino, SINAL_F=10000)
    assert r.returncode == 0 and "O sinal não é o esperado" not in r.stdout, r.stdout + r.stderr
    (pasta,) = coleta.pasta.glob("T7g_*")
    assert [linha["sinal"] for linha in _resumo(pasta)] == ["ok"] * 4
    r = coleta("bancada", "--partes", "P", entrada="s\n", SINAL_VPP=no_pino, SINAL_F=1000)
    assert "esperada 10000 Hz, medida 1000.0 Hz" in r.stdout


def test_coletar_conferir_mede_e_confere_a_frequencia(coleta):
    r = coleta("conferir", "--esperado-hz", "1000", SINAL_F=1000)
    assert r.returncode == 0 and "1000.0 Hz" in r.stdout and "a frequência bate com a esperada" in r.stdout, r.stdout
    r = coleta("conferir", "--esperado-hz", "256", SINAL_F=1000)
    assert r.returncode == 1 and "esperados 256 Hz, medida 1000.0 Hz" in r.stdout


def test_coletar_conferir_mostra_o_sistema_do_cabecalho_v8(coleta):
    """Os campos do sistema do cabeçalho v8 (a placa pela EEPROM, a imagem, o kernel, o relógio e o disco) entraram
    sem nunca terem rodado na BeagleBone: o conferir os lê da própria captura, e a 1ª ida ao laboratório já os vê."""
    r = coleta("conferir", FALSO_CABECALHO_V8=1)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (
        "placa A335BNLT 00C0 3714BBBK1234 · BeagleBoard.org Debian Bullseye IoT Image 2023-09-02 · kernel "
        "5.10.168-ti-r72"
    ) in r.stdout
    assert "relógio sincronizado (NTP): a captura é de 2023-11-14 22:13:20 UTC" in r.stdout  # 1 700 000 000 s
    assert "disco das capturas: 1.8 GiB livres de 3.3: cabem ~40 min a 400000 S/s" in r.stdout  # 1,9 GiB / 0,8 MB/s
    assert "!" not in r.stdout


def test_coletar_conferir_alerta_o_que_o_cabecalho_v8_nao_trouxe(coleta):
    """O que só a placa mostra: a EEPROM que não foi lida, o relógio sem NTP (o normal no laboratório, sem internet:
    a hora vem do 'BeagleBone_Setup.sh hora'), o disco quase cheio, o ler_adc de outra versão e a PRU sem a espera de
    acomodação. Nada disso impede as capturas: o conferir alerta e sai com 0."""
    import json

    sistema = json.dumps({"placa": "", "relogio": 0, "saida": [3_500_000, 2_000_000, 150_000]})
    r = coleta(
        "conferir", FALSO_CABECALHO_V8=1, FALSO_SISTEMA=sistema, FALSO_VERSAO="v9.8-3-gabc1234", FALSO_PROTOCOLO=4
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "o cabeçalho não identificou tudo: placa ''" in r.stdout
    assert "o relógio da placa não está sincronizado por NTP" in r.stdout and "BeagleBone_Setup.sh hora" in r.stdout
    assert "disco das capturas quase cheio: 0.1 GiB livres" in r.stdout
    assert "o ler_adc grava a versão 'v9.8-3-gabc1234', e a desta pasta é 'v9.9'" in r.stdout
    assert "a PRU é do protocolo 4" in r.stdout and "Pronto para capturar" in r.stdout


def test_coletar_le_as_amostras_depois_do_cabecalho_de_4096_bytes_da_v9(coleta):
    """O cabeçalho v9 tem 4096 bytes: os scripts leem o tamanho no próprio cabeçalho. Com os 1024 fixos de antes, as
    1536 primeiras "amostras" seriam bytes do cabeçalho (zeros da reserva: o canal pareceria saturado em 0)."""
    r = coleta(
        "conferir", "--esperado-vpp", "0.8", "--esperado-hz", "1220.703125", FALSO_CABECALHO_V8=9, SINAL_F="1220.703125"
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "canal 1: 0.80" in r.stdout and "offset +2.6" in r.stdout and "saturou" not in r.stdout
    assert "placa A335BNLT 00C0 3714BBBK1234" in r.stdout and "a frequência bate com a esperada" in r.stdout
    r = coleta(*CALIBRAR_256, entrada="\n", SINAL_VPP=20 / DIVISOR, SINAL_F=256, FALSO_CABECALHO_V8=9)
    assert r.returncode == 0 and "O sinal não é o esperado" not in r.stdout, r.stdout + r.stderr
    (pasta,) = coleta.pasta.glob("CAL_*")
    assert [linha["sinal"] for linha in _resumo(pasta)] == ["ok"]


def test_coletar_teto_varre_em_frequencia_e_recomenda_a_taxa_de_trabalho(varredura):
    """O ler_adc falso atrasa abaixo de 467 ticks no SPI rápido e de 609 no lento: a estimativa pela folga, a
    varredura de 1 tick e a confirmação longa acham os dois tetos, e a taxa de trabalho é a maior exata com 10 ticks
    de margem (400 e 320 kS/s)."""
    r = subprocess.run(
        ["bash", str(varredura.pasta / "coletar.sh"), "teto"],
        cwd=varredura.pasta.parent,
        env=varredura.env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    (pasta,) = varredura.pasta.glob("TETO_*")
    import csv

    with open(pasta / "teto.csv", newline="", encoding="utf-8") as f:
        resultado = {linha["spi"]: linha for linha in csv.DictReader(f)}
    assert resultado["rapido"]["teto_ticks"] == "467" and resultado["rapido"]["trabalho_hz"] == "400000"
    assert resultado["lenta"]["teto_ticks"] == "609" and resultado["lenta"]["trabalho_hz"] == "320000"
    pontos = _resumo(pasta)
    confirmacoes = [p for p in pontos if p["etapa"] == "confirmacao"]
    assert [p["ticks"] for p in confirmacoes] == ["467", "609"] and all(p["blocos"] == "10" for p in confirmacoes)
    varridos = [int(p["ticks"]) for p in pontos if p["etapa"] == "varredura" and p["spi"] == "rapido"]
    assert varridos == sorted(varridos, reverse=True) and min(varridos) == 465  # 2 atrasadas seguidas e para
    assert "teto 467 ticks" in r.stdout and "taxa de trabalho 400000 S/s" in r.stdout


# ---------------------------------------------------------------------------
# scripts/sessao_lab.sh: o alias 'lab' (fish e bash)
# ---------------------------------------------------------------------------


@pytest.fixture
def sessao(tmp_path):
    """Um repositório de mentira com o sessao_lab.sh, o modelo do caderno e uma ferramenta da placa que só ecoa."""
    raiz = tmp_path / "repo"
    (raiz / "scripts").mkdir(parents=True)
    (raiz / "docs").mkdir()
    shutil.copy2(RAIZ / "scripts" / "sessao_lab.sh", raiz / "scripts" / "sessao_lab.sh")
    (raiz / "docs" / "lab-notes-template.md").write_text("# Anotações da bancada: AAAA-MM-DD\n")
    _executavel(raiz / "scripts" / "BeagleBone_Setup.sh", '#!/bin/bash\necho "placa: $* | DIA=$DIA"\n')
    env = {k: v for k, v in os.environ.items() if k not in ("DIA", "DADOS", "SH_ANALYZER")}
    env.update(
        {
            "DADOS": str(tmp_path / "dados"),
            "BBB_IP": "192.0.2.1",
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "NO_COLOR": "1",
        }
    )
    script = raiz / "scripts" / "sessao_lab.sh"
    alias = f'eval "$({script} --variaveis)" && {script}'

    def bash(comando: str, **extra):
        return subprocess.run(
            ["bash", "-c", f"shopt -s expand_aliases\nalias lab='{alias}'\n{comando}"],
            env={**env, **extra},
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    bash.raiz, bash.alias, bash.env, bash.dados = raiz, alias, env, tmp_path / "dados"
    return bash


def test_sessao_lab_define_as_variaveis_cria_o_dia_e_mostra_o_estado(sessao):
    import datetime

    hoje = datetime.date.today().isoformat()
    r = sessao('lab; echo "DIA=$DIA"; echo "SH=$SH_ANALYZER"; pwd')
    assert r.returncode == 0, r.stdout + r.stderr
    dia = sessao.dados / "lab" / hoje
    assert f"DIA={dia}" in r.stdout and f"SH={sessao.raiz}" in r.stdout and r.stdout.strip().endswith(str(sessao.raiz))
    assert (dia / "fotos").is_dir()
    assert (dia / "anotacoes.md").read_text() == f"# Anotações da bancada: {hoje}\n"  # o título com a data
    assert "(nova)" in r.stderr and "criado do modelo" in r.stderr
    assert (
        "192.0.2.1 não responde" in r.stdout and "lab preparar" in r.stdout and "não é um repositório git" in r.stdout
    )
    (dia / "anotacoes.md").write_text("o que já foi anotado\n")
    r = sessao("lab")  # de novo: não apaga nada
    assert "já existia" in r.stderr and (dia / "anotacoes.md").read_text() == "o que já foi anotado\n"


def test_sessao_lab_passa_os_argumentos_para_a_placa_sem_expandir_curingas(sessao):
    r = sessao("lab trazer 'T7*'")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "placa: trazer T7* | DIA=" in r.stdout and "Próximo" not in r.stdout


@pytest.mark.skipif(shutil.which("fish") is None, reason="sem o fish")
def test_sessao_lab_no_fish(sessao):
    r = subprocess.run(
        ["fish", "--no-config", "-c", f"alias lab='{sessao.alias}'; lab trazer 'T7*'; echo \"DIA=$DIA\"; pwd"],
        env=sessao.env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "placa: trazer T7* | DIA=" in r.stdout and f"DIA={sessao.dados}/lab/" in r.stdout
    assert r.stdout.strip().endswith(str(sessao.raiz))


def test_sessao_lab_continua_a_sessao_que_passou_da_meia_noite(sessao):
    ontem = sessao.dados / "lab" / "2026-10-21"
    (ontem / "T7f_2026-10-21_2330").mkdir(parents=True)
    captura = ontem / "T7f_2026-10-21_2330" / "G.bin"
    captura.write_bytes(b"x")
    r = sessao('lab > /dev/null; echo "DIA=$DIA"', DIA=str(ontem))  # mexida agora: a mesma sessão
    assert f"DIA={ontem}" in r.stdout and "sessão em andamento" in r.stderr
    antigo = 1_000_000_000
    for caminho in (captura, captura.parent, ontem / "anotacoes.md", ontem / "fotos", ontem):
        os.utime(caminho, (antigo, antigo))
    r = sessao('lab > /dev/null; echo "DIA=$DIA"', DIA=str(ontem))  # parada há muito: o dia de hoje
    assert f"DIA={ontem}" not in r.stdout


def test_sessao_lab_para_se_nao_consegue_criar_o_dia(sessao, tmp_path):
    bloqueio = tmp_path / "arquivo"
    bloqueio.write_text("não é pasta")
    r = sessao('lab; echo "depois: $?"', DADOS=str(bloqueio))
    assert "não consegui criar" in r.stderr and "depois: 1" in r.stdout and "Próximo" not in r.stdout
    direto = subprocess.run(
        [str(sessao.raiz / "scripts" / "sessao_lab.sh")],
        env=sessao.env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert direto.returncode == 1 and "rode pelo alias" in direto.stderr
