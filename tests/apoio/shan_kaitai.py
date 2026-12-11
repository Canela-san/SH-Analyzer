# sha256 do docs/shan.ksy: b0384d1e8b65cd77d3b2bfab2f937729b517ae030e097856a410c9ad50b397b6
# This is a generated file! Please edit source .ksy file and use kaitai-struct-compiler to rebuild
# type: ignore

import kaitaistruct
from kaitaistruct import KaitaiStruct, KaitaiStream, BytesIO


if getattr(kaitaistruct, 'API_VERSION', (0, 9)) < (0, 11):
    raise Exception("Incompatible Kaitai Struct Python API: 0.11 or later is required, but you have %s" % (kaitaistruct.__version__))

class Shan(KaitaiStruct):
    """A captura da placa do SH-Analyzer: o cabeçalho e as amostras de 16 bits, com os canais intercalados. As regras que o
    Kaitai não diz (o CRC, a taxa e a conversão para volts) estão em docs/shan-format.md.
    
    .. seealso::
       Source - https://github.com/Canela-san/SH-Analyzer/blob/main/docs/shan-format.md
    """
    def __init__(self, _io, _parent=None, _root=None):
        super(Shan, self).__init__(_io)
        self._parent = _parent
        self._root = _root or self
        self._read()

    def _read(self):
        _on = self.versao_do_leiaute
        if _on == 1:
            pass
            self._raw_cabecalho = self._io.read_bytes(self.tamanho_cabecalho)
            _io__raw_cabecalho = KaitaiStream(BytesIO(self._raw_cabecalho))
            self.cabecalho = Shan.CabecalhoV1(_io__raw_cabecalho, self, self._root)
        elif _on == 2:
            pass
            self._raw_cabecalho = self._io.read_bytes(self.tamanho_cabecalho)
            _io__raw_cabecalho = KaitaiStream(BytesIO(self._raw_cabecalho))
            self.cabecalho = Shan.CabecalhoV2(_io__raw_cabecalho, self, self._root)
        elif _on == 3:
            pass
            self._raw_cabecalho = self._io.read_bytes(self.tamanho_cabecalho)
            _io__raw_cabecalho = KaitaiStream(BytesIO(self._raw_cabecalho))
            self.cabecalho = Shan.CabecalhoV3(_io__raw_cabecalho, self, self._root)
        elif _on == 4:
            pass
            self._raw_cabecalho = self._io.read_bytes(self.tamanho_cabecalho)
            _io__raw_cabecalho = KaitaiStream(BytesIO(self._raw_cabecalho))
            self.cabecalho = Shan.CabecalhoV4(_io__raw_cabecalho, self, self._root)
        elif _on == 5:
            pass
            self._raw_cabecalho = self._io.read_bytes(self.tamanho_cabecalho)
            _io__raw_cabecalho = KaitaiStream(BytesIO(self._raw_cabecalho))
            self.cabecalho = Shan.CabecalhoV5(_io__raw_cabecalho, self, self._root)
        elif _on == 6:
            pass
            self._raw_cabecalho = self._io.read_bytes(self.tamanho_cabecalho)
            _io__raw_cabecalho = KaitaiStream(BytesIO(self._raw_cabecalho))
            self.cabecalho = Shan.CabecalhoV6(_io__raw_cabecalho, self, self._root)
        elif _on == 7:
            pass
            self._raw_cabecalho = self._io.read_bytes(self.tamanho_cabecalho)
            _io__raw_cabecalho = KaitaiStream(BytesIO(self._raw_cabecalho))
            self.cabecalho = Shan.CabecalhoV7(_io__raw_cabecalho, self, self._root)
        elif _on == 8:
            pass
            self._raw_cabecalho = self._io.read_bytes(self.tamanho_cabecalho)
            _io__raw_cabecalho = KaitaiStream(BytesIO(self._raw_cabecalho))
            self.cabecalho = Shan.CabecalhoV8(_io__raw_cabecalho, self, self._root)
        else:
            pass
            self.cabecalho = self._io.read_bytes(self.tamanho_cabecalho)
        self.amostras = []
        i = 0
        while not self._io.is_eof():
            self.amostras.append(self._io.read_u2le())
            i += 1



    def _fetch_instances(self):
        pass
        _on = self.versao_do_leiaute
        if _on == 1:
            pass
            self.cabecalho._fetch_instances()
        elif _on == 2:
            pass
            self.cabecalho._fetch_instances()
        elif _on == 3:
            pass
            self.cabecalho._fetch_instances()
        elif _on == 4:
            pass
            self.cabecalho._fetch_instances()
        elif _on == 5:
            pass
            self.cabecalho._fetch_instances()
        elif _on == 6:
            pass
            self.cabecalho._fetch_instances()
        elif _on == 7:
            pass
            self.cabecalho._fetch_instances()
        elif _on == 8:
            pass
            self.cabecalho._fetch_instances()
        else:
            pass
        for i in range(len(self.amostras)):
            pass

        _ = self.extensao
        if hasattr(self, '_m_extensao'):
            pass
            self._m_extensao._fetch_instances()

        _ = self.tamanho_cabecalho
        if hasattr(self, '_m_tamanho_cabecalho'):
            pass

        _ = self.versao
        if hasattr(self, '_m_versao'):
            pass


    class CabecalhoV1(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            super(Shan.CabecalhoV1, self).__init__(_io)
            self._parent = _parent
            self._root = _root
            self._read()

        def _read(self):
            self.magic = self._io.read_bytes(4)
            if not self.magic == b"\x53\x48\x41\x4E":
                raise kaitaistruct.ValidationNotEqualError(b"\x53\x48\x41\x4E", self.magic, self._io, u"/types/cabecalho_v1/seq/0")
            self.versao_cabecalho = self._io.read_u4le()
            self.tamanho_cabecalho = self._io.read_u4le()
            self.timestamp_unix = self._io.read_u8le()
            self.frequencia_hz = self._io.read_u4le()
            self.auto_seq_mask = self._io.read_u4le()
            self.num_canais = self._io.read_u4le()
            self.lista_canais = []
            for i in range(8):
                self.lista_canais.append(self._io.read_u1())

            self.samples_per_buffer = self._io.read_u4le()
            self.bytes_por_amostra = self._io.read_u4le()
            self.pru_clock_hz = self._io.read_u4le()
            self.sample_period_ticks = self._io.read_u4le()
            self.primeira_amostra_descartada = self._io.read_u4le()
            self.duracao_pedida_segundos = self._io.read_f8le()
            self.blocos_gravados = self._io.read_u8le()
            self.total_amostras_gravadas = self._io.read_u8le()
            self.titulo = (KaitaiStream.bytes_terminate(self._io.read_bytes(64), 0, False)).decode(u"UTF-8")
            self.descricao = (KaitaiStream.bytes_terminate(self._io.read_bytes(256), 0, False)).decode(u"UTF-8")
            self.header_crc32 = self._io.read_u4le()


        def _fetch_instances(self):
            pass
            for i in range(len(self.lista_canais)):
                pass



    class CabecalhoV2(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            super(Shan.CabecalhoV2, self).__init__(_io)
            self._parent = _parent
            self._root = _root
            self._read()

        def _read(self):
            self.magic = self._io.read_bytes(4)
            if not self.magic == b"\x53\x48\x41\x4E":
                raise kaitaistruct.ValidationNotEqualError(b"\x53\x48\x41\x4E", self.magic, self._io, u"/types/cabecalho_v2/seq/0")
            self.versao_cabecalho = self._io.read_u4le()
            self.tamanho_cabecalho = self._io.read_u4le()
            self.timestamp_unix = self._io.read_u8le()
            self.frequencia_hz = self._io.read_u4le()
            self.auto_seq_mask = self._io.read_u4le()
            self.num_canais = self._io.read_u4le()
            self.lista_canais = []
            for i in range(8):
                self.lista_canais.append(self._io.read_u1())

            self.samples_per_buffer = self._io.read_u4le()
            self.bytes_por_amostra = self._io.read_u4le()
            self.pru_clock_hz = self._io.read_u4le()
            self.sample_period_ticks = self._io.read_u4le()
            self.primeira_amostra_descartada = self._io.read_u4le()
            self.duracao_pedida_segundos = self._io.read_f8le()
            self.blocos_gravados = self._io.read_u8le()
            self.total_amostras_gravadas = self._io.read_u8le()
            self.titulo = (KaitaiStream.bytes_terminate(self._io.read_bytes(64), 0, False)).decode(u"UTF-8")
            self.descricao = (KaitaiStream.bytes_terminate(self._io.read_bytes(256), 0, False)).decode(u"UTF-8")
            self.grandeza_por_canal = []
            for i in range(8):
                self.grandeza_por_canal.append(self._io.read_u1())

            self.sonda_id_por_canal = []
            for i in range(8):
                self.sonda_id_por_canal.append((KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8"))

            self.header_crc32 = self._io.read_u4le()


        def _fetch_instances(self):
            pass
            for i in range(len(self.lista_canais)):
                pass

            for i in range(len(self.grandeza_por_canal)):
                pass

            for i in range(len(self.sonda_id_por_canal)):
                pass



    class CabecalhoV3(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            super(Shan.CabecalhoV3, self).__init__(_io)
            self._parent = _parent
            self._root = _root
            self._read()

        def _read(self):
            self.magic = self._io.read_bytes(4)
            if not self.magic == b"\x53\x48\x41\x4E":
                raise kaitaistruct.ValidationNotEqualError(b"\x53\x48\x41\x4E", self.magic, self._io, u"/types/cabecalho_v3/seq/0")
            self.versao_cabecalho = self._io.read_u4le()
            self.tamanho_cabecalho = self._io.read_u4le()
            self.timestamp_unix = self._io.read_u8le()
            self.frequencia_hz = self._io.read_u4le()
            self.auto_seq_mask = self._io.read_u4le()
            self.num_canais = self._io.read_u4le()
            self.lista_canais = []
            for i in range(8):
                self.lista_canais.append(self._io.read_u1())

            self.samples_per_buffer = self._io.read_u4le()
            self.bytes_por_amostra = self._io.read_u4le()
            self.pru_clock_hz = self._io.read_u4le()
            self.sample_period_ticks = self._io.read_u4le()
            self.primeira_amostra_descartada = self._io.read_u4le()
            self.duracao_pedida_segundos = self._io.read_f8le()
            self.blocos_gravados = self._io.read_u8le()
            self.total_amostras_gravadas = self._io.read_u8le()
            self.titulo = (KaitaiStream.bytes_terminate(self._io.read_bytes(64), 0, False)).decode(u"UTF-8")
            self.descricao = (KaitaiStream.bytes_terminate(self._io.read_bytes(256), 0, False)).decode(u"UTF-8")
            self.grandeza_por_canal = []
            for i in range(8):
                self.grandeza_por_canal.append(self._io.read_u1())

            self.sonda_id_por_canal = []
            for i in range(8):
                self.sonda_id_por_canal.append((KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8"))

            self.faixa_adc_por_canal = []
            for i in range(8):
                self.faixa_adc_por_canal.append(self._io.read_u1())

            self.header_crc32 = self._io.read_u4le()


        def _fetch_instances(self):
            pass
            for i in range(len(self.lista_canais)):
                pass

            for i in range(len(self.grandeza_por_canal)):
                pass

            for i in range(len(self.sonda_id_por_canal)):
                pass

            for i in range(len(self.faixa_adc_por_canal)):
                pass



    class CabecalhoV4(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            super(Shan.CabecalhoV4, self).__init__(_io)
            self._parent = _parent
            self._root = _root
            self._read()

        def _read(self):
            self.magic = self._io.read_bytes(4)
            if not self.magic == b"\x53\x48\x41\x4E":
                raise kaitaistruct.ValidationNotEqualError(b"\x53\x48\x41\x4E", self.magic, self._io, u"/types/cabecalho_v4/seq/0")
            self.versao_cabecalho = self._io.read_u4le()
            self.tamanho_cabecalho = self._io.read_u4le()
            self.timestamp_unix = self._io.read_u8le()
            self.frequencia_hz = self._io.read_u4le()
            self.auto_seq_mask = self._io.read_u4le()
            self.num_canais = self._io.read_u4le()
            self.lista_canais = []
            for i in range(8):
                self.lista_canais.append(self._io.read_u1())

            self.samples_per_buffer = self._io.read_u4le()
            self.bytes_por_amostra = self._io.read_u4le()
            self.pru_clock_hz = self._io.read_u4le()
            self.sample_period_ticks = self._io.read_u4le()
            self.primeira_amostra_descartada = self._io.read_u4le()
            self.duracao_pedida_segundos = self._io.read_f8le()
            self.blocos_gravados = self._io.read_u8le()
            self.total_amostras_gravadas = self._io.read_u8le()
            self.titulo = (KaitaiStream.bytes_terminate(self._io.read_bytes(64), 0, False)).decode(u"UTF-8")
            self.descricao = (KaitaiStream.bytes_terminate(self._io.read_bytes(256), 0, False)).decode(u"UTF-8")
            self.grandeza_por_canal = []
            for i in range(8):
                self.grandeza_por_canal.append(self._io.read_u1())

            self.sonda_id_por_canal = []
            for i in range(8):
                self.sonda_id_por_canal.append((KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8"))

            self.faixa_adc_por_canal = []
            for i in range(8):
                self.faixa_adc_por_canal.append(self._io.read_u1())

            self.amostras_atrasadas = self._io.read_u4le()
            self.buffers_sobrescritos = self._io.read_u4le()
            self.quadros_preambulo_ruim = self._io.read_u4le()
            self.atraso_cs_iteracoes = []
            for i in range(3):
                self.atraso_cs_iteracoes.append(self._io.read_u4le())

            self.header_crc32 = self._io.read_u4le()


        def _fetch_instances(self):
            pass
            for i in range(len(self.lista_canais)):
                pass

            for i in range(len(self.grandeza_por_canal)):
                pass

            for i in range(len(self.sonda_id_por_canal)):
                pass

            for i in range(len(self.faixa_adc_por_canal)):
                pass

            for i in range(len(self.atraso_cs_iteracoes)):
                pass



    class CabecalhoV5(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            super(Shan.CabecalhoV5, self).__init__(_io)
            self._parent = _parent
            self._root = _root
            self._read()

        def _read(self):
            self.magic = self._io.read_bytes(4)
            if not self.magic == b"\x53\x48\x41\x4E":
                raise kaitaistruct.ValidationNotEqualError(b"\x53\x48\x41\x4E", self.magic, self._io, u"/types/cabecalho_v5/seq/0")
            self.versao_cabecalho = self._io.read_u4le()
            self.tamanho_cabecalho = self._io.read_u4le()
            self.timestamp_unix = self._io.read_u8le()
            self.frequencia_hz = self._io.read_u4le()
            self.auto_seq_mask = self._io.read_u4le()
            self.num_canais = self._io.read_u4le()
            self.lista_canais = []
            for i in range(8):
                self.lista_canais.append(self._io.read_u1())

            self.samples_per_buffer = self._io.read_u4le()
            self.bytes_por_amostra = self._io.read_u4le()
            self.pru_clock_hz = self._io.read_u4le()
            self.sample_period_ticks = self._io.read_u4le()
            self.primeira_amostra_descartada = self._io.read_u4le()
            self.duracao_pedida_segundos = self._io.read_f8le()
            self.blocos_gravados = self._io.read_u8le()
            self.total_amostras_gravadas = self._io.read_u8le()
            self.titulo = (KaitaiStream.bytes_terminate(self._io.read_bytes(64), 0, False)).decode(u"UTF-8")
            self.descricao = (KaitaiStream.bytes_terminate(self._io.read_bytes(256), 0, False)).decode(u"UTF-8")
            self.grandeza_por_canal = []
            for i in range(8):
                self.grandeza_por_canal.append(self._io.read_u1())

            self.sonda_id_por_canal = []
            for i in range(8):
                self.sonda_id_por_canal.append((KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8"))

            self.faixa_adc_por_canal = []
            for i in range(8):
                self.faixa_adc_por_canal.append(self._io.read_u1())

            self.amostras_atrasadas = self._io.read_u4le()
            self.buffers_sobrescritos = self._io.read_u4le()
            self.quadros_preambulo_ruim = self._io.read_u4le()
            self.atraso_cs_iteracoes = []
            for i in range(3):
                self.atraso_cs_iteracoes.append(self._io.read_u4le())

            self.versao_firmware = (KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8")
            self.taxa_medida_hz = self._io.read_f8le()
            self.buffers_ping_pong = self._io.read_u4le()
            self.header_crc32 = self._io.read_u4le()


        def _fetch_instances(self):
            pass
            for i in range(len(self.lista_canais)):
                pass

            for i in range(len(self.grandeza_por_canal)):
                pass

            for i in range(len(self.sonda_id_por_canal)):
                pass

            for i in range(len(self.faixa_adc_por_canal)):
                pass

            for i in range(len(self.atraso_cs_iteracoes)):
                pass



    class CabecalhoV6(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            super(Shan.CabecalhoV6, self).__init__(_io)
            self._parent = _parent
            self._root = _root
            self._read()

        def _read(self):
            self.magic = self._io.read_bytes(4)
            if not self.magic == b"\x53\x48\x41\x4E":
                raise kaitaistruct.ValidationNotEqualError(b"\x53\x48\x41\x4E", self.magic, self._io, u"/types/cabecalho_v6/seq/0")
            self.versao_cabecalho = self._io.read_u4le()
            self.tamanho_cabecalho = self._io.read_u4le()
            self.timestamp_unix = self._io.read_u8le()
            self.frequencia_hz = self._io.read_u4le()
            self.auto_seq_mask = self._io.read_u4le()
            self.num_canais = self._io.read_u4le()
            self.lista_canais = []
            for i in range(8):
                self.lista_canais.append(self._io.read_u1())

            self.samples_per_buffer = self._io.read_u4le()
            self.bytes_por_amostra = self._io.read_u4le()
            self.pru_clock_hz = self._io.read_u4le()
            self.sample_period_ticks = self._io.read_u4le()
            self.primeira_amostra_descartada = self._io.read_u4le()
            self.duracao_pedida_segundos = self._io.read_f8le()
            self.blocos_gravados = self._io.read_u8le()
            self.total_amostras_gravadas = self._io.read_u8le()
            self.titulo = (KaitaiStream.bytes_terminate(self._io.read_bytes(64), 0, False)).decode(u"UTF-8")
            self.descricao = (KaitaiStream.bytes_terminate(self._io.read_bytes(256), 0, False)).decode(u"UTF-8")
            self.grandeza_por_canal = []
            for i in range(8):
                self.grandeza_por_canal.append(self._io.read_u1())

            self.sonda_id_por_canal = []
            for i in range(8):
                self.sonda_id_por_canal.append((KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8"))

            self.faixa_adc_por_canal = []
            for i in range(8):
                self.faixa_adc_por_canal.append(self._io.read_u1())

            self.amostras_atrasadas = self._io.read_u4le()
            self.buffers_sobrescritos = self._io.read_u4le()
            self.quadros_preambulo_ruim = self._io.read_u4le()
            self.atraso_cs_iteracoes = []
            for i in range(3):
                self.atraso_cs_iteracoes.append(self._io.read_u4le())

            self.versao_firmware = (KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8")
            self.taxa_medida_hz = self._io.read_f8le()
            self.buffers_ping_pong = self._io.read_u4le()
            self.folga_minima_ciclos = self._io.read_u4le()
            self.atraso_maximo_ciclos = self._io.read_u4le()
            self.ciclos_rebase = self._io.read_u4le()
            self.versao_protocolo_pru = self._io.read_u4le()
            self.header_crc32 = self._io.read_u4le()


        def _fetch_instances(self):
            pass
            for i in range(len(self.lista_canais)):
                pass

            for i in range(len(self.grandeza_por_canal)):
                pass

            for i in range(len(self.sonda_id_por_canal)):
                pass

            for i in range(len(self.faixa_adc_por_canal)):
                pass

            for i in range(len(self.atraso_cs_iteracoes)):
                pass



    class CabecalhoV7(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            super(Shan.CabecalhoV7, self).__init__(_io)
            self._parent = _parent
            self._root = _root
            self._read()

        def _read(self):
            self.magic = self._io.read_bytes(4)
            if not self.magic == b"\x53\x48\x41\x4E":
                raise kaitaistruct.ValidationNotEqualError(b"\x53\x48\x41\x4E", self.magic, self._io, u"/types/cabecalho_v7/seq/0")
            self.versao_cabecalho = self._io.read_u4le()
            self.tamanho_cabecalho = self._io.read_u4le()
            self.timestamp_unix = self._io.read_u8le()
            self.frequencia_hz = self._io.read_u4le()
            self.auto_seq_mask = self._io.read_u4le()
            self.num_canais = self._io.read_u4le()
            self.lista_canais = []
            for i in range(8):
                self.lista_canais.append(self._io.read_u1())

            self.samples_per_buffer = self._io.read_u4le()
            self.bytes_por_amostra = self._io.read_u4le()
            self.pru_clock_hz = self._io.read_u4le()
            self.sample_period_ticks = self._io.read_u4le()
            self.primeira_amostra_descartada = self._io.read_u4le()
            self.duracao_pedida_segundos = self._io.read_f8le()
            self.blocos_gravados = self._io.read_u8le()
            self.total_amostras_gravadas = self._io.read_u8le()
            self.titulo = (KaitaiStream.bytes_terminate(self._io.read_bytes(64), 0, False)).decode(u"UTF-8")
            self.descricao = (KaitaiStream.bytes_terminate(self._io.read_bytes(256), 0, False)).decode(u"UTF-8")
            self.grandeza_por_canal = []
            for i in range(8):
                self.grandeza_por_canal.append(self._io.read_u1())

            self.sonda_id_por_canal = []
            for i in range(8):
                self.sonda_id_por_canal.append((KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8"))

            self.faixa_adc_por_canal = []
            for i in range(8):
                self.faixa_adc_por_canal.append(self._io.read_u1())

            self.amostras_atrasadas = self._io.read_u4le()
            self.buffers_sobrescritos = self._io.read_u4le()
            self.quadros_preambulo_ruim = self._io.read_u4le()
            self.atraso_cs_iteracoes = []
            for i in range(3):
                self.atraso_cs_iteracoes.append(self._io.read_u4le())

            self.versao_firmware = (KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8")
            self.taxa_medida_hz = self._io.read_f8le()
            self.buffers_ping_pong = self._io.read_u4le()
            self.folga_minima_ciclos = self._io.read_u4le()
            self.atraso_maximo_ciclos = self._io.read_u4le()
            self.ciclos_rebase = self._io.read_u4le()
            self.versao_protocolo_pru = self._io.read_u4le()
            self.modo_spi = self._io.read_u4le()
            self.divergencias_fase_a = self._io.read_u4le()
            self.divergencias_fase_c = self._io.read_u4le()
            self.header_crc32 = self._io.read_u4le()


        def _fetch_instances(self):
            pass
            for i in range(len(self.lista_canais)):
                pass

            for i in range(len(self.grandeza_por_canal)):
                pass

            for i in range(len(self.sonda_id_por_canal)):
                pass

            for i in range(len(self.faixa_adc_por_canal)):
                pass

            for i in range(len(self.atraso_cs_iteracoes)):
                pass



    class CabecalhoV8(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            super(Shan.CabecalhoV8, self).__init__(_io)
            self._parent = _parent
            self._root = _root
            self._read()

        def _read(self):
            self.magic = self._io.read_bytes(4)
            if not self.magic == b"\x53\x48\x41\x4E":
                raise kaitaistruct.ValidationNotEqualError(b"\x53\x48\x41\x4E", self.magic, self._io, u"/types/cabecalho_v8/seq/0")
            self.versao_cabecalho = self._io.read_u4le()
            self.tamanho_cabecalho = self._io.read_u4le()
            self.timestamp_unix = self._io.read_u8le()
            self.frequencia_hz = self._io.read_u4le()
            self.auto_seq_mask = self._io.read_u4le()
            self.num_canais = self._io.read_u4le()
            self.lista_canais = []
            for i in range(8):
                self.lista_canais.append(self._io.read_u1())

            self.samples_per_buffer = self._io.read_u4le()
            self.bytes_por_amostra = self._io.read_u4le()
            self.pru_clock_hz = self._io.read_u4le()
            self.sample_period_ticks = self._io.read_u4le()
            self.primeira_amostra_descartada = self._io.read_u4le()
            self.duracao_pedida_segundos = self._io.read_f8le()
            self.blocos_gravados = self._io.read_u8le()
            self.total_amostras_gravadas = self._io.read_u8le()
            self.descricao = (KaitaiStream.bytes_terminate(self._io.read_bytes(272), 0, False)).decode(u"UTF-8")
            self.kernel = (KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8")
            self.timestamp_ns = self._io.read_u4le()
            self.relogio_sincronizado = self._io.read_u4le()
            self.uptime_s = self._io.read_u4le()
            self.carga_1min_milesimos = self._io.read_u4le()
            self.grandeza_por_canal = []
            for i in range(8):
                self.grandeza_por_canal.append(self._io.read_u1())

            self.sonda_id_por_canal = []
            for i in range(8):
                self.sonda_id_por_canal.append((KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8"))

            self.faixa_adc_por_canal = []
            for i in range(8):
                self.faixa_adc_por_canal.append(self._io.read_u1())

            self.amostras_atrasadas = self._io.read_u4le()
            self.buffers_sobrescritos = self._io.read_u4le()
            self.quadros_preambulo_ruim = self._io.read_u4le()
            self.atraso_cs_iteracoes = []
            for i in range(3):
                self.atraso_cs_iteracoes.append(self._io.read_u4le())

            self.versao_firmware = (KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8")
            self.taxa_medida_hz = self._io.read_f8le()
            self.buffers_ping_pong = self._io.read_u4le()
            self.folga_minima_ciclos = self._io.read_u4le()
            self.atraso_maximo_ciclos = self._io.read_u4le()
            self.ciclos_rebase = self._io.read_u4le()
            self.versao_protocolo_pru = self._io.read_u4le()
            self.modo_spi = self._io.read_u4le()
            self.divergencias_fase_a = self._io.read_u4le()
            self.divergencias_fase_c = self._io.read_u4le()
            self.titulo = (KaitaiStream.bytes_terminate(self._io.read_bytes(128), 0, False)).decode(u"UTF-8")
            self.sistema_operacional = (KaitaiStream.bytes_terminate(self._io.read_bytes(64), 0, False)).decode(u"UTF-8")
            self.placa = (KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8")
            self.disco_saida_total_kib = self._io.read_u4le()
            self.disco_saida_livre_kib = self._io.read_u4le()
            self.disco_saida_livre_fim_kib = self._io.read_u4le()
            self.disco_programa_total_kib = self._io.read_u4le()
            self.disco_programa_livre_kib = self._io.read_u4le()
            self.memoria_disponivel_kib = self._io.read_u4le()
            self.header_crc32 = self._io.read_u4le()


        def _fetch_instances(self):
            pass
            for i in range(len(self.lista_canais)):
                pass

            for i in range(len(self.grandeza_por_canal)):
                pass

            for i in range(len(self.sonda_id_por_canal)):
                pass

            for i in range(len(self.faixa_adc_por_canal)):
                pass

            for i in range(len(self.atraso_cs_iteracoes)):
                pass



    class ExtensaoV9(KaitaiStruct):
        def __init__(self, _io, _parent=None, _root=None):
            super(Shan.ExtensaoV9, self).__init__(_io)
            self._parent = _parent
            self._root = _root
            self._read()

        def _read(self):
            self.crc32_amostras = self._io.read_u4le()
            self.timestamp_fim_unix = self._io.read_u8le()
            self.timestamp_fim_ns = self._io.read_u4le()
            self.pior_bloco_ms = self._io.read_u4le()
            self.duracao_monotonica_s = self._io.read_f8le()
            self.id_captura = self._io.read_bytes(16)
            self.hostname = (KaitaiStream.bytes_terminate(self._io.read_bytes(32), 0, False)).decode(u"UTF-8")
            self.linha_de_comando = (KaitaiStream.bytes_terminate(self._io.read_bytes(512), 0, False)).decode(u"UTF-8")
            self.ganho_por_canal = []
            for i in range(8):
                self.ganho_por_canal.append(self._io.read_f8le())

            self.codigo_minimo = []
            for i in range(8):
                self.codigo_minimo.append(self._io.read_u2le())

            self.codigo_maximo = []
            for i in range(8):
                self.codigo_maximo.append(self._io.read_u2le())

            self.amostras_saturadas = []
            for i in range(8):
                self.amostras_saturadas.append(self._io.read_u8le())

            self.media_codigos = []
            for i in range(8):
                self.media_codigos.append(self._io.read_f8le())

            self.desvio_codigos = []
            for i in range(8):
                self.desvio_codigos.append(self._io.read_f8le())

            self.fim_pelo_computador = self._io.read_u4le()


        def _fetch_instances(self):
            pass
            for i in range(len(self.ganho_por_canal)):
                pass

            for i in range(len(self.codigo_minimo)):
                pass

            for i in range(len(self.codigo_maximo)):
                pass

            for i in range(len(self.amostras_saturadas)):
                pass

            for i in range(len(self.media_codigos)):
                pass

            for i in range(len(self.desvio_codigos)):
                pass



    @property
    def extensao(self):
        if hasattr(self, '_m_extensao'):
            return self._m_extensao

        if self.versao >= 9:
            pass
            _pos = self._io.pos()
            self._io.seek(1024)
            self._m_extensao = Shan.ExtensaoV9(self._io, self, self._root)
            self._io.seek(_pos)

        return getattr(self, '_m_extensao', None)

    @property
    def tamanho_cabecalho(self):
        if hasattr(self, '_m_tamanho_cabecalho'):
            return self._m_tamanho_cabecalho

        _pos = self._io.pos()
        self._io.seek(8)
        self._m_tamanho_cabecalho = self._io.read_u4le()
        self._io.seek(_pos)
        return getattr(self, '_m_tamanho_cabecalho', None)

    @property
    def versao(self):
        if hasattr(self, '_m_versao'):
            return self._m_versao

        _pos = self._io.pos()
        self._io.seek(4)
        self._m_versao = self._io.read_u4le()
        self._io.seek(_pos)
        return getattr(self, '_m_versao', None)

    @property
    def versao_do_leiaute(self):
        """A versão 9 mantém os campos da 8 e acrescenta a extensão."""
        if hasattr(self, '_m_versao_do_leiaute'):
            return self._m_versao_do_leiaute

        self._m_versao_do_leiaute = (8 if self.versao > 8 else self.versao)
        return getattr(self, '_m_versao_do_leiaute', None)


