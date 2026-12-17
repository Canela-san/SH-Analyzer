"""Testes de ``./coletar.sh sonda`` (``firmware/coleta/sonda.sh``; até 23/10/2026, o ``calibrar_sonda.sh``): a coleta
dos pontos de calibração de uma sonda.

Não precisam de BeagleBone: o script é executado de verdade (bash), mas no lugar do ``ler_adc``
entra um FALSO (``ler_adc_falso.py``) que grava ``.bin`` v2 sintéticos e sabe simular defeitos
(saturação, disco cheio, CRC ruim, travamento...). O que se confere:

* o contrato com o resto do projeto: offsets do cabeçalho, códigos de grandeza e limite de
  saturação que o script usa batem com o firmware (C) e com o Python;
* o fluxo do operador: coleta nova, refazer um ponto ruim, opção inválida no menu, pular e
  retomar, refazer um ponto já aceito, adensar e refinar;
* os dois jeitos de capturar: 2 canais (sonda + referência no shunt; Nyquist efetiva = taxa/4) e
  1 canal (só a sonda; Nyquist = taxa/2), com a referência vinda da leitura do osciloscópio digitada a
  cada ponto ou da AMPLITUDE conhecida da senoide, gravada nos metadados de cada captura (``ref: f=.. amp=..``);
* que o que o script produz é exatamente o que ``gerar_perfil_sonda.py`` consome.

Marcados ``e2e`` (rodam bash e processos Python; ~1 min no total). Só funcionam em Linux com
bash >= 4.4 (o mesmo ambiente da BeagleBone e do CI); no resto são pulados.
"""

import csv
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest
from capturas_sinteticas import planta_h
from fonte_do_ler_adc import texto_do_ler_adc
from supraharmonicos import cabecalho as cab
from supraharmonicos import calibracao_sonda
from supraharmonicos.cli_gerar_perfil import main as gerar_perfil
from supraharmonicos.erros import ErroSHAN
from supraharmonicos.referencia import analisar_amplitude

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "firmware" / "coleta" / "sonda.sh"
COLETAR = RAIZ / "firmware" / "coletar.sh"
MEMORIA_PRU_H = RAIZ / "firmware" / "memoria_pru.h"
FALSO = RAIZ / "tests" / "apoio" / "ler_adc_falso.py"

SPB_TESTE = 131_072  # amostras brutas por bloco nos testes (o real é 1048576): capturas menores, testes mais rápidos
SONDA = "sonda_ci"
TAXA = 102_400


def _bash_ok() -> bool:
    if sys.platform != "linux" or shutil.which("bash") is None:
        return False
    versao = subprocess.run(
        ["bash", "-c", 'echo "${BASH_VERSINFO[0]} ${BASH_VERSINFO[1]}"'], capture_output=True, text=True, check=False
    ).stdout.split()
    return len(versao) == 2 and (int(versao[0]), int(versao[1])) >= (4, 4)


e2e = [pytest.mark.e2e, pytest.mark.skipif(not _bash_ok(), reason="precisa de Linux com bash >= 4.4")]


def com_e2e(funcao):
    for marca in reversed(e2e):
        funcao = marca(funcao)
    return funcao


# --------------------------------------------------------------------------------------
# Bancada de teste
# --------------------------------------------------------------------------------------
class Bancada:
    """Uma 'bancada' isolada: pasta de capturas + ler_adc falso + roteiro de defeitos."""

    saida: str  # o que a coleta escreveu na tela (as fixtures guardam)

    def __init__(self, base: Path):
        self.base = base
        self.sim = base / "sim"
        self.sim.mkdir(parents=True, exist_ok=True)
        self.capturas = base / "capturas"
        self.wrapper = base / "ler_adc_falso"
        self.wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FALSO}" "$@"\n')
        self.wrapper.chmod(0o755)
        self.rodadas = 0

    def cenario(self, *diretivas: str) -> None:
        """Define o que cada chamada do ler_adc falso faz (a partir da 1ª). Reinicia o contador."""
        (self.sim / "cenario").write_text("\n".join(diretivas) + "\n")
        (self.sim / "contador").unlink(missing_ok=True)
        (self.sim / "chamadas.log").unlink(missing_ok=True)

    def rodar(
        self,
        *args,
        entradas: str = "",
        extra_env: dict | None = None,
        canais: bool = True,
        eof: bool = False,
        faixa_adc: bool = True,
    ) -> tuple[int, str]:
        """Roda o script. ``entradas`` = respostas do operador (linhas); depois vêm só ENTERs
        (ou, com ``eof=True``, a entrada acaba logo após ``entradas``).

        ``canais=True`` acrescenta ``--canal-sonda 1 --canal-referencia 0`` (captura de 2 canais) quando
        os argumentos não trazem ``--canal-sonda``; ``canais=False`` não acrescenta nada.

        ``faixa_adc=True`` acrescenta ``--faixa-adc 10.24`` (e ``--faixa-adc-referencia 10.24`` quando há canal de
        referência) a quem não passou a sua: o operador escolheu ±5,12 V, a faixa em que os sinais de 1 V do
        ``ler_adc`` falso têm uma fração de escala razoável (ver ``ler_adc_falso.py``)."""
        args = [str(a) for a in args]
        if canais and not {"--canal-sonda", "-c"} & set(args):
            args = ["--canal-sonda", "1", "--canal-referencia", "0", *args]
        if faixa_adc and "--faixa-adc" not in args and "--modo" not in args:
            args = [*args, "--faixa-adc", "10.24"]
            if "--canal-referencia" in args and "--faixa-adc-referencia" not in args:
                args += ["--faixa-adc-referencia", "10.24"]
        # Semente do ruído do ler_adc falso: o nome da pasta (o do teste, estável entre execuções) e o número da
        # rodada. Assim cada bancada e cada rodada têm capturas diferentes -- uma refeita não sai idêntica à da
        # coleta base -- e a mesma suíte se repete igual, inclusive quando um teste falha.
        self.rodadas += 1
        env = {
            **os.environ,
            "SIM_DIR": str(self.sim),
            "SIM_SPB": str(SPB_TESTE),
            "SIM_SEMENTE": str(zlib.crc32(self.base.name.encode()) * 1000 + self.rodadas),
            "SH_LER_ADC": str(self.wrapper),
            "SH_PULAR_VERIFICACAO_ROOT": "1",
            **(extra_env or {}),
        }
        proc = subprocess.run(
            ["bash", str(COLETAR), "sonda", "--pasta", str(self.capturas), *args],
            input=entradas if eof else entradas + "\n" * 400,
            capture_output=True,
            text=True,
            env=env,
            timeout=600,
            check=False,
        )
        return proc.returncode, proc.stderr + proc.stdout

    def chamadas(self) -> list[str]:
        arquivo = self.sim / "chamadas.log"
        return arquivo.read_text().splitlines() if arquivo.exists() else []

    def pasta(self, sonda: str = SONDA) -> Path:
        return self.capturas / sonda

    def bins(self, sonda: str = SONDA) -> list[str]:
        return sorted(p.name for p in self.pasta(sonda).glob("calibracao_*.bin"))

    def manifesto(self, sonda: str = SONDA) -> list[dict]:
        with open(self.pasta(sonda) / "pontos_coletados.csv", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))


@pytest.fixture
def bancada(tmp_path):
    return Bancada(tmp_path)


@pytest.fixture(scope="module")
def coleta_base(tmp_path_factory):
    """Uma coleta nova de 3 pontos, feita UMA vez; cada teste que precisa dela trabalha numa cópia."""
    b = Bancada(tmp_path_factory.mktemp("coleta_base"))
    rc, saida = b.rodar("--taxa", "102.4k", "--pontos", 3, "--sonda", SONDA, "-y")
    assert rc == 0, saida
    return b


@pytest.fixture(scope="module")
def coleta_1canal(tmp_path_factory):
    """Coleta de 1 canal (só a sonda, no canal 3) com 3 pontos e a leitura do osciloscópio de cada um."""
    b = Bancada(tmp_path_factory.mktemp("coleta_1canal"))
    por_ponto = "\n0.7071\n\n"  # ENTER (medir), leitura do osciloscópio, ENTER (aceitar)
    rc, saida = b.rodar(
        "--taxa",
        TAXA,
        "--pontos",
        3,
        "--sonda",
        SONDA,
        "--canal-sonda",
        3,
        "--ref-externa",
        "-y",
        entradas=por_ponto * 3,
    )
    assert rc == 0, saida
    return b


@pytest.fixture
def com_coleta(coleta_base, tmp_path):
    """Bancada nova com uma CÓPIA da coleta base (a original nunca é alterada)."""
    b = Bancada(tmp_path)
    shutil.copytree(coleta_base.capturas, b.capturas)
    return b


# --------------------------------------------------------------------------------------
# Contrato com o firmware e com o Python (rápido, não executa o script)
# --------------------------------------------------------------------------------------
def constantes_do_script() -> dict[str, str]:
    texto = SCRIPT.read_text(encoding="utf-8")
    return dict(re.findall(r'^readonly (\w+)=["\']?([^"\'\s#]+)', texto, re.M))


def test_offsets_do_cabecalho_no_script_batem_com_o_formato_do_python():
    """O script lê o cabeçalho por offsets fixos: se o formato mudar, este teste acusa."""
    tokens = re.findall(r"\d*[a-zA-Z]", cab._FORMATO_CABECALHO_V2.lstrip("<"))
    pos, deslocamento = [], 0
    for t in tokens:
        pos.append(deslocamento)
        deslocamento += struct.calcsize("<" + t)
    # índices dos campos na ordem do formato (ver _FORMATO_CABECALHO_V2 em cabecalho.py)
    esperado = {
        "CAB_OFF_VERSAO": pos[1],
        "CAB_OFF_FREQUENCIA": pos[4],
        "CAB_OFF_NUM_CANAIS": pos[6],
        "CAB_OFF_LISTA_CANAIS": pos[7],
        "CAB_OFF_SPB": pos[8],
        "CAB_OFF_BYTES_AMOSTRA": pos[9],
        "CAB_OFF_BLOCOS": pos[14],
        "CAB_OFF_TOTAL_AMOSTRAS": pos[15],
        "CAB_OFF_GRANDEZA": pos[18],
        "CAB_OFF_SONDA_ID": pos[19],
        "CAB_OFF_CRC_V2": pos[-1],
        "CAB_TAMANHO": cab.CABECALHO_TAMANHO_TOTAL,
        "CAB_TAM_SONDA_ID": cab.CABECALHO_SONDA_ID_TAMANHO,
    }
    do_script = constantes_do_script()
    for nome, valor in esperado.items():
        assert int(do_script[nome]) == valor, f"{nome}: script={do_script[nome]} esperado={valor}"
    assert cab._OFFSET_HEADER_CRC32_V2 == esperado["CAB_OFF_CRC_V2"]
    # v3: 8 códigos de faixa do ADC entre o último id de sonda e o CRC, que passa a ser o último campo
    assert int(do_script["CAB_OFF_FAIXA_ADC"]) == esperado["CAB_OFF_CRC_V2"]
    assert int(do_script["CAB_OFF_CRC_V3"]) == cab._OFFSET_HEADER_CRC32_V3


def test_codigos_e_limites_do_script_batem_com_firmware_e_python():
    do_script = constantes_do_script()
    fonte_c = texto_do_ler_adc()
    for nome_c, nome_sh in (("GRANDEZA_TENSAO", "GRANDEZA_TENSAO"), ("GRANDEZA_CORRENTE", "GRANDEZA_CORRENTE")):
        valor_c = int(re.search(rf"#define\s+{nome_c}\s+(\d+)", fonte_c).group(1))
        assert int(do_script[nome_sh]) == valor_c
    if MEMORIA_PRU_H.exists():
        spb = int(re.search(r"#define\s+SAMPLES_PER_BUFFER\s+(\d+)", MEMORIA_PRU_H.read_text()).group(1))
        assert int(do_script["SPB_PADRAO"]) == spb
    # a checagem rápida de saturação do script tem que ser a MESMA que o gerar_perfil_sonda aplica
    assert float(do_script["SATURACAO_MAXIMA"]) == calibracao_sonda.FRACAO_SATURACAO_MAXIMA
    # e a tolerância de frequência: o script só avisa como ERRO acima do que o Python ainda aceita
    assert float(do_script["FREQ_DESVIO_ERRO_PCT"]) == calibracao_sonda.TOLERANCIA_FREQ_PCT_PADRAO


# --------------------------------------------------------------------------------------
# Validação de argumentos (não captura nada)
# --------------------------------------------------------------------------------------
@com_e2e
@pytest.mark.parametrize(
    ("args", "trecho"),
    [
        (["--taxa", "abc", "--sonda", "x"], "Valor inválido para --taxa"),
        (["--taxa", "600000", "--sonda", "x"], "entre 1 e 500000"),
        (["--taxa", "102400", "--sonda", "x", "--pontos", "1"], "entre 2 e 500"),
        (["--taxa", "102400", "--sonda", "x", "--freq-max", "30k"], "Nyquist efetiva"),
        (["--taxa", "102400", "--sonda", "x", "--canal-sonda", "1", "--freq-max", "51k"], "abaixo de 98%"),
        (
            [
                "--taxa",
                "102400",
                "--sonda",
                "x",
                "--canal-sonda",
                "1",
                "--canal-referencia",
                "0",
                "--freq-max",
                "25.2k",
            ],
            "abaixo de 98%",
        ),
        (
            ["--taxa", "102400", "--sonda", "x", "--canal-referencia", "1", "--canal-sonda", "1"],
            "não podem ser o mesmo",
        ),
        (["--taxa", "102400", "--sonda", "x", "--canal-sonda", "8"], "entre 0 e 7"),
        (
            ["--taxa", "102400", "--sonda", "x", "--canal-sonda", "1", "--canal-referencia", "0", "--ref-externa"],
            "captura de 1 canal",
        ),
        (["--taxa", "102400", "--sonda", "s" * 40], "no máximo 31"),
        (["--taxa", "102400", "--sonda", "///"], "nenhum caractere válido"),
        (["--taxa", "102400", "--sonda", "x", "--modo", "xyz"], "Modo desconhecido"),
        (["--taxa", "102400", "--sonda", "x", "--canal-sonda", "1", "--amplitude", "500mV"], "sem tipo"),
        (["--taxa", "102400", "--sonda", "x", "--canal-sonda", "1", "--amplitude", "0.5"], "sem unidade"),
        (["--taxa", "102400", "--sonda", "x", "--canal-sonda", "1", "--amplitude", "0Vpp"], "positivo"),
        (
            ["--taxa", "102400", "--sonda", "x", "--canal-sonda", "1", "--amplitude", "abc"],
            "Valor inválido para --amplitude",
        ),
        (
            ["--taxa", "102400", "--sonda", "x", "--canal-sonda", "1", "--amplitude", "500mVpp", "--ref-externa"],
            "não combinam",
        ),
        (
            [
                "--taxa",
                "102400",
                "--sonda",
                "x",
                "--canal-sonda",
                "1",
                "--amplitude",
                "500mVpp",
                "--canal-referencia",
                "0",
            ],
            "não combinam",
        ),
        (
            ["--taxa", "102400", "--sonda", "x", "--canal-sonda", "1", "--amplitude-por-ponto", "--ref-externa"],
            "não combinam",
        ),
        (
            ["--taxa", "102400", "--sonda", "x", "--canal-sonda", "1", "--grandeza", "potencia"],
            "Valor inválido para --grandeza",
        ),
        (
            ["--taxa", "102400", "--sonda", "x", "--canal-sonda", "1", "--grandeza", "tensao", "--amplitude", "2Arms"],
            "não em A",
        ),
    ],
)
def test_argumentos_invalidos_sao_recusados_antes_de_medir(bancada, args, trecho):
    rc, saida = bancada.rodar(*args, "-y")
    assert rc != 0
    assert trecho in saida
    assert bancada.chamadas() == []  # o ler_adc nem chegou a ser chamado


@com_e2e
def test_opcao_desconhecida_e_ajuda(bancada):
    rc, saida = bancada.rodar("--bogus")
    assert rc == 2 and "Opção desconhecida" in saida
    rc, saida = bancada.rodar("--help")
    assert rc == 0 and "--modo MODO" in saida


# --------------------------------------------------------------------------------------
# Coleta nova + o que o gerar_perfil_sonda.py faz com ela
# --------------------------------------------------------------------------------------
@com_e2e
def test_coleta_nova_grava_bins_validos_e_manifesto(coleta_base):
    b = coleta_base
    bins = b.bins()
    assert len(bins) == 3 and all(re.fullmatch(r"calibracao_\d+Hz_rep1\.bin", n) for n in bins)
    assert not list(b.pasta().glob(".em_andamento*"))  # nenhum temporário esquecido
    assert [m["status"] for m in b.manifesto()] == ["ok"] * 3
    assert (b.pasta() / "plano_coleta.txt").exists() and (b.pasta() / "ler_adc.log").exists()
    for nome in bins:
        h = cab.ler_cabecalho(b.pasta() / nome)
        assert h.versao_cabecalho == 5 and h.crc32_valido and h.faixa_adc_total_v_por_canal == (10.24, 10.24)
        assert h.problemas_integridade == [] and h.atraso_cs_iteracoes == (200, 100, 100)
        assert h.frequencia_hz == TAXA and list(h.lista_canais) == [0, 1]
        assert h.grandeza_por_canal == (0, 1) and h.sonda_id_por_canal == ("", SONDA)
        assert h.blocos_gravados == 1 and h.total_amostras_gravadas == SPB_TESTE
        assert nome.split("_")[1].removesuffix("Hz") in h.titulo  # a frequência pedida vai no título


@com_e2e
def test_coleta_serve_de_entrada_para_gerar_perfil_sonda(coleta_base, tmp_path, cli):
    saida_json = tmp_path / "perfil.json"
    rc, _, _ = cli(gerar_perfil, coleta_base.pasta(), "--resistencia-shunt", 1, "-o", saida_json)
    assert rc == 0
    pontos = json.loads(saida_json.read_text())["pontos"]
    assert len(pontos) == 3
    for p in pontos:  # o ganho recuperado é o da "sonda" simulada (passa-baixa 30 kHz)
        assert p["ganho"] == pytest.approx(float(planta_h(p["freq_hz"])), rel=0.02)


@com_e2e
def test_plano_sugerido_esta_dentro_da_banda_efetiva(bancada):
    """Com 2 canais a Nyquist efetiva é taxa/4: nenhuma frequência do plano pode passar disso."""
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--pontos", 20, "--sonda", SONDA, entradas="n\n"
    )  # cancela ao ser perguntado
    assert rc == 0 and "Cancelado antes de iniciar" in saida
    freqs = [int(f) for f in re.search(r"Frequências \(Hz\):\s+([\d ]+)", saida).group(1).split()]
    assert len(freqs) == 20 and freqs == sorted(freqs) and freqs[0] == 50
    assert freqs[-1] < TAXA / 4
    assert not bancada.capturas.exists()  # cancelou: nada foi criado


# --------------------------------------------------------------------------------------
# Erros do ponto: o script recusa o ruim e deixa o operador refazer
# --------------------------------------------------------------------------------------
@com_e2e
def test_captura_saturada_e_refeita_ate_ficar_boa(bancada):
    bancada.cenario("sat_sonda", "ok", "ok")
    rc, saida = bancada.rodar("--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y")
    assert rc == 0
    assert "saturou o ADC" in saida
    assert len(bancada.chamadas()) == 3  # a ruim foi medida de novo (sugestão padrão = [R])
    assert len(bancada.bins()) == 2 and [m["status"] for m in bancada.manifesto()] == ["ok", "ok"]


@com_e2e
@pytest.mark.parametrize(
    ("diretiva", "mensagem"),
    [
        ("crc_ruim", "CRC-32 do cabeçalho não confere"),
        ("sonda_errada", "id da sonda no cabeçalho"),
        ("grandeza_tensao", "não está marcado como 'corrente'"),
        ("cab_v1", "versão 1"),
        ("sem_cabecalho", "não começa com o cabeçalho"),
        ("truncar", "captura incompleta"),
        ("falha", "terminou com código 255"),
        ("sem_sinal_sonda", "sem sinal no canal da sonda"),
        ("sem_sinal_ref", "sem sinal no canal de referência"),
        ("sat_ref", "canal de referência (0) saturou"),
        ("freq_errada", "fora da planejada"),
        ("sobrescrita", "buffer(s) sobrescrito(s) antes de gravados"),  # cabeçalho v4: a PRU contou
        ("atrasada", "fora do instante previsto: a PRU não acompanhou"),
    ],
)
def test_cada_defeito_e_detectado_e_a_captura_ruim_nao_vira_ponto(bancada, diretiva, mensagem):
    bancada.cenario(diretiva, "ok", "ok")
    rc, saida = bancada.rodar("--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y")
    assert rc == 0
    assert mensagem in saida
    assert len(bancada.chamadas()) == 3
    assert len(bancada.bins()) == 2 and all(m["status"] == "ok" for m in bancada.manifesto())


@com_e2e
def test_ruido_no_sdo_e_firmware_v3_sao_aceitos(bancada):
    """Preâmbulo != 0 só avisa (ainda não validado em bancada); um cabeçalho v3 (firmware anterior aos contadores)
    continua valendo."""
    bancada.cenario("preambulo", "cab_v3")
    rc, saida = bancada.rodar("--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y")
    assert rc == 0 and "3 quadro(s) SPI com ruído na linha SDO" in saida
    assert len(bancada.chamadas()) == 2 and len(bancada.bins()) == 2
    status = [m["status"] for m in bancada.manifesto()]
    assert status[0].startswith("ok_com_aviso_preambulo") and status[1] == "ok"


@com_e2e
def test_avisos_nao_impedem_aceitar_e_ficam_no_manifesto(bancada):
    bancada.cenario("fraco", "cab_zero", "ok")
    rc, saida = bancada.rodar("--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y")
    assert rc == 0 and "sinal fraco" in saida
    status = [m["status"] for m in bancada.manifesto()]
    assert status[0] == "ok_com_aviso_fraco_ref_fraco_sonda" and status[1].startswith("ok_com_aviso_cabecalho_final")


@com_e2e
def test_ler_adc_travado_estoura_o_timeout_e_a_captura_e_refeita(bancada):
    bancada.cenario("travar", "ok", "ok")
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y", extra_env={"SH_LER_ADC_TIMEOUT": "2"}
    )
    assert rc == 0 and "estourou o tempo limite" in saida
    assert len(bancada.bins()) == 2


@com_e2e
def test_opcao_invalida_no_menu_nao_dispara_nova_medicao(bancada):
    # respostas: ENTER (mede), 'x' (inválida), 'c' (aceita) -- e o ponto 2 com ENTERs
    rc, saida = bancada.rodar("--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y", entradas="\nx\nc\n")
    assert rc == 0 and "Opção inválida" in saida
    assert len(bancada.chamadas()) == 2  # uma por ponto: o 'x' não mediu de novo


@com_e2e
def test_pular_e_retomar(bancada):
    # ponto 1: mede e aceita; ponto 2: 'p' (pula antes de medir)
    rc, _ = bancada.rodar("--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y", entradas="\nc\np\n")
    assert rc == 0 and len(bancada.bins()) == 1
    assert [m["status"] for m in bancada.manifesto()] == ["ok", "pulado"]
    rc, saida = bancada.rodar("--modo", "retomar", "--sonda", SONDA, "-y")  # taxa e plano vêm do plano salvo
    assert rc == 0 and "Faltam 1 captura" in saida
    assert len(bancada.bins()) == 2
    assert len(bancada.chamadas()) == 2


@com_e2e
def test_abortar_descarta_a_captura_em_andamento_e_mantem_as_aceitas(bancada):
    rc, saida = bancada.rodar("--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y", entradas="\nc\n\na\n")
    assert rc == 0 and "--modo retomar" in saida
    assert len(bancada.bins()) == 1 and not list(bancada.pasta().glob(".em_andamento*"))


@com_e2e
def test_retomar_com_taxa_diferente_da_do_plano_e_recusado(com_coleta):
    rc, saida = com_coleta.rodar("--modo", "retomar", "--sonda", SONDA, "--taxa", 51200, "-y")
    assert rc != 0 and "Taxa diferente da do plano" in saida
    assert com_coleta.chamadas() == []


# --------------------------------------------------------------------------------------
# Outros modos, sobre uma cópia da coleta base
# --------------------------------------------------------------------------------------
@com_e2e
def test_refazer_substitui_a_captura_antiga_e_a_arquiva(com_coleta):
    freq = com_coleta.bins()[0].split("_")[1].removesuffix("Hz")
    antes = (com_coleta.pasta() / f"calibracao_{freq}Hz_rep1.bin").read_bytes()
    com_coleta.cenario("sat_sonda", "ok")  # a 1ª tentativa sai ruim: a antiga NÃO pode ser arquivada por ela
    rc, saida = com_coleta.rodar("--modo", "refazer", "--freqs", freq, "--sonda", SONDA, "-y")
    assert rc == 0, saida
    assert len(com_coleta.bins()) == 3  # continua 1 captura por frequência
    arquivadas = list((com_coleta.pasta() / "descartadas").glob("*.bin"))
    assert len(arquivadas) == 1 and arquivadas[0].read_bytes() == antes
    assert (com_coleta.pasta() / f"calibracao_{freq}Hz_rep1.bin").read_bytes() != antes
    assert "substituido" in [m["status"] for m in com_coleta.manifesto()]


@com_e2e
def test_refazer_pula_frequencia_inexistente(com_coleta):
    rc, saida = com_coleta.rodar("--modo", "refazer", "--freqs", "999", "--sonda", SONDA, "-y")
    assert rc == 0 and "Não há captura de 999 Hz" in saida
    assert com_coleta.chamadas() == []


@com_e2e
def test_adensar_coloca_um_ponto_entre_cada_par_de_vizinhas(com_coleta):
    antes = sorted(int(n.split("_")[1].removesuffix("Hz")) for n in com_coleta.bins())
    rc, saida = com_coleta.rodar("--modo", "adensar", "--sonda", SONDA, "-y")
    assert rc == 0, saida
    depois = sorted(int(n.split("_")[1].removesuffix("Hz")) for n in com_coleta.bins())
    assert len(depois) == 2 * len(antes) - 1
    assert set(antes) <= set(depois)
    novos = sorted(set(depois) - set(antes))
    for baixo, alto, novo in zip(antes, antes[1:], novos):
        assert baixo < novo < alto
        assert novo == pytest.approx((baixo * alto) ** 0.5, rel=0.01)  # média geométrica (escala log)


@com_e2e
def test_refinar_mede_onde_o_ganho_muda_mais(com_coleta):
    rc, saida = com_coleta.rodar("--modo", "refinar", "--pontos", 1, "--sonda", SONDA, "-y")
    assert rc == 0, saida
    assert "Pontos extras sugeridos" in saida
    assert len(com_coleta.bins()) == 4
    # a sonda simulada só "cai" perto da frequência de corte: o ponto extra tem que vir da parte ALTA
    freqs = sorted(int(n.split("_")[1].removesuffix("Hz")) for n in com_coleta.bins())
    assert freqs[-2] > freqs[1]


@com_e2e
def test_resumo_nao_mede_nada(com_coleta):
    rc, saida = com_coleta.rodar("--modo", "resumo", "--sonda", SONDA)
    assert rc == 0 and "Resumo da coleta" in saida and "Próximos passos" in saida
    assert com_coleta.chamadas() == []


@com_e2e
def test_novo_sobre_pasta_existente_pede_decisao(com_coleta):
    rc, saida = com_coleta.rodar("--taxa", TAXA, "--pontos", 3, "--sonda", SONDA, "-y")
    assert rc != 0 and "--modo retomar" in saida  # com -y não decide por você
    # modo interativo, opção 2: arquiva a coleta anterior e recomeça do zero
    # respostas: 2 (arquivar), ENTER (iniciar), 4 x ENTER (2 pontos: medir + aceitar), 0 (nenhum ponto extra)
    rc, saida = com_coleta.rodar("--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, entradas="2\n" + "\n" * 5 + "0\n")
    assert rc == 0, saida
    arquivadas = list((com_coleta.capturas / "_arquivadas").glob(f"{SONDA}_*"))
    assert len(arquivadas) == 1 and len(list(arquivadas[0].glob("calibracao_*.bin"))) == 3
    assert len(com_coleta.bins()) == 2


# --------------------------------------------------------------------------------------
# Captura de 1 canal (padrão): só a sonda, Nyquist efetiva = taxa/2
# --------------------------------------------------------------------------------------
@com_e2e
def test_um_canal_vai_ate_perto_da_nyquist_inteira_e_o_cabecalho_tem_so_a_sonda(bancada):
    rc, saida = bancada.rodar(
        "--taxa",
        TAXA,
        "--canal-sonda",
        3,
        "--pontos",
        3,
        "--freq-min",
        1000,
        "--freq-max",
        50000,
        "--sonda",
        SONDA,
        "-y",
    )
    assert rc == 0, saida
    assert "passa de 90% da Nyquist efetiva (51200.0 Hz)" in saida  # 50 kHz = 97,7%: permitido, mas avisa
    assert [m["status"] for m in bancada.manifesto()] == [
        "ok"
    ] * 3  # inclusive o ponto de 50 kHz (2,05 amostras por ciclo)
    assert sorted(int(n.split("_")[1].removesuffix("Hz")) for n in bancada.bins())[-1] == 50000
    for nome in bancada.bins():
        h = cab.ler_cabecalho(bancada.pasta() / nome)
        assert h.crc32_valido and h.frequencia_hz == TAXA
        assert h.num_canais == 1 and list(h.lista_canais[:1]) == [3]
        assert h.grandeza_por_canal[0] == 1 and h.sonda_id_por_canal[0] == SONDA
    # o ler_adc recebeu UM canal só
    assert all(f":: {TAXA} 3 --blocos" in linha for linha in bancada.chamadas())
    assert "referência" not in "\n".join(re.findall(r"Canais:.*", saida)) and "Corrente real:       CONSTANTE" in saida


@com_e2e
def test_plano_de_um_canal_passa_do_limite_dos_dois_canais(bancada):
    rc, saida = bancada.rodar("--taxa", TAXA, "--canal-sonda", 1, "--pontos", 20, "--sonda", SONDA, entradas="n\n")
    assert rc == 0 and "Cancelado antes de iniciar" in saida
    freqs = [int(f) for f in re.search(r"Frequências \(Hz\):\s+([\d ]+)", saida).group(1).split()]
    assert TAXA / 4 < freqs[-1] < 0.9 * TAXA / 2  # 40,9 kHz: 80% de taxa/2 (com 2 canais seriam 20,4 kHz)
    assert "Nyquist efetiva 51200.0 Hz" in saida


@com_e2e
@pytest.mark.parametrize(
    ("diretiva", "mensagem"),
    # Só os que leem o canal da sonda pelo número dele (num canal só, o 1 é a coluna 0 do arquivo). O CRC e o tamanho
    # do arquivo não dependem do canal: o de dois canais acima já os confere.
    [
        ("sonda_errada", "id da sonda no cabeçalho"),
        ("grandeza_tensao", "não está marcado como 'corrente'"),
        ("sat_sonda", "canal da sonda (1) saturou"),
        ("sem_sinal_sonda", "sem sinal no canal da sonda"),
        ("freq_errada", "fora da planejada"),
    ],
)
def test_um_canal_detecta_os_mesmos_defeitos(bancada, diretiva, mensagem):
    bancada.cenario(diretiva, "ok", "ok")
    rc, saida = bancada.rodar("--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "-y")
    assert rc == 0
    assert mensagem in saida
    assert len(bancada.chamadas()) == 3
    assert len(bancada.bins()) == 2 and all(m["status"] == "ok" for m in bancada.manifesto())


@com_e2e
def test_ref_externa_pede_a_leitura_valida_a_entrada_e_grava_o_csv(bancada):
    # ponto 1: ENTER (medir), 'abc' (inválida), 707.1m (milivolts), ENTER (aceita); ponto 2: leitura em volts
    rc, saida = bancada.rodar(
        "--taxa",
        TAXA,
        "--canal-sonda",
        3,
        "--pontos",
        2,
        "--sonda",
        SONDA,
        "--ref-externa",
        "-y",
        entradas="\nabc\n707.1m\n\n\n0,7071\n\n",
    )
    assert rc == 0, saida
    assert "Valor inválido: 'abc'" in saida and "Leitura do osciloscópio: 0.7071 V RMS no shunt" in saida
    linhas = (bancada.pasta() / "referencia_externa.csv").read_text().splitlines()
    assert linhas[0] == "arquivo,v_shunt_rms_V" and len(linhas) == 3
    assert [ln.split(",")[1] for ln in linhas[1:]] == ["0.7071", "0.7071"]
    assert [m["ref_externa_v_rms"] for m in bancada.manifesto()] == ["0.7071", "0.7071"]
    assert "--referencia-externa --resistencia-shunt" in saida  # o comando sugerido para gerar o perfil


@com_e2e
def test_ref_externa_sem_leitura_avisa_e_deixa_o_ponto_de_fora_do_perfil(bancada, cli, tmp_path):
    rc, saida = bancada.rodar(
        "--taxa",
        TAXA,
        "--canal-sonda",
        3,
        "--pontos",
        2,
        "--sonda",
        SONDA,
        "--ref-externa",
        "-y",
        entradas="\n0.7071\n\n\n\n\n",
    )  # ponto 2 sem leitura (ENTER)
    assert rc == 0, saida
    assert "Sem leitura para este ponto" in saida and "1 captura(s) sem leitura do osciloscópio" in saida
    rc, _, err = cli(
        gerar_perfil, bancada.pasta(), "--referencia-externa", "--resistencia-shunt", 1, "-o", tmp_path / "p.json"
    )
    assert rc == 1 and "sem leitura do instrumento externo" in err  # sobrou 1 ponto: precisa de 2


@com_e2e
def test_um_canal_e_ref_externa_servem_de_entrada_para_gerar_perfil_sonda(coleta_1canal, tmp_path, cli):
    b = coleta_1canal
    assert [m["status"] for m in b.manifesto()] == ["ok"] * 3
    saida_json = tmp_path / "perfil.json"
    # shunt de 1 ohm: a leitura digitada (0,7071 V RMS) = 1 A de pico; o ler_adc falso gera H(f) V na sonda
    rc, _, err = cli(gerar_perfil, b.pasta(), "--referencia-externa", "--resistencia-shunt", 1, "-o", saida_json)
    assert rc == 0, err
    pontos = json.loads(saida_json.read_text())["pontos"]
    assert len(pontos) == 3
    for p in pontos:
        assert p["ganho"] == pytest.approx(float(planta_h(p["freq_hz"])), rel=0.02)
    # e a corrente constante informada à mão dá o mesmo perfil
    rc, _, err = cli(gerar_perfil, b.pasta(), "--amplitude-referencia", 1, "-o", tmp_path / "p2.json")
    assert rc == 0, err
    for p in json.loads((tmp_path / "p2.json").read_text())["pontos"]:
        assert p["ganho"] == pytest.approx(float(planta_h(p["freq_hz"])), rel=0.02)


@com_e2e
def test_refazer_com_ref_externa_nao_herda_a_leitura_antiga(com_coleta_1canal):
    b = com_coleta_1canal
    nome = b.bins()[0]
    antes = (b.pasta() / "referencia_externa.csv").read_text()
    # refaz o 1º ponto SEM digitar leitura (ENTER): a leitura antiga daquele arquivo tem que ser anulada
    freq = nome.split("_")[1].removesuffix("Hz")
    rc, saida = b.rodar("--modo", "refazer", "--freqs", freq, "--sonda", SONDA, "-y", canais=False, entradas="\n\n\n")
    assert rc == 0, saida
    depois = (b.pasta() / "referencia_externa.csv").read_text()
    assert depois.startswith(antes) and depois.splitlines()[-1] == f"{nome},"
    assert "1 captura(s) sem leitura do osciloscópio" in saida


@pytest.fixture
def com_coleta_1canal(coleta_1canal, tmp_path):
    b = Bancada(tmp_path)
    shutil.copytree(coleta_1canal.capturas, b.capturas)
    return b


@com_e2e
def test_sem_canal_da_sonda_o_script_pergunta(bancada):
    # respostas: canal 2; grandeza: opção 1 (corrente); referência: opção 2 (amplitude conhecida, 1 canal); ENTER = não
    # declarar a amplitude agora (cai em "amplitude constante": informada depois no gerar_perfil_sonda.py); depois só ENTERs
    rc, saida = bancada.rodar("--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y", canais=False, entradas="2\n1\n2\n")
    assert rc == 0, saida
    assert "Como o script vai saber a corrente real" in saida  # (o prompt do read não aparece com stdin em pipe)
    h = cab.ler_cabecalho(bancada.pasta() / bancada.bins()[0])
    assert h.num_canais == 1 and list(h.lista_canais[:1]) == [2]


@com_e2e
def test_sem_canal_da_sonda_e_sem_resposta_da_erro_claro(bancada):
    rc, saida = bancada.rodar("--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y", canais=False, eof=True)
    assert rc != 0 and "--canal-sonda" in saida
    assert bancada.chamadas() == []


@com_e2e
def test_retomar_herda_os_canais_do_plano(coleta_1canal, tmp_path):
    b = Bancada(tmp_path)
    shutil.copytree(coleta_1canal.capturas, b.capturas)
    (b.pasta() / b.bins()[0]).unlink()  # falta 1 ponto
    rc, saida = b.rodar("--modo", "retomar", "--sonda", SONDA, "-y", canais=False, entradas="\n0.7071\n\n")
    assert rc == 0, saida
    assert len(b.bins()) == 3 and f":: {TAXA} 3 --blocos" in b.chamadas()[0]  # canal 3, sem referência, vindo do plano
    assert "Faltam 1 captura" in saida


@com_e2e
def test_retomar_com_canais_diferentes_do_plano_e_recusado(coleta_1canal):
    antes = coleta_1canal.chamadas()
    rc, saida = coleta_1canal.rodar(
        "--modo", "retomar", "--sonda", SONDA, "--canal-sonda", 1, "--canal-referencia", 0, "-y", canais=False
    )
    assert rc != 0 and "Canais diferentes dos do plano" in saida
    assert coleta_1canal.chamadas() == antes  # nada novo foi medido


# --------------------------------------------------------------------------------------
# Metadados da captura: frequência e amplitude injetadas (ref: f=.. amp=..) no campo "descrição" do cabeçalho
# --------------------------------------------------------------------------------------
def descricoes(b: Bancada, sonda: str = SONDA) -> dict[str, str]:
    return {n: cab.ler_cabecalho(b.pasta(sonda) / n).descricao for n in b.bins(sonda)}


def freq_do_arquivo(nome: str) -> int:
    return int(nome.split("_")[1].removesuffix("Hz"))


@pytest.fixture(scope="module")
def coleta_amplitude(tmp_path_factory):
    """1 canal (canal 3), 3 pontos, senoide de 2 Vpp (= 1 V de pico), SEM digitar nada além de ENTER."""
    b = Bancada(tmp_path_factory.mktemp("coleta_amplitude"))
    rc, saida = b.rodar(
        "--taxa", TAXA, "--pontos", 3, "--sonda", SONDA, "--canal-sonda", 3, "--amplitude", "2 Vpp", "-y"
    )
    assert rc == 0, saida
    b.saida = saida
    return b


@com_e2e
def test_coleta_sem_amplitude_grava_so_a_frequencia_nos_metadados(coleta_base):
    for nome, descricao in descricoes(coleta_base).items():
        assert descricao == f"ref: f={freq_do_arquivo(nome)}Hz"  # 2 canais: a amplitude não é declarada
    assert "amplitude_ref" in (coleta_base.pasta() / "pontos_coletados.csv").read_text().splitlines()[0]
    assert all(m["amplitude_ref"] == "" for m in coleta_base.manifesto())


@com_e2e
def test_amplitude_constante_vai_para_os_metadados_o_manifesto_e_o_plano(coleta_amplitude):
    b = coleta_amplitude
    assert [m["status"] for m in b.manifesto()] == ["ok"] * 3
    assert {m["amplitude_ref"] for m in b.manifesto()} == {"2Vpp"}  # o texto foi limpo: "2 Vpp" -> "2Vpp"
    for nome, descricao in descricoes(b).items():
        assert descricao == f"ref: f={freq_do_arquivo(nome)}Hz amp=2Vpp"
    plano = (b.pasta() / "plano_coleta.txt").read_text()
    assert "amplitude=2Vpp" in plano and "amplitude_por_ponto=0" in plano
    assert "Referência:          senoide de 2Vpp em todas as frequências" in b.saida
    assert (
        "SENOIDE pura de 2Vpp" in b.saida and "ganho relativo à menor frequência (pela amplitude injetada)" in b.saida
    )
    # o comando sugerido não pede referência nenhuma (a amplitude está nos arquivos), só o --ganho de produção
    assert "gerar_perfil_sonda.py capturas/sonda_ci --ganho <G> --plot" in b.saida
    # e o ler_adc recebeu o -d
    assert all("-d ref: f=" in linha and " amp=2Vpp" in linha for linha in b.chamadas())


@com_e2e
def test_amplitude_constante_gera_o_perfil_sem_nenhuma_flag_de_referencia(coleta_amplitude, tmp_path, cli):
    saida_json = tmp_path / "perfil.json"
    rc, _, err = cli(gerar_perfil, coleta_amplitude.pasta(), "-o", saida_json)
    assert rc == 0, err
    perfil = json.loads(saida_json.read_text())
    assert perfil["calibracao_adc"]["modo_referencia"] == "amplitude" and len(perfil["pontos"]) == 3
    for p in perfil["pontos"]:  # o ler_adc falso injeta H(f) V por 1 V de pico: o perfil tem que devolver H(f)
        assert p["ganho"] == pytest.approx(float(planta_h(p["freq_hz"])), rel=0.02)


@com_e2e
def test_amplitude_por_ponto_pergunta_valida_e_grava_a_de_cada_captura(bancada, cli, tmp_path):
    # ponto 1: ENTER (medir), 'abc' (inválida), 2Vpp, ENTER (aceita);  ponto 2: ENTER, ENTER (mantém 2Vpp), ENTER;
    # ponto 3: ENTER, 500mVrms (muda), ENTER
    entradas = "\nabc\n2Vpp\n\n" + "\n\n\n" + "\n500mVrms\n\n"
    rc, saida = bancada.rodar(
        "--taxa",
        TAXA,
        "--pontos",
        3,
        "--sonda",
        SONDA,
        "--canal-sonda",
        3,
        "--amplitude-por-ponto",
        "-y",
        entradas=entradas,
    )
    assert rc == 0, saida
    assert "Amplitude inválida: 'abc'" in saida and "Amplitude injetada (gravada nos metadados): 2Vpp" in saida
    assert [m["amplitude_ref"] for m in bancada.manifesto()] == ["2Vpp", "2Vpp", "500mVrms"]
    por_arquivo = {m["arquivo"]: m["amplitude_ref"] for m in bancada.manifesto()}
    for nome, descricao in descricoes(bancada).items():
        assert descricao == f"ref: f={freq_do_arquivo(nome)}Hz amp={por_arquivo[nome]}"
    assert "amplitude_por_ponto=1" in (bancada.pasta() / "plano_coleta.txt").read_text()
    # amplitudes diferentes, mesmo ganho: o perfil lê a amplitude de CADA captura
    rc, _, err = cli(gerar_perfil, bancada.pasta(), "-o", tmp_path / "p.json")
    assert rc == 0, err
    for p in json.loads((tmp_path / "p.json").read_text())["pontos"]:
        assert p["ganho"] == pytest.approx(float(planta_h(p["freq_hz"])), rel=0.02)


@com_e2e
def test_amplitude_por_ponto_com_valor_inicial_e_enter_mantem(bancada):
    rc, saida = bancada.rodar(
        "--taxa",
        TAXA,
        "--pontos",
        2,
        "--sonda",
        SONDA,
        "--canal-sonda",
        3,
        "--amplitude-por-ponto",
        "--amplitude",
        "1Vpk",
        "-y",
    )  # só ENTERs: todos aceitam 1Vpk
    assert rc == 0, saida
    assert [m["amplitude_ref"] for m in bancada.manifesto()] == ["1Vpk", "1Vpk"]
    assert "valor inicial 1Vpk" in saida


@com_e2e
def test_amplitude_por_ponto_sem_valor_inicial_exige_a_primeira_amplitude(bancada):
    rc, saida = bancada.rodar(
        "--taxa",
        TAXA,
        "--pontos",
        2,
        "--sonda",
        SONDA,
        "--canal-sonda",
        3,
        "--amplitude-por-ponto",
        "-y",
        eof=True,
        entradas="\n\n",
    )  # ENTER (medir), ENTER (sem valor), EOF
    assert rc != 0 and "Informe a amplitude que o gerador está injetando" in saida
    assert bancada.chamadas() == []  # nada foi medido sem saber a amplitude


@com_e2e
def test_menu_interativo_amplitude_conhecida_e_igual_em_todos_os_pontos(bancada):
    # canal 2; corrente; referência: opção 2 (amplitude); '500mV' (sem tipo: recusada); 4Vpp; mesma em todos os pontos (ENTER = sim)
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "-y", canais=False, entradas="2\n1\n2\n500mV\n4Vpp\n\n"
    )
    assert rc == 0, saida
    assert "Amplitude inválida: '500mV' -- sem tipo" in saida
    assert {m["amplitude_ref"] for m in bancada.manifesto()} == {"4Vpp"}
    assert "amplitude_por_ponto=0" in (bancada.pasta() / "plano_coleta.txt").read_text()


@com_e2e
def test_menu_interativo_amplitude_que_muda_vira_por_ponto(bancada):
    # canal 2; corrente; opção 2; 4Vpp; "n" = muda entre os pontos; ponto 1: ENTER (medir), ENTER (mantém 4Vpp), ENTER;
    # ponto 2: ENTER, 2Vpp, ENTER
    rc, saida = bancada.rodar(
        "--taxa",
        TAXA,
        "--pontos",
        2,
        "--sonda",
        SONDA,
        "-y",
        canais=False,
        entradas="2\n1\n2\n4Vpp\nn\n" + "\n\n\n" + "\n2Vpp\n\n",
    )
    assert rc == 0, saida
    assert [m["amplitude_ref"] for m in bancada.manifesto()] == ["4Vpp", "2Vpp"]


@com_e2e
def test_retomar_herda_a_amplitude_do_plano_e_o_manifesto_antigo_ganha_a_coluna(coleta_amplitude, tmp_path):
    b = Bancada(tmp_path)
    shutil.copytree(coleta_amplitude.capturas, b.capturas)
    faltante = b.bins()[0]
    (b.pasta() / faltante).unlink()
    manifesto = b.pasta() / "pontos_coletados.csv"
    linhas = manifesto.read_text().splitlines()
    manifesto.write_text(
        "\n".join(ln.rsplit(",", 1)[0] for ln in linhas) + "\n"
    )  # como era antes da coluna amplitude_ref
    assert "amplitude_ref" not in manifesto.read_text()
    rc, saida = b.rodar("--modo", "retomar", "--sonda", SONDA, "-y", canais=False)
    assert rc == 0, saida
    assert len(b.bins()) == 3
    assert descricoes(b)[faltante] == f"ref: f={freq_do_arquivo(faltante)}Hz amp=2Vpp"  # veio do plano
    assert manifesto.read_text().splitlines()[0].endswith(",ref_externa_v_rms,amplitude_ref")
    assert b.manifesto()[-1]["amplitude_ref"] == "2Vpp"


@com_e2e
def test_amplitude_da_linha_de_comando_vence_a_do_plano_ao_retomar(coleta_amplitude, tmp_path):
    b = Bancada(tmp_path)
    shutil.copytree(coleta_amplitude.capturas, b.capturas)
    faltante = b.bins()[0]
    (b.pasta() / faltante).unlink()
    rc, saida = b.rodar("--modo", "retomar", "--sonda", SONDA, "--amplitude", "4Vpp", "-y", canais=False)
    assert rc == 0, saida
    assert descricoes(b)[faltante].endswith("amp=4Vpp")
    assert "amplitude=4Vpp" in (b.pasta() / "plano_coleta.txt").read_text()


# --------------------------------------------------------------------------------------
# A leitura de amplitude do script (awk) e a do Python (referencia.py) têm que concordar
# --------------------------------------------------------------------------------------
AMPLITUDES_DE_TESTE = [
    "500mVpp",
    "500 mV pp",
    "500mV_pp",
    "500mVp-p",
    "0,5Vpp",
    "1Vpk-pk",
    "250mVpk",
    "250mVp",
    "0.25V pico",
    "500uVpp",
    "500µVpp",
    "500μVpp",
    "1e-1Vpk",
    "2Arms",
    "353.55mVrms",
    "1.2 A_pp",
    "3kApk",
    "500mvpp",
    "1Vpeak",
    "2Aeficaz",
    ".5Vpk",
    "5.Vpk",
    "500mV",
    "2A",
    "2rms",
    "500pp",
    "10m",
    "500MVpp",
    "abc",
    "",
    "-1Vpp",
    "0Vpp",
    "500mVpp extra",
    "5k",
    "1e",
    "Vpp",
]
# Só o Python aceita: número puro (vale pico em A, por compatibilidade com --amplitude-referencia 0.5); o script
# o recusa de propósito (para uma amplitude gravada nos metadados, o número sem unidade é quase sempre engano).
SO_O_PYTHON_ACEITA = ["0.5", "2", "+500mVpp"]


@com_e2e
def test_script_e_python_aceitam_e_recusam_as_mesmas_amplitudes():
    entradas = AMPLITUDES_DE_TESTE + SO_O_PYTHON_ACEITA
    programa = 'source "$1"; shift; for a in "$@"; do t="$(normalizar_amplitude "$a")"; rc=$?; p="$(pico_da_amplitude "$a")"; printf "%s\\t%s\\t%s\\n" "$rc" "$t" "$p"; done'
    proc = subprocess.run(
        ["bash", "-c", programa, "_", str(SCRIPT), *entradas], capture_output=True, text=True, timeout=120, check=False
    )
    assert proc.returncode == 0, proc.stderr
    linhas = proc.stdout.split("\n")[: len(entradas)]
    assert len(linhas) == len(entradas)
    for entrada, linha in zip(entradas, linhas, strict=True):
        rc, texto, pico = linha.split("\t")
        try:
            esperado = analisar_amplitude(entrada)
        except ErroSHAN:
            esperado = None
        if entrada in SO_O_PYTHON_ACEITA:
            assert rc == "1" and esperado is not None, entrada
        elif esperado is None:
            assert rc == "1", f"o script aceitou '{entrada}', que o Python recusa: {texto}"
        else:
            assert rc == "0", f"o script recusou '{entrada}', que o Python aceita: {texto}"
            assert float(pico) == pytest.approx(esperado.pico, rel=1e-9), entrada
            # o texto limpo que vai para os metadados é aceito pelo Python e vale o mesmo
            assert analisar_amplitude(texto).pico == pytest.approx(esperado.pico, rel=1e-9), entrada


# --------------------------------------------------------------------------------------
# Faixa de entrada do ADC (cabeçalho v3): --faixa-adc
# --------------------------------------------------------------------------------------
def _cabecalhos(b: Bancada) -> list:
    return [cab.ler_cabecalho(b.pasta() / n) for n in b.bins()]


@com_e2e
def test_faixa_adc_e_repassada_ao_ler_adc_e_fica_no_cabecalho_de_cada_captura(bancada):
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "--faixa-adc", "5.12", "-y"
    )
    assert rc == 0, saida
    assert "Faixa do ADC" in saida and "±2.56 V" in saida
    assert all("--faixa-adc 1:5.12" in c for c in bancada.chamadas())
    cabecalhos = _cabecalhos(bancada)
    assert len(cabecalhos) == 2
    assert all(c.crc32_valido and c.faixa_adc_total_v_por_canal == (5.12,) for c in cabecalhos)
    assert "faixa_adc_sonda=5.12" in (bancada.pasta() / "plano_coleta.txt").read_text()


@com_e2e
def test_faixa_adc_por_papel_com_canal_de_referencia(bancada):
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--pontos", 2, "--sonda", SONDA, "--faixa-adc", "5.12", "--faixa-adc-referencia", "20.48", "-y"
    )
    assert rc == 0, saida
    assert all("--faixa-adc 1:5.12,0:20.48" in c for c in bancada.chamadas())
    assert all(
        c.faixa_adc_total_v_por_canal == (20.48, 5.12) for c in _cabecalhos(bancada)
    )  # ordem do cabeçalho: canal 0, canal 1


@com_e2e
def test_sem_faixa_adc_o_ler_adc_nao_recebe_a_opcao(bancada):
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "-y", faixa_adc=False
    )
    assert rc == 0, saida
    assert not any("--faixa-adc" in c for c in bancada.chamadas())
    assert "Faixa do ADC" not in saida


@com_e2e
@pytest.mark.parametrize("valor", ["7", "abc", "10", "5,2"])
def test_faixa_adc_invalida_e_recusada_antes_de_capturar(bancada, valor):
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "--faixa-adc", valor, "-y"
    )
    assert rc != 0 and "inválida" in saida
    assert bancada.chamadas() == []


@com_e2e
def test_faixa_adc_de_referencia_sem_canal_de_referencia_e_recusada(bancada):
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "--faixa-adc-referencia", "5.12", "-y"
    )
    assert rc != 0 and "só vale com --canal-referencia" in saida
    assert bancada.chamadas() == []


@com_e2e
def test_cabecalho_com_faixa_diferente_da_pedida_e_detectado(bancada):
    bancada.cenario("faixa_errada", "ok", "ok")
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "--faixa-adc", "5.12", "-y"
    )
    assert rc == 0 and "faixa do ADC no canal da sonda" in saida
    assert len(bancada.chamadas()) == 3 and len(bancada.bins()) == 2
    assert all(m["status"] == "ok" for m in bancada.manifesto())


@com_e2e
def test_firmware_antigo_sem_a_opcao_faixa_adc_falha_com_mensagem_do_ler_adc(bancada):
    bancada.cenario("cab_v2", "ok")
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "--faixa-adc", "5.12", "-y"
    )
    assert rc == 0 and "terminou com código 255" in saida  # a 1ª tentativa falhou; a 2ª (firmware novo) passou
    assert len(bancada.bins()) == 2


@com_e2e
def test_cabecalho_v8_e_aceito_com_o_crc_no_fim(bancada):
    """A v8 mudou o título e a descrição de lugar e pôs o CRC no byte 1020; o resto que o script lê ficou onde estava."""
    bancada.cenario("cab_v8", "cab_v8")
    rc, saida = bancada.rodar("--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "-y")
    assert rc == 0, saida
    assert all(m["status"] == "ok" for m in bancada.manifesto())
    assert all(c.versao_cabecalho == 8 and c.crc32_valido for c in _cabecalhos(bancada))


@com_e2e
def test_cabecalho_v9_de_4096_bytes_e_aceito(bancada):
    """A v9 (11/11/2026) tem 4096 bytes: o tamanho do arquivo, o CRC do cabeçalho (sobre os 4096 bytes) e as amostras
    conferidas pelo script têm de partir do tamanho que o próprio cabeçalho diz, e não de 1024."""
    bancada.cenario("cab_v9", "cab_v9")
    rc, saida = bancada.rodar("--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "-y")
    assert rc == 0, saida
    assert all(m["status"] == "ok" for m in bancada.manifesto())
    assert all(c.versao_cabecalho == 9 and c.crc32_valido and c.tamanho_cabecalho == 4096 for c in _cabecalhos(bancada))


@com_e2e
def test_cabecalho_v2_do_firmware_antigo_continua_aceito_sem_faixa_adc(bancada):
    bancada.cenario("cab_v2", "cab_v2")
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "-y", faixa_adc=False
    )
    assert rc == 0, saida
    # sem --faixa-adc o ADC fica em ±10,24 V e o tom de 1 V sai "fraco" (<10% da escala): só aviso, nunca erro de cabeçalho
    assert all(m["status"].startswith("ok") and "crc" not in m["status"] for m in bancada.manifesto())
    assert len(bancada.bins()) == 2
    assert all(c.versao_cabecalho == 2 and c.crc32_valido for c in _cabecalhos(bancada))


@com_e2e
def test_refazer_herda_a_faixa_adc_do_plano(bancada):
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "--faixa-adc", "5.12", "-y"
    )
    assert rc == 0, saida
    freq = bancada.bins()[0].split("_")[1].removesuffix("Hz")
    bancada.cenario("ok")
    rc, saida = bancada.rodar("--modo", "refazer", "--freqs", freq, "--sonda", SONDA, "-y", canais=False)
    assert rc == 0, saida
    assert len(bancada.chamadas()) == 1 and "--faixa-adc 1:5.12" in bancada.chamadas()[0]


# --------------------------------------------------------------------------------------
# Esperas do CS (--atraso-cs): repassadas ao ler_adc para calibrar acima de ~140 kS/s
# --------------------------------------------------------------------------------------
@com_e2e
def test_atraso_cs_e_repassado_ao_ler_adc_conferido_no_cabecalho_e_guardado_no_plano(bancada):
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "--atraso-cs", "50,25,25", "-y"
    )
    assert rc == 0, saida
    assert "Esperas do CS:       50,25,25" in saida
    assert all("--atraso-cs 50,25,25" in c for c in bancada.chamadas())
    assert all(c.atraso_cs_iteracoes == (50, 25, 25) for c in _cabecalhos(bancada))
    assert all(m["status"].startswith("ok") for m in bancada.manifesto())
    assert "atraso_cs=50,25,25" in (bancada.pasta() / "plano_coleta.txt").read_text()
    freq = bancada.bins()[0].split("_")[1].removesuffix("Hz")  # refazer um ponto herda as esperas do plano
    bancada.cenario("ok")
    rc, saida = bancada.rodar("--modo", "refazer", "--freqs", freq, "--sonda", SONDA, "-y", canais=False)
    assert rc == 0, saida
    assert "--atraso-cs 50,25,25" in bancada.chamadas()[-1]


@com_e2e
def test_sem_atraso_cs_o_ler_adc_nao_recebe_a_opcao(bancada):
    rc, saida = bancada.rodar("--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "-y")
    assert rc == 0, saida
    assert not any("--atraso-cs" in c for c in bancada.chamadas())
    assert "Esperas do CS" not in saida


@com_e2e
@pytest.mark.parametrize("valor", ["0,1,1", "10001,1,1", "50,25", "50;25;25", "a,b,c", "50,25,25,1"])
def test_atraso_cs_invalido_e_recusado_antes_de_capturar(bancada, valor):
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "--atraso-cs", valor, "-y"
    )
    assert rc != 0 and "--atraso-cs" in saida and "inválido" in saida
    assert bancada.chamadas() == []


@com_e2e
def test_cabecalho_com_esperas_diferentes_das_pedidas_e_detectado(bancada):
    bancada.cenario("atraso_errado", "ok", "ok")
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", SONDA, "--atraso-cs", "50,25,25", "-y"
    )
    assert rc == 0 and "esperas do CS: o cabeçalho registra 1,1,1" in saida
    assert len(bancada.chamadas()) == 3 and len(bancada.bins()) == 2  # a captura errada foi refeita


# --------------------------------------------------------------------------------------
# Cadeia de tensão (--grandeza tensao): mesma coleta, cabeçalho e textos de tensão
# --------------------------------------------------------------------------------------
CADEIA = "cadeia_ci"


@pytest.fixture(scope="module")
def coleta_tensao(tmp_path_factory):
    """1 canal (canal 1), 3 pontos, --grandeza tensao e a leitura do osciloscópio na entrada da cadeia (em formatos
    diferentes: com 'Vrms', em mV e com vírgula decimal -- todas valem 0,7071 V RMS = 1 V de pico)."""
    b = Bancada(tmp_path_factory.mktemp("coleta_tensao"))
    entradas = "\n0.7071 Vrms\n\n" + "\n707.1 mV\n\n" + "\n0,7071\n\n"
    rc, saida = b.rodar(
        "--taxa",
        TAXA,
        "--canal-sonda",
        1,
        "--pontos",
        3,
        "--sonda",
        CADEIA,
        "--grandeza",
        "Tensao",
        "--ref-externa",
        "-y",
        entradas=entradas,
    )
    assert rc == 0, saida
    b.saida = saida
    return b


@com_e2e
def test_tensao_marca_o_cabecalho_e_pede_a_tensao_na_entrada_da_cadeia(coleta_tensao):
    b = coleta_tensao
    assert [m["status"] for m in b.manifesto(CADEIA)] == ["ok"] * 3
    for nome in b.bins(CADEIA):
        h = cab.ler_cabecalho(b.pasta(CADEIA) / nome)
        assert h.crc32_valido and h.num_canais == 1
        assert h.grandeza_por_canal[0] == 0 and h.sonda_id_por_canal[0] == CADEIA  # 0 = tensão
    assert all("--grandeza 1:tensao" in c for c in b.chamadas())
    assert "Grandeza:            tensão" in b.saida and "Tensão real:" in b.saida
    assert "Leitura do osciloscópio: 0.7071 V RMS na entrada da cadeia" in b.saida
    assert "shunt" not in b.saida  # nenhuma instrução de corrente vazou para a coleta de tensão
    linhas = (b.pasta(CADEIA) / "referencia_externa.csv").read_text().splitlines()
    assert linhas[0] == "arquivo,tensao_rms_V" and [ln.split(",")[1] for ln in linhas[1:]] == ["0.7071"] * 3
    assert "grandeza=tensao" in (b.pasta(CADEIA) / "plano_coleta.txt").read_text()


@com_e2e
def test_tensao_com_ref_externa_gera_o_perfil_sem_resistencia_de_shunt(coleta_tensao, tmp_path, cli):
    assert "--referencia-externa --ganho <G> --plot" in coleta_tensao.saida  # o comando sugerido, sem o truque do 1 ohm
    saida_json = tmp_path / "cadeia.json"
    rc, _, err = cli(gerar_perfil, coleta_tensao.pasta(CADEIA), "--referencia-externa", "-o", saida_json)
    assert rc == 0, err
    pontos = json.loads(saida_json.read_text())["pontos"]
    assert len(pontos) == 3
    for p in pontos:
        assert p["ganho"] == pytest.approx(float(planta_h(p["freq_hz"])), rel=0.02)


@com_e2e
def test_tensao_detecta_a_sonda_marcada_como_corrente(bancada):
    bancada.cenario("grandeza_corrente", "ok", "ok")
    rc, saida = bancada.rodar(
        "--taxa", TAXA, "--canal-sonda", 1, "--pontos", 2, "--sonda", CADEIA, "--grandeza", "tensao", "-y"
    )
    assert rc == 0, saida
    assert "não está marcado como 'tensão'" in saida
    assert len(bancada.chamadas()) == 3
    assert len(bancada.bins(CADEIA)) == 2 and all(m["status"] == "ok" for m in bancada.manifesto(CADEIA))


@com_e2e
def test_tensao_com_dois_canais_marca_os_dois_e_sugere_os_canais_explicitos(bancada, tmp_path, cli):
    rc, saida = bancada.rodar("--taxa", TAXA, "--pontos", 3, "--sonda", CADEIA, "--grandeza", "tensao", "-y")
    assert rc == 0, saida
    for nome in bancada.bins(CADEIA):
        h = cab.ler_cabecalho(bancada.pasta(CADEIA) / nome)
        assert h.grandeza_por_canal == (0, 0) and h.sonda_id_por_canal == ("", CADEIA)
    assert "--canal-referencia 0 --canal-sonda 1 --resistencia-shunt 1" in saida
    assert "se cancela" in saida  # o filtro do ADC é o mesmo nos dois canais: o perfil sai sem ele
    saida_json = tmp_path / "cadeia2.json"
    rc, _, err = cli(
        gerar_perfil,
        bancada.pasta(CADEIA),
        "--canal-referencia",
        0,
        "--canal-sonda",
        1,
        "--resistencia-shunt",
        1,
        "-o",
        saida_json,
    )
    assert rc == 0, err
    for p in json.loads(saida_json.read_text())["pontos"]:
        assert p["ganho"] == pytest.approx(float(planta_h(p["freq_hz"])), rel=0.02)


@com_e2e
def test_retomar_herda_a_grandeza_do_plano(coleta_tensao, tmp_path):
    b = Bancada(tmp_path)
    shutil.copytree(coleta_tensao.capturas, b.capturas)
    faltante = b.bins(CADEIA)[0]
    (b.pasta(CADEIA) / faltante).unlink()
    rc, saida = b.rodar("--modo", "retomar", "--sonda", CADEIA, "-y", canais=False, entradas="\n0.7071\n\n")
    assert rc == 0, saida
    assert "--grandeza 1:tensao" in b.chamadas()[0]
    assert cab.ler_cabecalho(b.pasta(CADEIA) / faltante).grandeza_por_canal[0] == 0
    assert (b.pasta(CADEIA) / "referencia_externa.csv").read_text().splitlines()[0] == "arquivo,tensao_rms_V"


@com_e2e
def test_plano_antigo_sem_grandeza_vale_corrente_e_a_linha_de_comando_so_avisa(coleta_1canal, tmp_path):
    b = Bancada(tmp_path)
    shutil.copytree(coleta_1canal.capturas, b.capturas)
    plano = b.pasta() / "plano_coleta.txt"
    plano.write_text("\n".join(ln for ln in plano.read_text().splitlines() if not ln.startswith("grandeza=")) + "\n")
    (b.pasta() / b.bins()[0]).unlink()
    rc, saida = b.rodar("--modo", "retomar", "--sonda", SONDA, "-y", canais=False, entradas="\n0.7071\n\n")
    assert rc == 0, saida
    assert "--grandeza 3:corrente" in b.chamadas()[-1]  # a versão antiga do script só calibrava corrente
    (b.pasta() / b.bins()[0]).unlink()
    rc, saida = b.rodar(
        "--modo", "retomar", "--sonda", SONDA, "--grandeza", "tensao", "-y", canais=False, entradas="\n0.7071\n\n"
    )
    assert rc == 0, saida
    assert "planejada como 'corrente'" in saida and "--grandeza 3:tensao" in b.chamadas()[-1]
    assert "grandeza=tensao" in plano.read_text()
    # o CSV começou com a coluna de shunt: continua com ela, e o comando sugerido usa 1 ohm para lê-la como tensão
    assert (b.pasta() / "referencia_externa.csv").read_text().splitlines()[0] == "arquivo,v_shunt_rms_V"
    assert "--referencia-externa --resistencia-shunt 1 --ganho <G>" in saida


@com_e2e
def test_retomar_coleta_de_ref_externa_com_amplitude_e_recusado(coleta_1canal):
    antes = coleta_1canal.chamadas()
    rc, saida = coleta_1canal.rodar("--modo", "retomar", "--sonda", SONDA, "--amplitude", "2Vpp", "-y", canais=False)
    assert rc != 0 and "planejada com --ref-externa" in saida
    assert coleta_1canal.chamadas() == antes


@com_e2e
def test_menu_interativo_pergunta_a_grandeza(bancada):
    # canal 2; grandeza: opção 2 (tensão); referência: opção 1 (osciloscópio); em cada ponto: ENTER, leitura, ENTER
    rc, saida = bancada.rodar(
        "--taxa",
        TAXA,
        "--pontos",
        2,
        "--sonda",
        CADEIA,
        "-y",
        canais=False,
        entradas="9\n2\n2\n1\n" + "\n0.7071\n\n" * 2,
    )
    assert rc == 0, saida
    assert "Canal inválido: '9'" in saida  # um canal digitado errado é perguntado de novo (não aborta)
    assert "Como o script vai saber a tensão real injetada na entrada da cadeia?" in saida
    assert "Osciloscópio na entrada da cadeia" in saida
    h = cab.ler_cabecalho(bancada.pasta(CADEIA) / bancada.bins(CADEIA)[0])
    assert list(h.lista_canais[:1]) == [2] and h.grandeza_por_canal[0] == 0
    assert (bancada.pasta(CADEIA) / "referencia_externa.csv").read_text().startswith("arquivo,tensao_rms_V")


@com_e2e
def test_amplitude_na_cadeia_de_tensao_e_no_pino_do_adc(bancada):
    rc, saida = bancada.rodar(
        "--taxa",
        TAXA,
        "--canal-sonda",
        1,
        "--pontos",
        2,
        "--sonda",
        CADEIA,
        "--grandeza",
        "tensao",
        "--amplitude",
        "1Vpp",
        "-y",
    )
    assert rc == 0, saida
    assert "no PINO DO ADC" in saida and "para o pino do ADC receber 1Vpp" in saida
    assert all(d.endswith("amp=1Vpp") for d in descricoes(bancada, CADEIA).values())


@com_e2e
def test_refinar_com_pontos_invalido_e_recusado(com_coleta):
    rc, saida = com_coleta.rodar("--modo", "refinar", "--pontos", "abc", "--sonda", SONDA, "-y")
    assert rc != 0 and "Pontos extras (--pontos)" in saida
    assert com_coleta.chamadas() == []


@com_e2e
def test_novo_sobre_pasta_existente_que_retoma_usa_as_repeticoes_do_plano(com_coleta):
    plano = com_coleta.pasta() / "plano_coleta.txt"
    plano.write_text(plano.read_text().replace("repeticoes=1", "repeticoes=2"))
    # opção 1 (retomar) do menu de pasta existente; o resto, ENTERs (confirma e mede/aceita cada captura); 0 extras
    rc, saida = com_coleta.rodar("--taxa", TAXA, "--pontos", 3, "--sonda", SONDA, entradas="1\n" + "\n" * 7 + "0\n")
    assert rc == 0, saida
    assert "Faltam 3 captura" in saida  # a rep2 de cada frequência (sem o bug, o padrão 1 do modo novo vencia o plano)
    assert len(com_coleta.bins()) == 6
