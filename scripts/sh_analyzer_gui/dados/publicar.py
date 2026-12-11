"""A pasta para publicar os dados do projeto (CIE-11), sem Qt: o que um repositório (o Zenodo, o REDU da Unicamp) e quem baixa
precisam, pelos princípios FAIR. Dentro dela:

* ``dados/``: cada captura do projeto em HDF5 (``api.exportar_captura_hdf5``: as amostras brutas, o cabeçalho, a calibração e os
  perfis das sondas), relida e conferida contra o CRC que a placa gravou;
* ``analise.shproj``: o projeto (as vistas, as transformações, as figuras), que reabre no SH-Analyzer com as capturas da pasta;
  ``imagens/``, as fotos que as figuras usam;
* ``proveniencia.json``: a cadeia de cada traço, por extenso, para quem não tem o aplicativo;
* ``ro-crate-metadata.json`` (RO-Crate 1.1) e ``datacite.json`` (DataCite 4): os mesmos metadados, para máquinas;
* ``README.md``, ``CITATION.cff`` e ``SHA256SUMS.txt``.

**Nada diz onde os arquivos estavam** neste computador: os caminhos viram nomes. O cabeçalho das capturas vai inteiro (o título, a
descrição, a placa e a linha de comando), e o README diz isso.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import supraharmonicos.api as api

from .notas import nome_de_arquivo
from .projeto import FonteSalva, ProjetoSalvo, salvar

REPOSITORIO = "https://github.com/Canela-san/SH-Analyzer"
CONTEXTO_DO_RO_CRATE = "https://w3id.org/ro/crate/1.1"
ENDERECO_DO_REPOSITORIO = {"zenodo": "https://zenodo.org"}
LICENCAS = {
    "CC-BY-4.0": ("Creative Commons Attribution 4.0 International", "https://creativecommons.org/licenses/by/4.0/"),
    "CC-BY-SA-4.0": (
        "Creative Commons Attribution Share Alike 4.0 International",
        "https://creativecommons.org/licenses/by-sa/4.0/",
    ),
    "CC-BY-NC-4.0": (
        "Creative Commons Attribution Non Commercial 4.0 International",
        "https://creativecommons.org/licenses/by-nc/4.0/",
    ),
    "CC0-1.0": ("Creative Commons Zero v1.0 Universal", "https://creativecommons.org/publicdomain/zero/1.0/"),
}
TIPO_DO_ARQUIVO = {
    ".h5": "application/x-hdf5",
    ".json": "application/json",
    ".shproj": "application/json",
    ".md": "text/markdown",
    ".cff": "application/yaml",
    ".txt": "text/plain",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
}


class PublicacaoInvalida(api.ErroSHAN, ValueError):
    """Falta um metadado, ou a pasta não serve (a razão vai na mensagem)."""


def orcid_valido(orcid: str) -> bool:
    """A forma ``0000-0002-1825-0097``, com o dígito de controle (ISO 7064, MOD 11-2)."""
    if not re.fullmatch(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", orcid):
        return False
    total = 0
    for c in orcid.replace("-", "")[:-1]:
        total = (total + int(c)) * 2
    return "0123456789X"[(12 - total % 11) % 11] == orcid[-1]


@dataclass(frozen=True)
class Autor:
    nome: str
    sobrenome: str
    orcid: str = ""
    afiliacao: str = ""

    @property
    def por_extenso(self) -> str:
        return f"{self.nome} {self.sobrenome}".strip()

    @property
    def id(self) -> str:
        return f"https://orcid.org/{self.orcid}" if self.orcid else f"#{nome_de_arquivo(self.por_extenso)}"


@dataclass(frozen=True)
class MetadadosDaPublicacao:
    titulo: str
    descricao: str
    autores: tuple[Autor, ...]
    licenca: str = "CC-BY-4.0"
    palavras: tuple[str, ...] = ()
    idioma: str = "pt"
    financiador: str = ""
    processo: str = ""  # o número do auxílio
    doi: str = ""  # o reservado no repositório, se já houver
    repositorio: str = "Zenodo"
    versao: str = "1.0.0"

    def validar(self) -> None:
        faltam = [
            nome
            for nome, valor in (("o título", self.titulo), ("a descrição", self.descricao), ("um autor", self.autores))
            if not (valor.strip() if isinstance(valor, str) else valor)
        ]
        if faltam:
            raise PublicacaoInvalida(f"falta {' e '.join(faltam)}.")
        for a in self.autores:
            if not a.nome.strip() or not a.sobrenome.strip():
                raise PublicacaoInvalida("cada autor precisa do nome e do sobrenome.")
            if a.orcid and not orcid_valido(a.orcid):
                raise PublicacaoInvalida(f"o ORCID de {a.por_extenso} não confere: {a.orcid} (0000-0000-0000-0000).")
        if self.licenca not in LICENCAS:
            raise PublicacaoInvalida(f"licença desconhecida: {self.licenca} (use {', '.join(LICENCAS)}).")
        if self.doi and not re.fullmatch(r"10\.\d{4,9}/\S+", self.doi):
            raise PublicacaoInvalida(f"o DOI não tem a forma 10.xxxx/nome: {self.doi}")
        if self.idioma not in TEXTOS:
            raise PublicacaoInvalida(f"idioma desconhecido: {self.idioma}")

    def citacao(self, ano: int) -> str:
        autores = "; ".join(f"{a.sobrenome}, {a.nome}" for a in self.autores)
        fim = f" https://doi.org/{self.doi}" if self.doi else ""
        return f"{autores} ({ano}). {self.titulo}. {self.repositorio}.{fim}"


@dataclass(frozen=True)
class CapturaParaPublicar:
    """Uma fonte do projeto: o id dela, a captura aberta e o nome do arquivo na pasta (sem a extensão)."""

    id: str
    captura: api.Captura
    nome: str


@dataclass
class _Arquivo:
    caminho: str  # na pasta, com /
    descricao: str
    tamanho: int = 0
    sha256: str = ""
    captura: api.Captura | None = None
    confere: bool | None = None


@dataclass(frozen=True)
class PastaPronta:
    pasta: Path
    capturas: int
    bytes: int
    nao_conferem: tuple[str, ...] = field(default=())


def nomes_dos_arquivos(capturas: Sequence[tuple[str, api.Captura]]) -> list[CapturaParaPublicar]:
    """Cada captura com um nome de arquivo só dela."""
    usados: set[str] = set()
    saida = []
    for id_, captura in capturas:
        base = nome = nome_de_arquivo(captura.caminho.stem)
        k = 2
        while nome in usados:
            nome, k = f"{base}-{k}", k + 1
        usados.add(nome)
        saida.append(CapturaParaPublicar(id_, captura, nome))
    return saida


def preparar(
    destino: Path,
    metadados: MetadadosDaPublicacao,
    capturas: Sequence[CapturaParaPublicar],
    projeto: ProjetoSalvo,
    *,
    aplicativo: str,
    agora: datetime | None = None,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> PastaPronta:
    """Monta a pasta ``destino`` (nova ou vazia). Montada ao lado e renomeada no fim: ou sai inteira, ou não sai."""
    metadados.validar()
    if not capturas:
        raise PublicacaoInvalida("o projeto não tem capturas para publicar.")
    destino = Path(destino)
    if destino.exists() and (not destino.is_dir() or any(destino.iterdir())):
        raise PublicacaoInvalida(f"a pasta '{destino.name}' não está vazia.")
    agora = agora or datetime.now(UTC).astimezone()
    parcial = destino.with_name(destino.name + ".parcial")
    if parcial.exists():
        shutil.rmtree(parcial)
    (parcial / "dados").mkdir(parents=True)
    try:
        arquivos = _os_dados(parcial, capturas, aplicativo, progresso, cancelado)
        arquivos += _o_projeto(parcial, capturas, projeto)
        textos = TEXTOS[metadados.idioma]
        proveniencia = _proveniencia(capturas, projeto, aplicativo, agora)
        _escrever_json(parcial / "proveniencia.json", proveniencia)
        arquivos.append(_Arquivo("proveniencia.json", textos["proveniencia"]))
        (parcial / "CITATION.cff").write_text(_citation_cff(metadados, agora), encoding="utf-8")
        arquivos.append(_Arquivo("CITATION.cff", textos["citacao"]))
        _escrever_json(parcial / "datacite.json", datacite(metadados, arquivos, agora))
        arquivos.append(_Arquivo("datacite.json", textos["datacite"]))
        (parcial / "README.md").write_text(_readme(metadados, arquivos, agora), encoding="utf-8")
        arquivos.append(_Arquivo("README.md", textos["readme"]))
        for a in arquivos:
            if not a.sha256:
                a.tamanho, a.sha256 = _medir(parcial / a.caminho)
        somas = "".join(f"{a.sha256}  {a.caminho}\n" for a in sorted(arquivos, key=lambda a: a.caminho))
        (parcial / "SHA256SUMS.txt").write_text(somas, encoding="utf-8")
        arquivos.append(_Arquivo("SHA256SUMS.txt", textos["somas"], len(somas.encode())))
        _escrever_json(parcial / "ro-crate-metadata.json", ro_crate(metadados, arquivos, aplicativo, agora))
        if destino.exists():
            destino.rmdir()  # vazia
        parcial.replace(destino)
    except BaseException:
        shutil.rmtree(parcial, ignore_errors=True)
        raise
    if progresso is not None:
        progresso(1.0)
    total = sum(f.stat().st_size for f in destino.rglob("*") if f.is_file())
    return PastaPronta(destino, len(capturas), total, tuple(a.caminho for a in arquivos if a.confere is False))


def _os_dados(pasta: Path, capturas, aplicativo: str, progresso, cancelado) -> list[_Arquivo]:
    pesos = [max(1, c.captura.amostras.nbytes) for c in capturas]
    saida, feito = [], 0
    for c, peso in zip(capturas, pesos, strict=True):
        caminho = pasta / "dados" / f"{c.nome}.h5"

        def parte(f: float, feito=feito, peso=peso) -> None:
            if progresso is not None:
                progresso(0.98 * (feito + f * peso) / sum(pesos))

        confere = api.exportar_captura_hdf5(
            c.captura, caminho, versao_codigo=aplicativo, progresso=parte, cancelado=cancelado
        )
        tamanho, soma = _medir(caminho)
        cab = c.captura.cabecalho
        descricao = (cab.titulo or cab.descricao) if cab is not None else ""
        saida.append(_Arquivo(f"dados/{caminho.name}", descricao or c.nome, tamanho, soma, c.captura, confere))
        feito += peso
    return saida


def _o_projeto(pasta: Path, capturas: Sequence[CapturaParaPublicar], projeto: ProjetoSalvo) -> list[_Arquivo]:
    """O projeto com as capturas da pasta (sem o que só serve neste computador) e as imagens das figuras."""
    nomes = {c.id: f"dados/{c.nome}.h5" for c in capturas}
    fontes = tuple(
        FonteSalva(
            id=f.id,
            caminho=nomes[f.id],
            caminho_absoluto=nomes[f.id],
            tamanho=(pasta / nomes[f.id]).stat().st_size,
            formato=f.formato,
            sem_cabecalho=f.sem_cabecalho,
            trechos_ruins=f.trechos_ruins,
        )
        for f in projeto.fontes
        if f.id in nomes
    )
    imagens: dict[str, str] = {}
    for painel in (p for figura in projeto.figuras for p in figura.paineis if p.imagem):
        origem = Path(painel.imagem)
        if painel.imagem not in imagens and origem.is_file():
            nome = f"{len(imagens) + 1:02d}-{nome_de_arquivo(origem.stem)}{origem.suffix.lower()}"
            (pasta / "imagens").mkdir(exist_ok=True)
            shutil.copyfile(origem, pasta / "imagens" / nome)
            imagens[painel.imagem] = f"imagens/{nome}"
    figuras = tuple(
        replace(
            f,
            paineis=tuple(
                replace(p, imagem=imagens.get(p.imagem, Path(p.imagem).name)) if p.imagem else p for p in f.paineis
            ),
        )
        for f in projeto.figuras
    )
    grade = {k: v for k, v in projeto.layout.items() if k == "grade"}
    salvar(
        replace(projeto, fontes=fontes, figuras=figuras, layout=grade, modelos_de_captura=()), pasta / "analise.shproj"
    )
    return [
        _Arquivo("analise.shproj", "SH-Analyzer"),
        *(_Arquivo(nome, Path(nome).stem) for nome in imagens.values()),
    ]


def _proveniencia(capturas, projeto: ProjetoSalvo, aplicativo: str, agora: datetime) -> dict:
    """A cadeia de cada captura e de cada traço, por extenso."""
    por_id = {c.id: c for c in capturas}

    def traco(t) -> dict[str, Any]:
        r = t.receita
        c = por_id.get(r.fonte)
        return {
            "nome": r.nome,
            "arquivo": f"dados/{c.nome}.h5" if c is not None else None,
            "canal": r.canal,
            "cadeia": r.cadeia.resumo(),
            "ganho": r.ganho,
            "offset": r.offset,
            "deslocamento_s": r.deslocamento_s,
            "unidade": r.unidade,
        }

    return {
        "formato": "sh-analyzer-publicacao",
        "versao": 1,
        "aplicativo": {"nome": "SH-Analyzer", "versao": aplicativo, "url": REPOSITORIO},
        "feito_em": agora.isoformat(timespec="seconds"),
        "capturas": [
            {"arquivo": f"dados/{c.nome}.h5", "origem": c.captura.caminho.name, **_sem_vazios(_da_captura(c.captura))}
            for c in capturas
        ],
        "vistas": [
            {"vista": v.nome, "tipo": v.tipo, "tracos": [traco(t) for t in v.tracos], "opcoes": dict(v.opcoes)}
            for v in projeto.vistas
        ],
    }


def _da_captura(captura: api.Captura) -> dict[str, Any]:
    cab = captura.cabecalho
    return {
        "inicio_utc": cab.timestamp_iso_utc if cab is not None else None,
        "duracao_s": captura.canais[0].duracao_s,
        "taxa_por_canal_hz": captura.canais[0].taxa_hz,
        "canais": [
            _sem_vazios(
                {
                    "numero": c.numero,
                    "nome": c.nome,
                    "grandeza": c.nome_grandeza,
                    "unidade": c.unidade,
                    "faixa_v": c.faixa_v,
                    "ganho": c.ganho,
                    "offset_v": c.offset_v,
                    "sonda": c.sonda_id,
                }
            )
            for c in captura.canais
        ],
        "firmware": cab.versao_firmware if cab is not None else None,
        "crc32_amostras": cab.crc32_amostras if cab is not None else None,
        "importado_de": captura.hdf5.importado_de if captura.hdf5 is not None else None,
        "edicoes": list(captura.edicoes),
    }


def _sem_vazios(d: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v not in (None, "", [], ())}


# ------------------------------------------------------------------ os metadados


def _periodo(arquivos: Sequence[_Arquivo]) -> tuple[datetime, datetime] | None:
    """Do começo da primeira captura ao fim da última (UTC), das que têm o relógio da placa."""
    trechos = []
    for a in arquivos:
        cab = a.captura.cabecalho if a.captura is not None else None
        if a.captura is None or cab is None or not cab.timestamp_iso_utc:
            continue
        try:
            inicio = datetime.fromisoformat(cab.timestamp_iso_utc).timestamp()
        except ValueError:
            continue
        trechos.append((inicio, inicio + a.captura.canais[0].duracao_s))
    if not trechos:
        return None
    de, ate = min(t[0] for t in trechos), max(t[1] for t in trechos)
    return datetime.fromtimestamp(de, UTC), datetime.fromtimestamp(ate, UTC)


def _instante(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def datacite(m: MetadadosDaPublicacao, arquivos: Sequence[_Arquivo], agora: datetime) -> dict:
    """O registro no esquema DataCite 4, em JSON (o da API REST). Sem o DOI, que o repositório dá na publicação."""
    nome, url = LICENCAS[m.licenca]
    periodo = _periodo(arquivos)
    dados: dict[str, Any] = {
        "schemaVersion": "http://datacite.org/schema/kernel-4",
        "types": {"resourceTypeGeneral": "Dataset", "resourceType": "Dataset"},
        "creators": [
            _sem_vazios(
                {
                    "name": f"{a.sobrenome}, {a.nome}",
                    "nameType": "Personal",
                    "givenName": a.nome,
                    "familyName": a.sobrenome,
                    "nameIdentifiers": [
                        {"nameIdentifier": a.id, "nameIdentifierScheme": "ORCID", "schemeUri": "https://orcid.org"}
                    ]
                    if a.orcid
                    else [],
                    "affiliation": [{"name": a.afiliacao}] if a.afiliacao else [],
                }
            )
            for a in m.autores
        ],
        "titles": [{"title": m.titulo, "lang": m.idioma}],
        "publisher": {"name": m.repositorio},
        "publicationYear": str(agora.year),
        "language": m.idioma,
        "version": m.versao,
        "descriptions": [{"description": m.descricao, "descriptionType": "Abstract", "lang": m.idioma}],
        "dates": [
            {"date": f"{agora:%Y-%m-%d}", "dateType": "Created"},
            *(
                [{"date": f"{_instante(periodo[0])}/{_instante(periodo[1])}", "dateType": "Collected"}]
                if periodo is not None
                else []
            ),
        ],
        "subjects": [{"subject": p, "lang": m.idioma} for p in m.palavras],
        "rightsList": [
            {
                "rights": nome,
                "rightsUri": url,
                "rightsIdentifier": m.licenca,
                "rightsIdentifierScheme": "SPDX",
                "schemeUri": "https://spdx.org/licenses/",
            }
        ],
        "formats": ["application/x-hdf5", "application/json"],
        "relatedIdentifiers": [
            {"relatedIdentifier": REPOSITORIO, "relatedIdentifierType": "URL", "relationType": "IsCompiledBy"}
        ],
        "fundingReferences": [_sem_vazios({"funderName": m.financiador, "awardNumber": m.processo})]
        if m.financiador
        else [],
    }
    if m.doi:
        dados |= {"doi": m.doi, "prefix": m.doi.split("/")[0], "suffix": m.doi.split("/", 1)[1]}
    return _sem_vazios(dados)


def ro_crate(m: MetadadosDaPublicacao, arquivos: Sequence[_Arquivo], aplicativo: str, agora: datetime) -> dict:
    """O ``ro-crate-metadata.json`` (RO-Crate 1.1): a pasta, cada arquivo, os autores, a licença e as ações que fizeram os
    dados (a aquisição de cada captura, com a placa e o firmware, e a preparação desta pasta)."""
    textos = TEXTOS[m.idioma]
    nome_da_licenca, licenca = LICENCAS[m.licenca]
    periodo = _periodo(arquivos)
    entidades: dict[str, dict[str, Any]] = {}

    def por(id_: str, tipo: str | list[str], **campos) -> dict[str, str]:
        entidades[id_] = {"@id": id_, "@type": tipo, **_sem_vazios(campos)}
        return {"@id": id_}

    autores = []
    for a in m.autores:
        onde = por(f"#{nome_de_arquivo(a.afiliacao)}", "Organization", name=a.afiliacao) if a.afiliacao else None
        autores.append(
            por(a.id, "Person", name=a.por_extenso, givenName=a.nome, familyName=a.sobrenome, affiliation=onde)
        )
    programa = por(
        "#sh-analyzer", "SoftwareApplication", name="SH-Analyzer", version=aplicativo or "?", url=REPOSITORIO
    )
    partes, canais = [], {}
    for a in arquivos:
        partes.append(
            por(
                a.caminho,
                "File",
                name=Path(a.caminho).name,
                description=a.descricao,
                contentSize=str(a.tamanho),
                encodingFormat=TIPO_DO_ARQUIVO.get(Path(a.caminho).suffix.lower(), "application/octet-stream"),
            )
        )
        if a.captura is None:
            continue
        medidas = []
        for c in a.captura.canais:
            chave = f"#{nome_de_arquivo(f'{c.nome_grandeza} {c.unidade}')}"
            canais[chave] = por(
                chave, "PropertyValue", name=c.nome_grandeza, unitText=c.unidade, propertyID=c.nome_grandeza
            )
            if canais[chave] not in medidas:
                medidas.append(canais[chave])
        entidades[a.caminho]["variableMeasured"] = medidas
        cab = a.captura.cabecalho
        if cab is None or not cab.timestamp_iso_utc:
            continue
        um = _periodo([a])
        placa = por("#placa", "IndividualProduct", name="BeagleBone Black (PRU) + ADS8688", description=textos["placa"])
        firmware = por(
            f"#ler-adc-{nome_de_arquivo(cab.versao_firmware or 'sem versao')}",
            "SoftwareApplication",
            name="ler_adc",
            version=cab.versao_firmware or "?",
            url=REPOSITORIO,
        )
        por(
            f"#aquisicao-{nome_de_arquivo(Path(a.caminho).stem)}",
            "CreateAction",
            name=textos["aquisicao"].format(a.captura.caminho.name),
            instrument=[placa, firmware],
            startTime=_instante(um[0]) if um is not None else None,
            endTime=_instante(um[1]) if um is not None else None,
            result={"@id": a.caminho},
        )
    financiamento = None
    if m.financiador:
        agencia = por(f"#{nome_de_arquivo(m.financiador)}", "Organization", name=m.financiador)
        financiamento = por(
            f"#auxilio-{nome_de_arquivo(m.processo or m.financiador)}",
            "Grant",
            name=f"{m.financiador} {m.processo}".strip(),
            identifier=m.processo,
            funder=agencia,
        )
        financiamento = (agencia, financiamento)
    por(
        "#preparacao",
        "CreateAction",
        name=textos["preparacao"],
        agent=autores[0],
        instrument=programa,
        endTime=agora.isoformat(timespec="seconds"),
        result=[dict(p) for p in partes],
    )
    por(licenca, "CreativeWork", name=nome_da_licenca, identifier=m.licenca, description=textos["licenca"])
    por(
        f"#{nome_de_arquivo(m.repositorio)}",
        "Organization",
        name=m.repositorio,
        url=ENDERECO_DO_REPOSITORIO.get(m.repositorio.strip().lower()),
    )
    raiz = {
        "@id": "./",
        "@type": "Dataset",
        **_sem_vazios(
            {
                "name": m.titulo,
                "description": m.descricao,
                "datePublished": f"{agora:%Y-%m-%d}",
                "version": m.versao,
                "identifier": f"https://doi.org/{m.doi}" if m.doi else None,
                "keywords": ", ".join(m.palavras),
                "inLanguage": m.idioma,
                "license": {"@id": licenca},
                "author": autores,
                "publisher": {"@id": f"#{nome_de_arquivo(m.repositorio)}"},
                "funder": financiamento[0] if financiamento is not None else None,
                "funding": financiamento[1] if financiamento is not None else None,
                "temporalCoverage": f"{_instante(periodo[0])}/{_instante(periodo[1])}" if periodo is not None else None,
                "variableMeasured": list(canais.values()),
                "citation": m.citacao(agora.year),
                "hasPart": partes,
                "mentions": [{"@id": k} for k, e in entidades.items() if e["@type"] == "CreateAction"],
            }
        ),
    }
    descritor = {
        "@id": "ro-crate-metadata.json",
        "@type": "CreativeWork",
        "conformsTo": {"@id": CONTEXTO_DO_RO_CRATE},
        "about": {"@id": "./"},
    }
    grafo = [
        {k: v[0] if isinstance(v, list) and len(v) == 1 else v for k, v in e.items()}  # a recomendação do JSON-LD dele
        for e in (descritor, raiz, *entidades.values())
    ]
    return {"@context": f"{CONTEXTO_DO_RO_CRATE}/context", "@graph": grafo}


def _citation_cff(m: MetadadosDaPublicacao, agora: datetime) -> str:
    def t(valor: str) -> str:  # um texto JSON é um texto YAML entre aspas
        return json.dumps(valor, ensure_ascii=False)

    linhas = ["cff-version: 1.2.0", f"message: {t(TEXTOS[m.idioma]['cite'])}", "type: dataset", f"title: {t(m.titulo)}"]
    linhas += [f"abstract: {t(m.descricao)}", "authors:"]
    for a in m.autores:
        linhas += [f"  - given-names: {t(a.nome)}", f"    family-names: {t(a.sobrenome)}"]
        linhas += [f"    orcid: {t(a.id)}"] if a.orcid else []
        linhas += [f"    affiliation: {t(a.afiliacao)}"] if a.afiliacao else []
    linhas += [f"license: {m.licenca}", f"version: {t(m.versao)}", f"date-released: {t(f'{agora:%Y-%m-%d}')}"]
    linhas += [f"doi: {t(m.doi)}"] if m.doi else []
    if m.palavras:
        linhas += ["keywords:", *(f"  - {t(p)}" for p in m.palavras)]
    return "\n".join(linhas) + "\n"


def _readme(m: MetadadosDaPublicacao, arquivos: Sequence[_Arquivo], agora: datetime) -> str:
    x = TEXTOS[m.idioma]
    nome, url = LICENCAS[m.licenca]
    linhas = [f"# {m.titulo}", "", m.descricao, "", f"## {x['t_autores']}", ""]
    for a in m.autores:
        linhas.append("- " + ", ".join(filter(None, (a.por_extenso, a.afiliacao, a.id if a.orcid else ""))))
    linhas += ["", f"## {x['t_dados']}", "", x["dados"], "", x["colunas"], "| --- | --- | --- | --- | --- | --- |"]
    for a in arquivos:
        if a.captura is None:
            continue
        c = a.captura
        inicio = c.cabecalho.timestamp_iso_utc if c.cabecalho is not None else "—"
        canais = ", ".join(
            f"{k.nome or k.numero}: {x.get(k.nome_grandeza, k.nome_grandeza)} ({k.unidade})" for k in c.canais
        )
        linhas.append(
            f"| `{a.caminho}` | {inicio} | {c.canais[0].duracao_s:.6g} | {c.canais[0].taxa_hz:.9g} | {canais} "
            f"| {x[{True: 'sim', False: 'nao', None: 'sem'}[a.confere]]} |"
        )
    linhas += ["", x["leitura"], "", "```python", LEITURA, "```", "", f"## {x['t_outros']}", ""]
    linhas += [
        f"- `{a.caminho}`: {a.descricao}" for a in arquivos if a.captura is None and a.caminho != "analise.shproj"
    ]
    linhas += [f"- `analise.shproj`: {x['projeto']}", f"- `ro-crate-metadata.json`: {x['ro_crate']}"]
    linhas += [
        f"- `SHA256SUMS.txt`: {x['somas']}",
        "",
        x["cabecalho"],
        "",
        f"## {x['t_citacao']}",
        "",
        m.citacao(agora.year),
    ]
    linhas += ["", f"## {x['t_licenca']}", "", f"[{nome}]({url}) ({m.licenca})."]
    if m.financiador:
        linhas += ["", f"## {x['t_financiamento']}", "", " ".join(filter(None, (m.financiador, m.processo))) + "."]
    return "\n".join(linhas) + "\n"


LEITURA = """import h5py
import numpy as np

with h5py.File("dados/ARQUIVO.h5") as f:
    codigos = f["amostras"][:]  # uma linha por instante, uma coluna por canal (f.attrs["canais_ordem"])
    niveis = 32768 if f.attrs["formato_amostra"] == "int16" else 65536
    volts = codigos / niveis * f.attrs["faixa_v_por_canal"] - f.attrs["offset_v_por_canal"]
    valores = volts * f.attrs["ganho_por_canal"]  # V, A..."""

TEXTOS: dict[str, dict[str, str]] = {
    "pt": {
        "cite": "Se usar estes dados num trabalho, cite-os assim.",
        "proveniencia": "a origem de cada captura e a cadeia de cada traço, por extenso",
        "citacao": "a citação, no formato que o GitHub e os gerenciadores de referências leem",
        "datacite": "os metadados no esquema DataCite 4",
        "ro_crate": "os metadados e a proveniência no formato RO-Crate 1.1",
        "readme": "este arquivo",
        "somas": "a soma SHA-256 de cada arquivo (`sha256sum -c SHA256SUMS.txt`)",
        "projeto": f"a análise (as vistas, as transformações e as figuras), que abre no [SH-Analyzer]({REPOSITORIO})",
        "licenca": "a licença destes dados",
        "placa": "instrumento de aquisição de baixo custo para supraharmônicos (2 a 150 kHz)",
        "aquisicao": "Aquisição de {}",
        "preparacao": "Preparação da pasta de publicação",
        "dados": "Cada captura está num arquivo HDF5, com as amostras brutas do conversor, a calibração e o cabeçalho da placa.",
        "colunas": "| Arquivo | Início (UTC) | Duração (s) | Taxa por canal (Hz) | Canais | Confere com o CRC da placa |",
        "leitura": "Para ler em Python, sem este aplicativo:",
        "cabecalho": "O cabeçalho de cada captura vai inteiro: o título, a descrição, a placa e a linha de comando.",
        "sim": "sim",
        "nao": "**não**",
        "sem": "sem CRC",
        "t_autores": "Autores",
        "t_dados": "Os dados",
        "t_outros": "Os outros arquivos",
        "t_citacao": "Como citar",
        "t_licenca": "Licença",
        "t_financiamento": "Financiamento",
    },
    "en": {
        "cite": "If you use these data in a work, please cite them as below.",
        "proveniencia": "the origin of each capture and the chain of each trace, spelled out",
        "citacao": "the citation, in the format GitHub and reference managers read",
        "datacite": "the metadata in the DataCite 4 schema",
        "ro_crate": "the metadata and the provenance in the RO-Crate 1.1 format",
        "readme": "this file",
        "somas": "the SHA-256 sum of each file (`sha256sum -c SHA256SUMS.txt`)",
        "projeto": f"the analysis (views, transformations and figures), which opens in [SH-Analyzer]({REPOSITORIO})",
        "licenca": "the license of these data",
        "placa": "low-cost acquisition instrument for supraharmonics (2 to 150 kHz)",
        "aquisicao": "Acquisition of {}",
        "preparacao": "Preparation of the publication folder",
        "dados": "Each capture is in an HDF5 file, with the raw converter samples, the calibration and the board header.",
        "colunas": "| File | Start (UTC) | Duration (s) | Rate per channel (Hz) | Channels | Matches the board CRC |",
        "leitura": "To read them in Python, without this application:",
        "cabecalho": "The header of each capture goes whole: the title, the description, the board and the command line.",
        "sim": "yes",
        "nao": "**no**",
        "sem": "no CRC",
        "tensão": "voltage",
        "corrente": "current",
        "temperatura": "temperature",
        "frequência": "frequency",
        "t_autores": "Authors",
        "t_dados": "The data",
        "t_outros": "The other files",
        "t_citacao": "How to cite",
        "t_licenca": "License",
        "t_financiamento": "Funding",
    },
}


# ------------------------------------------------------------------ os arquivos


def _escrever_json(caminho: Path, dados: Mapping) -> None:
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _medir(caminho: Path) -> tuple[int, str]:
    with open(caminho, "rb") as f:
        soma = hashlib.file_digest(f, "sha256").hexdigest()
    return caminho.stat().st_size, soma
