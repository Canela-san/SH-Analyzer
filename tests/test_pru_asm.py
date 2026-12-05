"""Lógica do ``firmware/spi_core.asm``, conferida no mini-simulador ``pru_sim`` (sem BeagleBone, sem ``clpru``).

O assembly da PRU não roda no CI. O simulador executa o fonte de verdade e registra cada palavra que sai pelo MOSI;
estes testes conferem a CONFIGURAÇÃO do ADS8688 (ordem das transações, comandos de faixa por canal), que o laço de
amostragem grava amostras, a GRADE DE TEMPO das amostras (desde 22/10/2026, EXATA: toda descida do CS sai um
período, ao ciclo, depois da anterior, com troca de buffer, rebase do contador, latências de memória hipotéticas e
escritas na DDR que demoram) e os contadores de integridade e de tempo que a PRU publica.
Não verificam a temporização real (as latências daqui são hipóteses) nem a sintaxe do ``clpru`` -- compile (``make``
em ``firmware/``) e teste no BeagleBone depois de mexer no assembly.
"""

import random
from pathlib import Path

import pytest
from pru_sim import (
    ENDERECO_CONTADOR_CICLOS,
    ENDERECO_SHARED_RAM,
    INSTRUCOES_IMEM_PRU,
    LATENCIAS_PRU_REAL,
    MASCARA32,
    OFFSET_AMOSTRAS_ATRASADAS,
    OFFSET_AMOSTRAS_POR_BUFFER,
    OFFSET_ATRASO_CS_SETUP,
    OFFSET_ATRASO_MAXIMO,
    OFFSET_AUTO_SEQ_MASK,
    OFFSET_BUFFER_0_READY,
    OFFSET_BUFFER_1_READY,
    OFFSET_BUFFERS_SOBRESCRITOS,
    OFFSET_CICLOS_REBASE,
    OFFSET_DIVERGENCIAS_FASE_A,
    OFFSET_DIVERGENCIAS_FASE_C,
    OFFSET_FOLGA_MINIMA,
    OFFSET_MODO_SPI,
    OFFSET_QUADROS_PREAMBULO_RUIM,
    OFFSET_RANGE_SEL,
    OFFSET_VERSAO_PROTOCOLO,
    PRU,
    Latencias,
    ModeloADC,
    memoria_configurada,
)
from supraharmonicos.constantes import DURACAO_TRANSITORIO_FAIXA_S

ASM = Path(__file__).resolve().parents[1] / "firmware" / "spi_core.asm"


CMD_CANAIS_LIGADOS = 0x0500       # escrita de 0 no registrador 02h (canais desligados): todos ligados
CMD_FORMATO_SDO = 0x0700          # escrita de 0 no registrador 03h (formato do SDO, daisy chain, alarme)
CMD_AUTO_SEQ_EN = 0x0300          # escrita no registrador 01h (AUTO_SEQ_EN)
CMD_AUTO_RST = 0xA000             # comando AUTO_RST (varredura automática)
CMD_RANGE_SEL_CANAL0 = 0x0B00     # escrita no registrador 05h (RANGE_SEL0); canal N soma N * 0x200


def comando_range(canal: int, codigo: int) -> int:
    return CMD_RANGE_SEL_CANAL0 + canal * 0x200 + codigo


def configuracao(mascara: int, range_sel: int | None = 0, max_transacoes: int = 20) -> list[int]:
    """Palavras de comando (16 bits) das transações de CONFIGURAÇÃO depois das escritas fixas de 02h e 03h (que
    abrem toda configuração desde 23/10/2026): do AUTO_SEQ_EN até o AUTO_RST, inclusive."""
    pru = PRU(ASM, memoria_configurada(mascara, range_sel))
    pru.executar(max_transacoes=max_transacoes)
    palavras = [t.palavra16 for t in pru.transacoes]
    assert CMD_AUTO_RST in palavras, "o assembly não chegou a enviar o AUTO_RST"
    assert palavras[:2] == [CMD_CANAIS_LIGADOS, CMD_FORMATO_SDO]
    return palavras[2: palavras.index(CMD_AUTO_RST) + 1]


def nibbles(**codigos: int) -> int:
    """nibbles(c0=2, c3=1) -> range_sel com o código 2 no canal 0 e 1 no canal 3."""
    valor = 0
    for nome, codigo in codigos.items():
        valor |= codigo << (4 * int(nome[1:]))
    return valor


def test_offsets_usados_pelo_simulador_batem_com_o_assembly():
    """O assembly lê a máscara e o range_sel por offset fixo; se alguém mover um campo da struct, falha aqui."""
    texto = ASM.read_text(encoding="utf-8")
    assert f"LBBO &r8, r14, {OFFSET_AUTO_SEQ_MASK}, 4" in texto
    assert f"LBBO &r9, r14, {OFFSET_RANGE_SEL}, 4" in texto


def test_sem_faixa_pedida_todos_os_canais_ficam_na_faixa_padrao():
    """range_sel = 0 (compatível com o comportamento histórico): AUTO_SEQ_EN, RANGE_SEL = 0 de cada canal, AUTO_RST."""
    assert configuracao(0b00000011, 0) == [
        CMD_AUTO_SEQ_EN | 0b11, comando_range(0, 0), comando_range(1, 0), CMD_AUTO_RST]


def test_faixa_por_canal_vai_para_o_registrador_do_proprio_canal():
    palavras = configuracao(0b00000011, nibbles(c0=0, c1=2))
    assert palavras == [CMD_AUTO_SEQ_EN | 0b11, comando_range(0, 0), comando_range(1, 2), CMD_AUTO_RST]


def test_canal_7_usa_o_ultimo_nibble_e_o_ultimo_registrador():
    palavras = configuracao(0b10000001, nibbles(c0=1, c7=2))
    assert palavras == [CMD_AUTO_SEQ_EN | 0b10000001, comando_range(0, 1), comando_range(7, 2), CMD_AUTO_RST]
    assert comando_range(7, 2) == 0x1902          # registrador 0Ch: (0x0C << 9) | 0x100 | 2


@pytest.mark.parametrize("mascara", [0b00000001, 0b00000010, 0b01010101, 0b11111111, 0b10000000])
def test_um_comando_de_faixa_por_canal_habilitado_em_ordem_crescente(mascara):
    canais = [c for c in range(8) if mascara >> c & 1]
    codigos = {f"c{c}": 1 + (c % 2) for c in canais}              # 1 e 2 alternados: nenhum é o padrão
    palavras = configuracao(mascara, nibbles(**codigos))
    esperado = [CMD_AUTO_SEQ_EN | mascara] + [comando_range(c, 1 + (c % 2)) for c in canais] + [CMD_AUTO_RST]
    assert palavras == esperado


def test_nibble_de_canal_desabilitado_e_ignorado():
    """Só os canais da máscara são escritos: o código do canal 5 (desabilitado) não gera transação."""
    palavras = configuracao(0b00000011, nibbles(c0=2, c1=1, c5=2))
    assert palavras == [CMD_AUTO_SEQ_EN | 0b11, comando_range(0, 2), comando_range(1, 1), CMD_AUTO_RST]


def test_o_codigo_padrao_tambem_e_escrito_porque_o_registrador_do_adc_persiste():
    """O ADS8688 não reinicia quando a PRU reinicia: sem escrever o 0, a faixa da captura anterior ficaria valendo
    e o cabeçalho (que diz 'faixa 0') mentiria."""
    palavras = configuracao(0b00000010, nibbles(c1=0))
    assert comando_range(1, 0) in palavras


@pytest.mark.parametrize("bits", range(0, 4))
def test_comandos_de_configuracao_tem_24_ciclos_de_sclk_e_o_auto_rst_32(bits):
    pru = PRU(ASM, memoria_configurada(0b00000011, nibbles(c0=bits % 3, c1=(bits + 1) % 3)))
    pru.executar(max_transacoes=8)
    por_palavra = {t.palavra16: t.ciclos_sclk for t in pru.transacoes}
    for palavra, ciclos in por_palavra.items():
        if palavra == CMD_AUTO_RST:
            assert ciclos == 32
        elif palavra & 0x0100:                                       # escrita em registrador de programa
            assert ciclos == 24, hex(palavra)


@pytest.mark.parametrize("mascara", [0b00000001, 0b10000000, 0b11111111])
def test_02h_e_03h_sao_escritos_com_0_antes_de_tudo_em_24_ciclos(mascara):
    """[23/10/2026] O ADS8688 não reinicia entre capturas: os registradores 02h (canais desligados) e 03h (formato do
    SDO) voltam ao padrão (0) em toda configuração, antes do AUTO_SEQ_EN, sem mexer na faixa (um RST mexeria)."""
    pru = PRU(ASM, memoria_configurada(mascara, nibbles(c0=2, c7=1)))
    pru.executar(max_transacoes=4)
    assert [t.palavra16 for t in pru.transacoes[:3]] == [CMD_CANAIS_LIGADOS, CMD_FORMATO_SDO, CMD_AUTO_SEQ_EN | mascara]
    assert [t.ciclos_sclk for t in pru.transacoes[:2]] == [24, 24]


def test_so_o_nibble_de_cada_canal_vale_nao_o_registrador_inteiro():
    """Códigos com bits acima do nibble do canal vizinho não vazam: canal 0 = 0x2, canal 1 = 0x1."""
    palavras = configuracao(0b11, 0x12)
    assert palavras[1] == comando_range(0, 2) and palavras[2] == comando_range(1, 1)


def test_depois_da_configuracao_o_laco_principal_grava_amostras_na_ddr():
    pru = PRU(ASM, memoria_configurada(0b00000011, nibbles(c0=0, c1=2)), ModeloADC(0xABCD))
    pru.executar(max_transacoes=16)
    assert pru.escritas_ddr, "nenhuma amostra gravada na DDR"
    assert all(valor == 0xABCD for _, valor in pru.escritas_ddr[:8])
    enderecos = [e for e, _ in pru.escritas_ddr[:8]]
    assert enderecos == [0x9F000000 + 2 * i for i in range(8)]       # amostras de 16 bits, consecutivas


def test_cabe_na_imem_da_pru_com_folga_para_o_codigo_c():
    pru = PRU(ASM, memoria_configurada(0b1))
    assert pru.total_instrucoes <= INSTRUCOES_IMEM_PRU - 150, (
        f"{pru.total_instrucoes} instruções no .asm: sobram poucas das {INSTRUCOES_IMEM_PRU} da IMEM para o main() em C"
    )


def test_nenhum_desvio_condicional_passa_do_alcance_do_qb():
    """QB* só alcança +-511 instruções; mais que isso exige JMP (o clpru recusa o resto na montagem)."""
    assert PRU(ASM, memoria_configurada(0b1)).violacoes_desvio == []


# --------------------------------------------------------------------------------------
# Laço principal: grade de tempo das amostras e detectores de integridade (revisão out/2026)
# --------------------------------------------------------------------------------------
CONFIG_1CANAL = 5               # transações de configuração com 1 canal: 02h, 03h, AUTO_SEQ_EN, RANGE_SEL e AUTO_RST
PERIODO = 2000                  # 100 kS/s a 200 MHz
BUFFER = 12                     # amostras por buffer nos testes: > 7, os eventos de troca, e com amostras comuns


def pru_laco(buffer: int = BUFFER, periodo: int = PERIODO, adc: ModeloADC | None = None, atrasos=None,
             latencias: Latencias | None = None, modo_spi: int = 0) -> PRU:
    """PRU com 1 canal e buffers de ``buffer`` amostras, pedidos como o ARM pede (``amostras_por_buffer``, desde o
    protocolo 6; o máximo, 1.048.576, é inviável de simular inteiro)."""
    mem = memoria_configurada(0b10, 0, periodo_ticks=periodo)
    mem[ENDERECO_SHARED_RAM + OFFSET_MODO_SPI] = modo_spi
    mem[ENDERECO_SHARED_RAM + OFFSET_AMOSTRAS_POR_BUFFER] = buffer
    if atrasos is not None:
        for k, valor in enumerate(atrasos):
            mem[ENDERECO_SHARED_RAM + OFFSET_ATRASO_CS_SETUP + 4 * k] = valor
    return PRU(ASM, mem, adc, latencias)


def intervalos(pru: PRU) -> list[int]:
    instantes = pru.instantes_cs[CONFIG_1CANAL:]
    return [b - a for a, b in zip(instantes, instantes[1:])]


def contador(pru: PRU, offset: int) -> int:
    return pru.ler_mem(ENDERECO_SHARED_RAM + offset, 4)


def test_grade_de_tempo_continua_na_troca_de_buffer_e_no_comeco():
    """Antes, o contador de ciclos era zerado DEPOIS da transação da última amostra de cada buffer: a 1ª do buffer
    seguinte saía ~1400 ciclos atrasada (+0,697 amostra a 100 kS/s, medido nas 57 trocas da captura T7c). E o
    zero antes da configuração fazia as primeiras amostras de toda captura saírem mais rápido que o pedido."""
    pru = pru_laco()
    pru.executar(max_transacoes=CONFIG_1CANAL + 3 * BUFFER + 6)   # 3 trocas de buffer no meio, com os eventos
    assert set(intervalos(pru)) == {PERIODO}, intervalos(pru)   # exato: até 21/10/2026, 0 a 2 ciclos de jitter


def test_rebase_do_contador_mantem_a_grade_e_evita_a_trava_em_2_elevado_a_32():
    """O contador da PRU trava em 0xFFFFFFFF (~21,5 s). Simula uma captura já rodando há ~10,7 s: o rebase (o
    contador zerado e o alvo recuado o mesmo tanto) acontece sem mexer no intervalo entre amostras.

    Com a escrita que ZERA o contador (como na BeagleBone), a versão que escrevia CYCLE - 2^31 falhava aqui: a grade
    atrasava ~1 quadro mais o que já tinha passado de 2^31, como os degraus de 5 a 13 µs a cada 10,74 s medidos na
    varredura T7e de 21/10/2026."""
    pru = pru_laco(buffer=1 << 20)
    pru.executar(max_transacoes=CONFIG_1CANAL + 3)
    salto = (1 << 31) - 5_000                                 # o contador e o alvo andam juntos, como no tempo real
    pru.base_contador -= salto
    pru.regs[17] = (pru.regs[17] + salto) & MASCARA32
    pru.executar(max_transacoes=CONFIG_1CANAL + 12)
    assert pru.ler_mem(ENDERECO_CONTADOR_CICLOS, 4) < 1 << 31, "o rebase não aconteceu"
    assert set(intervalos(pru)) == {PERIODO}, intervalos(pru)


def test_taxa_acima_do_que_o_laco_alcanca_conta_amostras_atrasadas_e_nao_trava():
    pru = pru_laco(periodo=500)                               # 400 kS/s: o quadro leva ~600 ciclos
    pru.executar(max_transacoes=CONFIG_1CANAL + BUFFER + 6)
    # publicado no evento 4 depois da 1ª troca (amostra 13): todas atrasadas menos a 1ª, que sai na hora
    assert contador(pru, OFFSET_AMOSTRAS_ATRASADAS) == BUFFER + 4 - 1
    assert max(intervalos(pru)) < 700                         # sai o mais rápido que dá, sem esperas absurdas
    # o pior atraso, em ciclos, também é publicado: cresce até passar de 1 período, quando a grade recomeça
    assert 500 < contador(pru, OFFSET_ATRASO_MAXIMO) < 2 * 500


def test_amostra_atrasada_por_pouco_volta_para_a_grade():
    """Um atraso menor que 1 período (ex.: uma escrita na DDR que demorou) não desloca as amostras seguintes. Com o
    quadro de 1395 ciclos das esperas 200/100/100, perder 1000 ciclos num período de 2000 atrasa a amostra (com o
    padrão de 3/1/3, o quadro de 609 deixaria folga para absorvê-los)."""
    pru = pru_laco(buffer=1 << 20, atrasos=(200, 100, 100))
    pru.executar(max_transacoes=CONFIG_1CANAL + 3)
    pru.base_contador -= 1_000                                # a PRU "perdeu" 1000 ciclos (meio período)
    pru.executar(max_transacoes=CONFIG_1CANAL + 8)
    assert contador(pru, OFFSET_AMOSTRAS_ATRASADAS) == 0      # só é publicado na troca de buffer...
    assert pru.regs[6] == 1                                   # ...mas foi contada
    d = intervalos(pru)
    # a atrasada sai assim que a transação anterior acaba; a seguinte já cai no ponto da grade de antes
    assert d[2] < PERIODO - 500 and d[2] + d[3] == 2 * PERIODO - 1_000
    assert set(d[4:]) == {PERIODO}, d


def test_buffer_que_o_arm_nao_esvaziou_conta_como_sobrescrito():
    """Sem ninguém limpando buffer_N_ready (um ARM que parou), cada troca depois da 1ª reescreve dados não gravados."""
    pru = pru_laco()
    pru.executar(max_transacoes=CONFIG_1CANAL + 3 * BUFFER + 6)   # 3 trocas: 0->1 (o 1 nunca foi cheio), 1->0, 0->1
    assert contador(pru, OFFSET_BUFFERS_SOBRESCRITOS) == 2


def test_com_o_arm_esvaziando_os_buffers_nao_ha_sobrescrita():
    pru = pru_laco()
    for n in range(CONFIG_1CANAL + 1, CONFIG_1CANAL + 3 * BUFFER + 6):
        pru.executar(max_transacoes=n)
        for offset in (OFFSET_BUFFER_0_READY, OFFSET_BUFFER_1_READY):     # o ARM copiou e liberou
            pru.escrever_mem(ENDERECO_SHARED_RAM + offset, 0, 4)
    assert contador(pru, OFFSET_BUFFERS_SOBRESCRITOS) == 0 and contador(pru, OFFSET_AMOSTRAS_ATRASADAS) == 0


def test_preambulo_diferente_de_zero_e_contado():
    """O SDO fica em 0 nas 15 primeiras bordas (datasheet 8.4.1.1.4); um 1 ali é ruído na linha."""
    adc = ModeloADC(0x1234, ruido_no_quadro={CONFIG_1CANAL + 1, CONFIG_1CANAL + 3})    # 2ª e 4ª amostras
    pru = pru_laco(adc=adc)
    pru.executar(max_transacoes=CONFIG_1CANAL + BUFFER + 6)   # publicado no evento 4 depois da troca
    assert contador(pru, OFFSET_QUADROS_PREAMBULO_RUIM) == 2
    assert all(v == 0x1234 for _, v in pru.escritas_ddr[:4])  # o dado é gravado do mesmo jeito (só é contado)


def duracao_transacao(pru: PRU) -> int:
    """Ciclos com o CS baixo numa transação do laço principal."""
    return pru.instantes_cs_sobe[CONFIG_1CANAL + 1] - pru.instantes_cs[CONFIG_1CANAL + 1]


def test_atrasos_de_cs_padrao_sao_o_minimo_do_datasheet():
    """0 no campo = o padrão, 3/1/3 desde 21/10/2026 (30/10/30 ns): CS baixo de 565 + 2·(3+1) = 573 ciclos (574 até
    22/10/2026 com a palavra do modelo, 0x8000: o bit 1 esticava o SCLK em 1 ciclo)."""
    for atrasos in (None, (0, 0, 0), (3, 1, 3)):
        pru = pru_laco(atrasos=atrasos)
        pru.executar(max_transacoes=CONFIG_1CANAL + 3)
        assert duracao_transacao(pru) == 573, atrasos
        assert set(intervalos(pru)) == {PERIODO}


def test_atrasos_de_cs_antigos_mantem_a_transacao_validada_em_hardware():
    """200/100/100, o padrão até 21/10/2026: a transação tem a duração do firmware validado em bancada com a amostra
    0x0000 (1165 ciclos, 5,825 µs). Antes, cada bit 1 da amostra somava 1 ciclo; agora nenhum soma."""
    pru = pru_laco(atrasos=(200, 100, 100))
    pru.executar(max_transacoes=CONFIG_1CANAL + 3)
    assert duracao_transacao(pru) == 1165


def test_atrasos_de_cs_configuraveis_encurtam_a_transacao():
    pru = pru_laco(atrasos=(20, 10, 10))
    pru.executar(max_transacoes=CONFIG_1CANAL + 3)
    assert duracao_transacao(pru) == 1165 - 2 * (180 + 90)    # setup e hold ficam com o CS baixo (2 ciclos/iteração)
    assert set(intervalos(pru)) == {PERIODO}


# --------------------------------------------------------------------------------------
# Grade exata (22/10/2026): espera de precisão, folga publicada e rebase autocalibrado
# --------------------------------------------------------------------------------------
PERIODO_312K = 640              # 312,5 kS/s, a taxa padrão

# Hipóteses de latência da PRU de verdade: o LBBO lê o contador em algum ciclo dele, o zero do contador vale algum
# tempo depois do SBBO começar. A grade não pode depender de nenhuma delas. A última é a calibrada na placa (F12).
LATENCIAS = [
    Latencias(),
    Latencias(leitura=2, amostra_leitura=1, escrita=1, efeito_escrita=2),
    Latencias(leitura=3, amostra_leitura=3, escrita=2, efeito_escrita=0),
    Latencias(leitura=1, amostra_leitura=0, escrita=3, efeito_escrita=4),
    LATENCIAS_PRU_REAL,
]


def instantes_no_laco(pru: PRU) -> list[int]:
    return pru.instantes_cs[CONFIG_1CANAL:]


def saltar_para_perto_do_rebase(pru: PRU, faltam: int) -> None:
    """O contador e o alvo andam juntos, como no tempo real: o contador passa de 2^31 daqui a ``faltam`` ciclos."""
    salto = (1 << 31) - faltam - pru.ler_mem(ENDERECO_CONTADOR_CICLOS, 4)
    pru.base_contador -= salto
    pru.regs[17] = (pru.regs[17] + salto) & MASCARA32


@pytest.mark.parametrize("lat", LATENCIAS, ids=lambda lat: f"L{lat.leitura}a{lat.amostra_leitura}E{lat.escrita}e{lat.efeito_escrita}")
def test_grade_exata_com_latencias_de_memoria_troca_e_rebase(lat):
    """Toda descida do CS, um período depois da anterior, AO CICLO: na troca de buffer, nos eventos que a seguem e no
    rebase do contador -- este com a calibração medida pela própria PRU, qualquer que seja a latência."""
    pru = pru_laco(periodo=PERIODO_312K, latencias=lat)
    pru.executar(max_transacoes=CONFIG_1CANAL + 6)
    saltar_para_perto_do_rebase(pru, 3_000)                   # o rebase vem em ~5 amostras, no meio dos eventos
    pru.executar(max_transacoes=CONFIG_1CANAL + 3 * BUFFER)
    assert pru.ler_mem(ENDERECO_CONTADOR_CICLOS, 4) < 1 << 31, "o rebase não aconteceu"
    assert set(intervalos(pru)) == {PERIODO_312K}, intervalos(pru)
    assert contador(pru, OFFSET_AMOSTRAS_ATRASADAS) == 0
    assert contador(pru, OFFSET_CICLOS_REBASE) == 2 + lat.leitura + lat.escrita   # LBBO + SBBO, medidos pela PRU


@pytest.mark.parametrize("amostra", range(BUFFER + 1))
def test_rebase_em_qualquer_posicao_do_buffer_inclusive_na_troca(amostra):
    """O contador passa de 2^31 em cada uma das amostras em volta da troca: numa amostra com evento, o rebase fica para
    a seguinte (não soma o custo dos dois), e a grade não muda."""
    pru = pru_laco(periodo=PERIODO_312K, latencias=LATENCIAS_PRU_REAL)
    pru.executar(max_transacoes=CONFIG_1CANAL + BUFFER - 2)
    saltar_para_perto_do_rebase(pru, amostra * PERIODO_312K + 300)
    pru.executar(max_transacoes=CONFIG_1CANAL + 3 * BUFFER)
    assert pru.ler_mem(ENDERECO_CONTADOR_CICLOS, 4) < 1 << 31
    assert set(intervalos(pru)) == {PERIODO_312K}, intervalos(pru)
    assert contador(pru, OFFSET_AMOSTRAS_ATRASADAS) == 0


def test_rebase_com_a_constante_antiga_deslocaria_a_grade():
    """Controle do teste acima: com latências, o recuo fixo de antes (v + 2) erra a grade em alguns ciclos."""
    lat = Latencias(leitura=2, amostra_leitura=1, escrita=1, efeito_escrita=2)
    pru = pru_laco(buffer=1 << 20, periodo=PERIODO_312K, latencias=lat)
    pru.executar(max_transacoes=CONFIG_1CANAL + 3)
    pru.regs[29] = 1                                          # finge a calibração de antes (2 = recuo v + 2, com u = 1)
    saltar_para_perto_do_rebase(pru, 3_000)
    pru.executar(max_transacoes=CONFIG_1CANAL + 12)
    assert set(intervalos(pru)) != {PERIODO_312K}


def test_escrita_na_ddr_que_demora_nao_desloca_a_amostra():
    """Uma escrita na DDR esperando o barramento (o ARM copiando um buffer) come a folga, mas a espera fina a
    absorve: o CS desce no mesmo ciclo. Antes, ela só mudava qual volta da sondagem pegava o instante."""
    sorteio = random.Random(22102026)
    pru = pru_laco(periodo=PERIODO_312K, latencias=Latencias(ddr=lambda: sorteio.randint(0, 12)))
    pru.executar(max_transacoes=CONFIG_1CANAL + 40)
    assert set(intervalos(pru)) == {PERIODO_312K}
    assert contador(pru, OFFSET_AMOSTRAS_ATRASADAS) == 0 and contador(pru, OFFSET_FOLGA_MINIMA) > 0


def test_a_folga_publicada_e_a_margem_de_verdade():
    """Folga F a 640 ciclos: com o período F ciclos mais curto ainda não há amostra atrasada (folga 0); 1 ciclo a
    menos, há. É o que torna a folga do cabeçalho um teto medido, e não uma estimativa."""
    n = CONFIG_1CANAL + 3 * BUFFER + 6
    pru = pru_laco(periodo=PERIODO_312K)
    pru.executar(max_transacoes=n)
    folga = contador(pru, OFFSET_FOLGA_MINIMA)
    assert 0 < folga < 60
    no_limite = pru_laco(periodo=PERIODO_312K - folga)
    no_limite.executar(max_transacoes=n)
    assert contador(no_limite, OFFSET_AMOSTRAS_ATRASADAS) == 0 and contador(no_limite, OFFSET_FOLGA_MINIMA) == 0
    assert set(intervalos(no_limite)) == {PERIODO_312K - folga}
    alem = pru_laco(periodo=PERIODO_312K - folga - 1)
    alem.executar(max_transacoes=n)
    assert contador(alem, OFFSET_AMOSTRAS_ATRASADAS) > 0


# --------------------------------------------------------------------------------------
# Quadro de duração fixa e troca espalhada (22/10/2026, depois do T7f)
# --------------------------------------------------------------------------------------
PALAVRAS = [0x0000, 0x0001, 0x5555, 0x7FFF, 0x8000, 0xFFFF]


def folga_sem_troca(palavra: int, latencias: Latencias | None = None) -> int:
    pru = pru_laco(buffer=1 << 20, periodo=PERIODO_312K, adc=ModeloADC(palavra), latencias=latencias)
    pru.executar(max_transacoes=CONFIG_1CANAL + 6)
    return pru.regs[12]


@pytest.mark.parametrize("palavra", PALAVRAS, ids=hex)
def test_o_dado_lido_e_gravado_inteiro(palavra):
    """A leitura sem desvio (AND no bit 2 de r31, alinhada no 16º bit) devolve a palavra exata, inclusive os extremos."""
    pru = pru_laco(adc=ModeloADC(palavra))
    pru.executar(max_transacoes=CONFIG_1CANAL + 4)
    assert [v for _, v in pru.escritas_ddr[:3]] == [palavra] * 3


def test_o_quadro_dura_o_mesmo_qualquer_que_seja_o_dado():
    """Até 22/10/2026, um bit 1 executava o OR e esticava o SCLK em 1 ciclo: o quadro durava 605 + (bits 1 da amostra)
    ciclos na placa, e a fração de amostras atrasadas da varredura J do T7f seguiu, período a período, a fração de
    amostras com tantos bits 1. Agora a duração do CS baixo e a folga não dependem do dado."""
    duracoes, folgas = set(), set()
    for palavra in PALAVRAS:
        pru = pru_laco(adc=ModeloADC(palavra))
        pru.executar(max_transacoes=CONFIG_1CANAL + 3)
        duracoes.add(duracao_transacao(pru))
        folgas.add(folga_sem_troca(palavra))
    assert duracoes == {573} and len(folgas) == 1, (duracoes, folgas)


def test_nenhuma_amostra_faz_mais_de_um_acesso_a_ram_compartilhada():
    """A troca de buffer fazia 5 acessos de uma vez (~20 ciclos na placa); agora a troca não faz nenhum, e cada uma
    das 7 amostras seguintes faz 1 (o 6º e o 7º publicam as divergências do SPI rápido)."""
    pru = pru_laco(periodo=PERIODO_312K)
    pru.executar(max_transacoes=CONFIG_1CANAL + 3 * BUFFER + 8)
    instantes = instantes_no_laco(pru)
    por_intervalo = [sum(a <= c < b for c in pru.acessos_compartilhada) for a, b in zip(instantes, instantes[1:])]
    assert max(por_intervalo) == 1 and sum(por_intervalo) == 3 * 7, por_intervalo


def test_eventos_da_troca_em_ordem_buffer_pronto_primeiro():
    """O ARM espera o buffer_N_ready: ele é o 1º evento (amostra 1 do buffer novo); active_buffer, a conferência de
    sobrescrita, os contadores e a folga vêm nas 4 amostras seguintes."""
    pru = pru_laco(periodo=PERIODO_312K, adc=ModeloADC(0x1234, ruido_no_quadro={CONFIG_1CANAL + 2}))
    pronto = ENDERECO_SHARED_RAM + OFFSET_BUFFER_0_READY
    vistos = []
    for k in range(BUFFER, BUFFER + 7):                       # k amostras completas (o trabalho da k-ésima ainda não)
        pru.executar(max_transacoes=CONFIG_1CANAL + k + 1)
        vistos.append((pru.ler_mem(pronto, 4), contador(pru, 4), contador(pru, OFFSET_QUADROS_PREAMBULO_RUIM),
                       contador(pru, OFFSET_FOLGA_MINIMA)))
    # vistos[i]: BUFFER + 1 + i amostras completas; o trabalho depois da amostra BUFFER + j (o evento j) já rodou se j <= i
    assert [v[0] for v in vistos] == [0, 1, 1, 1, 1, 1, 1]   # buffer_0_ready: no evento 1
    assert [v[1] for v in vistos] == [0, 0, 1, 1, 1, 1, 1]   # active_buffer = 1: no evento 2
    assert [v[2] for v in vistos] == [0, 0, 0, 0, 1, 1, 1]   # contadores: no evento 4
    assert vistos[4][3] == PERIODO_312K and vistos[5][3] < PERIODO_312K     # folga: no evento 5


@pytest.mark.parametrize("buffer", [8, 12, 37])
def test_o_tamanho_do_buffer_vem_do_arm(buffer):
    """[Bloco configurável, 05/12/2026] O buffer enche com as ``amostras_por_buffer`` que o ARM pediu: o 0 fica pronto
    no evento 1 depois da amostra ``buffer``, com as amostras na DDR, e o 1 depois de mais ``buffer``."""
    pru = pru_laco(buffer=buffer, periodo=PERIODO_312K, adc=ModeloADC(0x1234))
    pronto_0, pronto_1 = (ENDERECO_SHARED_RAM + o for o in (OFFSET_BUFFER_0_READY, OFFSET_BUFFER_1_READY))
    pru.executar(max_transacoes=CONFIG_1CANAL + buffer + 1)        # a amostra buffer + 1 (o evento 1) ainda não rodou
    assert pru.ler_mem(pronto_0, 4) == 0
    pru.executar(max_transacoes=CONFIG_1CANAL + buffer + 2)
    assert pru.ler_mem(pronto_0, 4) == 1 and pru.ler_mem(pronto_1, 4) == 0
    assert all(pru.ler_mem(0x9F000000 + 2 * i, 2) == 0x1234 for i in range(buffer))
    pru.executar(max_transacoes=CONFIG_1CANAL + 2 * buffer + 2)
    assert pru.ler_mem(pronto_1, 4) == 1


def test_sem_o_tamanho_pedido_o_buffer_e_o_maximo():
    """O ``amostras_por_buffer`` em 0 (um ARM que não o escreve) dá o tamanho fixo de antes, SAMPLES_PER_BUFFER."""
    mem = memoria_configurada(0b10, 0, periodo_ticks=PERIODO_312K)
    pru = PRU(ASM, mem, ModeloADC(0x1234))
    pru.executar(max_transacoes=CONFIG_1CANAL + 20)
    assert pru.regs[4] == 1 << 20 and pru.ler_mem(ENDERECO_SHARED_RAM + OFFSET_BUFFER_0_READY, 4) == 0


def executar_com_arm(pru: PRU, trocas: int = 3) -> PRU:
    """Roda ``trocas`` trocas de buffer (e os eventos) com um ARM que esvazia cada buffer logo que ele fica pronto."""
    for n in range(CONFIG_1CANAL + 1, CONFIG_1CANAL + trocas * BUFFER + 9):
        pru.executar(max_transacoes=n)
        for offset in (OFFSET_BUFFER_0_READY, OFFSET_BUFFER_1_READY):
            pru.escrever_mem(ENDERECO_SHARED_RAM + offset, 0, 4)
    return pru


def test_latencias_da_placa_preveem_a_folga_do_firmware_novo():
    """[F12] Com as latências calibradas no firmware anterior (LATENCIAS_PRU_REAL), o simulador prevê para este, a
    312,5 kS/s: 40 ciclos de folga numa amostra comum, qualquer que seja o dado (eram 20 a 35, conforme os bits 1), e
    pelo menos 29 com a troca de buffer e os 7 eventos (eram 3 a 13). Teto com período constante: 200 MHz / 611 =
    ~327 kS/s."""
    assert {folga_sem_troca(p, LATENCIAS_PRU_REAL) for p in PALAVRAS} == {40}
    pru = executar_com_arm(pru_laco(periodo=PERIODO_312K, adc=ModeloADC(0x7FFF), latencias=LATENCIAS_PRU_REAL))
    assert pru.regs[12] == 29
    teto = executar_com_arm(pru_laco(periodo=PERIODO_312K - 29, adc=ModeloADC(0x7FFF), latencias=LATENCIAS_PRU_REAL))
    assert teto.regs[6] == 0 and set(intervalos(teto)) == {PERIODO_312K - 29}


def tempos_cs_alto(pru: PRU) -> list[int]:
    sobe = pru.instantes_cs_sobe[CONFIG_1CANAL:]
    desce = pru.instantes_cs[CONFIG_1CANAL + 1:]
    return [d - s for s, d in zip(sobe, desce)]


def test_cs_alto_minimo_garantido_pelo_caminho_mesmo_com_amostras_atrasadas():
    """A espera de CS alto não roda com o padrão (3 iterações): mesmo a 400 kS/s (toda amostra atrasada, sem espera),
    o CS fica alto >= 19 ciclos (95 ns; o datasheet pede 30 ns), o que até 9 iterações pediriam. Acima disso, vale."""
    pru = pru_laco(periodo=500)
    pru.executar(max_transacoes=CONFIG_1CANAL + 3 * BUFFER + 6)
    assert min(tempos_cs_alto(pru)) >= 2 * 9 + 1
    longo = pru_laco(periodo=500, atrasos=(3, 1, 50))
    longo.executar(max_transacoes=CONFIG_1CANAL + 3 * BUFFER + 6)
    assert min(tempos_cs_alto(longo)) >= 2 * 50 + 1


def test_versao_do_protocolo_e_publicada_antes_da_primeira_amostra():
    pru = pru_laco()
    pru.executar(max_transacoes=CONFIG_1CANAL + 1)
    assert contador(pru, OFFSET_VERSAO_PROTOCOLO) == 6 and contador(pru, OFFSET_CICLOS_REBASE) == 2


def test_auto_rst_sai_do_mesmo_corpo_da_configuracao_e_libera_a_imem():
    """O AUTO_RST era uma cópia inteira da transação (624 instruções); agora é o estágio 9 do laço de configuração.
    (Com o quadro do SPI rápido, ~450 instruções a mais.)"""
    pru = PRU(ASM, memoria_configurada(0b1))
    assert pru.total_instrucoes < 1850
    texto = ASM.read_text(encoding="utf-8")
    assert texto.count("LDI r7, 0xA000") == 1 and "0xA000" not in texto.replace("LDI r7, 0xA000", "").split("cfg_auto_rst")[0]


# --------------------------------------------------------------------------------------
# SPI rápido (22/10/2026): bits de 13 ciclos, cada bit de dado lido em 3 instantes
# --------------------------------------------------------------------------------------
MODO_PADRAO, MODO_RAPIDO_A, MODO_RAPIDO_B, MODO_RAPIDO_C = 0, 1, 2, 3
PERIODO_400K = 500
# O caminho de volta do SDO, em ciclos de 5 ns, como o simulador o conta (ver ModeloADC): a fase A lê 11 ciclos depois
# da borda que lançou o bit, a B, 14 (a mesma latência do modo padrão) e a C, 17; a borda seguinte vem 13 depois.
# Um caminho de 9 (~50 ns) deixa as três certas.
ATRASO_SDO = 9


def pru_rapido(modo: int = MODO_RAPIDO_B, palavra: int = 0xABCD, atraso: int = ATRASO_SDO, **kw) -> PRU:
    return pru_laco(adc=ModeloADC(palavra, atraso_ciclos=atraso), modo_spi=modo, **kw)


@pytest.mark.parametrize("modo", [MODO_RAPIDO_A, MODO_RAPIDO_B, MODO_RAPIDO_C])
@pytest.mark.parametrize("palavra", PALAVRAS, ids=hex)
def test_spi_rapido_le_a_palavra_certa_nas_tres_fases(modo, palavra):
    pru = pru_rapido(modo, palavra)
    pru.executar(max_transacoes=CONFIG_1CANAL + 4)
    assert [v for _, v in pru.escritas_ddr[:3]] == [palavra] * 3
    assert pru.regs[0] == 0 and pru.regs[3] == 0                # nenhuma divergência entre as fases


def test_spi_rapido_tem_bits_de_13_ciclos_e_cs_baixo_mais_curto():
    """~15,4 MHz no SCLK (65 ns por bit) e o CS baixo de 430 ciclos (eram 573); o modo padrão continua igual."""
    pru = pru_rapido()
    pru.executar(max_transacoes=CONFIG_1CANAL + 3)
    bordas = pru._bordas_quadro
    assert len(bordas) == 32 and {b - a for a, b in zip(bordas, bordas[1:])} == {13}
    assert duracao_transacao(pru) == 430
    padrao = pru_laco()
    padrao.executar(max_transacoes=CONFIG_1CANAL + 3)
    assert duracao_transacao(padrao) == 573


def test_spi_rapido_mantem_a_grade_a_400_ks_com_as_latencias_da_placa():
    """A 400 kS/s exatos (500 ticks), com trocas de buffer, os eventos e as latências calibradas: todo intervalo é o
    período, nenhuma amostra atrasada, e sobram ~22 ciclos (teto com período constante ~418 kS/s)."""
    pru = executar_com_arm(pru_rapido(periodo=PERIODO_400K, latencias=LATENCIAS_PRU_REAL))
    assert set(intervalos(pru)) == {PERIODO_400K}
    assert pru.regs[6] == 0 and pru.regs[12] == 22
    padrao = executar_com_arm(pru_laco(periodo=PERIODO_400K, latencias=LATENCIAS_PRU_REAL))
    assert padrao.regs[6] > 0                                   # o SPI padrão não chega a 400 kS/s


def test_divergencias_medem_a_margem_do_sdo_sem_osciloscopio():
    """O caminho de volta do SDO decide qual fase acerta: longo demais, a A lê o bit anterior; curto demais, a C (e,
    mais curto ainda, a B) lê o seguinte. A fase gravada é a pedida, e as divergências contam os quadros."""
    longo = pru_rapido(MODO_RAPIDO_B, 0xABCD, atraso=13)        # ~65 ns: a A (11) ainda não vê o bit
    longo.executar(max_transacoes=CONFIG_1CANAL + 6)
    assert [v for _, v in longo.escritas_ddr[:4]] == [0xABCD] * 4
    assert longo.regs[0] >= 4 and longo.regs[3] == 0
    curto = pru_rapido(MODO_RAPIDO_B, 0xABCD, atraso=4)         # ~20 ns: a C (13 + 4) já vê o bit seguinte
    curto.executar(max_transacoes=CONFIG_1CANAL + 6)
    assert [v for _, v in curto.escritas_ddr[:4]] == [0xABCD] * 4
    assert curto.regs[0] == 0 and curto.regs[3] >= 4
    errado = pru_rapido(MODO_RAPIDO_C, 0xABCD, atraso=4)        # gravando a C nesse caso: o dado sai deslocado
    errado.executar(max_transacoes=CONFIG_1CANAL + 4)
    assert errado.escritas_ddr[0][1] != 0xABCD and errado.regs[3] > 0


def test_divergencias_sao_publicadas_depois_da_troca():
    pru = pru_rapido(MODO_RAPIDO_B, 0xABCD, atraso=13, periodo=PERIODO_312K)
    pru.executar(max_transacoes=CONFIG_1CANAL + BUFFER + 8)     # a troca e os 7 eventos
    assert contador(pru, OFFSET_DIVERGENCIAS_FASE_A) >= BUFFER and contador(pru, OFFSET_DIVERGENCIAS_FASE_C) == 0


def test_spi_rapido_o_quadro_nao_depende_do_dado_nem_da_fase():
    """Como no modo padrão desde o quadro fixo: a mesma folga com qualquer palavra; e as 3 fases, a mesma duração de
    CS baixo (só o caminho depois da subida do CS muda com a fase, e não com o dado)."""
    folgas = set()
    for palavra in PALAVRAS:
        pru = pru_rapido(MODO_RAPIDO_B, palavra, buffer=1 << 20, periodo=PERIODO_312K)
        pru.executar(max_transacoes=CONFIG_1CANAL + 6)
        folgas.add(pru.regs[12])
    assert len(folgas) == 1
    duracoes = set()
    for modo in (MODO_RAPIDO_A, MODO_RAPIDO_B, MODO_RAPIDO_C):
        pru = pru_rapido(modo)
        pru.executar(max_transacoes=CONFIG_1CANAL + 3)
        duracoes.add(duracao_transacao(pru))
    assert duracoes == {430}


def test_spi_rapido_conta_o_preambulo_com_ruido():
    adc = ModeloADC(0x1234, ruido_no_quadro={CONFIG_1CANAL + 1}, atraso_ciclos=ATRASO_SDO)
    pru = pru_laco(adc=adc, modo_spi=MODO_RAPIDO_B)
    pru.executar(max_transacoes=CONFIG_1CANAL + BUFFER + 6)
    assert contador(pru, OFFSET_QUADROS_PREAMBULO_RUIM) == 1
    assert all(v == 0x1234 for _, v in pru.escritas_ddr[:4])


def test_modo_padrao_com_o_caminho_do_sdo_da_placa_le_certo():
    """O modo padrão lê 14 ciclos depois da borda que lançou o bit, e a seguinte vem 16 depois: com o caminho de
    ~50 a 70 ns da placa (10 a 14 ciclos), certo, como em toda captura desde 19/10."""
    for atraso in (0, 10, 14):
        pru = pru_laco(adc=ModeloADC(0xABCD, atraso_ciclos=atraso))
        pru.executar(max_transacoes=CONFIG_1CANAL + 3)
        assert pru.escritas_ddr[0][1] == 0xABCD, atraso



# --------------------------------------------------------------------------------------
# [11/11/2026] A 1ª amostra espera o ADC acomodar depois da configuração (o transitório de troca de faixa)
# --------------------------------------------------------------------------------------
CICLO_S = 5e-9


@pytest.mark.parametrize("periodo", [PERIODO_400K, PERIODO, 40000])
@pytest.mark.parametrize("mascara", [0b10, 0b11111111])
def test_a_primeira_amostra_espera_o_adc_acomodar_depois_da_troca_de_faixa(periodo, mascara):
    """Trocar a faixa de um canal dá um degrau na saída do PGA do ADS8688, e o filtro do canal leva ~80 µs para
    acomodar (medido em 19/10/2026: por isso a análise pula DURACAO_TRANSITORIO_FAIXA_S = 200 µs do começo). A 1ª
    amostra tem de sair pelo menos 5 vezes esse tempo (1 ms) depois da última escrita de faixa, em qualquer taxa.
    Antes de 11/11/2026 ela saía ~1 transação e 1 período depois: 17 µs a 400 kS/s."""
    mem = memoria_configurada(mascara, 0, periodo_ticks=periodo)
    mem[ENDERECO_SHARED_RAM + OFFSET_MODO_SPI] = MODO_RAPIDO_B
    pru = PRU(ASM, mem)
    canais = bin(mascara).count("1")
    configuracao_ = 3 + canais + 1                     # 02h, 03h, AUTO_SEQ_EN, um RANGE_SEL por canal e o AUTO_RST
    pru.executar(max_transacoes=configuracao_ + 3)
    assert pru.transacoes[configuracao_ - 1].palavra16 == CMD_AUTO_RST
    fim_da_ultima_faixa = pru.instantes_cs_sobe[configuracao_ - 2]
    primeira_amostra = pru.instantes_cs[configuracao_]
    assert (primeira_amostra - fim_da_ultima_faixa) * CICLO_S >= 5 * DURACAO_TRANSITORIO_FAIXA_S
    # ... e a grade começa certa depois dela: um período entre a 1ª amostra e as seguintes.
    assert {b - a for a, b in zip(pru.instantes_cs[configuracao_:], pru.instantes_cs[configuracao_ + 1:])} == {periodo}


def test_o_atalho_do_simulador_nas_esperas_nao_muda_nenhum_instante():
    """O simulador adianta os laços de espera (SUB/QBNE) de uma vez. Passo a passo, sem o atalho, todo CS desce e
    sobe nos mesmos ciclos e a memória fica igual."""
    def rodar(atalho: bool) -> PRU:
        mem = memoria_configurada(0b101, nibbles(c0=2, c2=1), periodo_ticks=PERIODO)
        for k, valor in enumerate((20, 10, 12)):          # esperas de CS que também passam pelos laços
            mem[ENDERECO_SHARED_RAM + OFFSET_ATRASO_CS_SETUP + 4 * k] = valor
        pru = PRU(ASM, mem, atalho_nas_esperas=atalho)
        pru.executar(max_transacoes=6 + 8)
        return pru
    com, sem = rodar(True), rodar(False)
    assert com.instantes_cs == sem.instantes_cs and com.instantes_cs_sobe == sem.instantes_cs_sobe
    assert com.ciclo == sem.ciclo and com.memoria == sem.memoria and com.regs == sem.regs
