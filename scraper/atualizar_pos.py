#!/usr/bin/env python3
"""
PsicoVagas BR — Coletor automático de Mestrado & Doutorado em Psicologia.

Consulta feeds RSS do Google News em busca de editais, seleções e notícias de
programas de pós-graduação stricto sensu em Psicologia (e áreas afins) no Brasil,
classificando automaticamente UF, cidade, instituição, nível, status de bolsa e
data de encerramento (quando presente), deduplicando com retenção de 120 dias e
salvando em data/pos.json.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

# Permite importar utilitários compartilhados de atualizar_vagas.py rodando de qualquer diretório
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import atualizar_vagas as av  # noqa: E402

BRT = av.BRT
BASE_DIR = SCRIPT_DIR.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_FILE = DATA_DIR / "pos.json"

RETENTION_DAYS = 120
MAX_POS = 150

NIVEIS_VALIDOS = [
    "Mestrado",
    "Doutorado",
    "Mestrado e Doutorado",
    "Mestrado Profissional",
]

BOLSAS_VALIDAS = [
    "Com bolsa",
    "Sem bolsa",
    "Não informado",
]

# Consultas diretas de alta cobertura no Google News RSS (todas ancoradas em psicologia)
POS_QUERIES: list[str] = [
    "edital mestrado psicologia",
    "seleção mestrado psicologia",
    "edital doutorado psicologia",
    "seleção doutorado psicologia",
    "mestrado psicologia bolsa CAPES",
    "pós-graduação psicologia bolsa",
    "mestrado psicologia Bahia",
    "mestrado profissional psicologia",
    "mestrado psicologia inscrições abertas",
    "doutorado psicologia vagas",
]

# Mapeamento de instituições brasileiras -> (Nome exibido, UF, Cidade sede opcional)
INSTITUICOES_POS: dict[str, tuple[str, str, str]] = {
    # Bahia
    "UFBA": ("UFBA", "BA", "Salvador"),
    "UFRB": ("UFRB", "BA", "Cruz das Almas"),
    "UFOB": ("UFOB", "BA", "Barreiras"),
    "UFSB": ("UFSB", "BA", "Itabuna"),
    "UNEB": ("UNEB", "BA", "Salvador"),
    "UEFS": ("UEFS", "BA", "Feira de Santana"),
    "UESB": ("UESB", "BA", "Vitória da Conquista"),
    "UESC": ("UESC", "BA", "Ilhéus"),
    "IFBA": ("IFBA", "BA", "Salvador"),
    "IF Baiano": ("IF Baiano", "BA", ""),
    "EBMSP": ("Escola Bahiana de Medicina e Saúde Pública", "BA", "Salvador"),
    "UCSal": ("UCSal", "BA", "Salvador"),
    # São Paulo
    "USP": ("USP", "SP", "São Paulo"),
    "UNESP": ("UNESP", "SP", ""),
    "UNICAMP": ("UNICAMP", "SP", "Campinas"),
    "UFSCar": ("UFSCar", "SP", "São Carlos"),
    "UNIFESP": ("UNIFESP", "SP", "São Paulo"),
    "UFABC": ("UFABC", "SP", "Santo André"),
    "PUC-SP": ("PUC-SP", "SP", "São Paulo"),
    "PUC-Campinas": ("PUC-Campinas", "SP", "Campinas"),
    "Mackenzie": ("Universidade Presbiteriana Mackenzie", "SP", "São Paulo"),
    # Rio de Janeiro
    "UFRJ": ("UFRJ", "RJ", "Rio de Janeiro"),
    "UFF": ("UFF", "RJ", "Niterói"),
    "UERJ": ("UERJ", "RJ", "Rio de Janeiro"),
    "UNIRIO": ("UNIRIO", "RJ", "Rio de Janeiro"),
    "UFRRJ": ("UFRRJ", "RJ", ""),
    "PUC-Rio": ("PUC-Rio", "RJ", "Rio de Janeiro"),
    "Fiocruz": ("Fiocruz", "RJ", "Rio de Janeiro"),
    # Minas Gerais
    "UFMG": ("UFMG", "MG", "Belo Horizonte"),
    "UFJF": ("UFJF", "MG", "Juiz de Fora"),
    "UFU": ("UFU", "MG", "Uberlândia"),
    "UFV": ("UFV", "MG", ""),
    "UFLA": ("UFLA", "MG", ""),
    "UFSJ": ("UFSJ", "MG", ""),
    "UFOP": ("UFOP", "MG", "Ouro Preto"),
    "UFTM": ("UFTM", "MG", "Uberaba"),
    "UNIFAL": ("UNIFAL-MG", "MG", ""),
    "UEMG": ("UEMG", "MG", "Belo Horizonte"),
    "UNIMONTES": ("UNIMONTES", "MG", "Montes Claros"),
    "PUC Minas": ("PUC Minas", "MG", "Belo Horizonte"),
    # Nordeste (demais estados)
    "UFPE": ("UFPE", "PE", "Recife"),
    "UFRPE": ("UFRPE", "PE", "Recife"),
    "UPE": ("UPE", "PE", "Recife"),
    "UNIVASF": ("UNIVASF", "PE", "Petrolina"),
    "UNICAP": ("UNICAP", "PE", "Recife"),
    "UFC": ("UFC", "CE", "Fortaleza"),
    "UECE": ("UECE", "CE", "Fortaleza"),
    "UNIFOR": ("UNIFOR", "CE", "Fortaleza"),
    "URCA": ("URCA", "CE", "Crato"),
    "UFPB": ("UFPB", "PB", "João Pessoa"),
    "UFCG": ("UFCG", "PB", "Campina Grande"),
    "UEPB": ("UEPB", "PB", "Campina Grande"),
    "UFRN": ("UFRN", "RN", "Natal"),
    "UERN": ("UERN", "RN", "Mossoró"),
    "UFAL": ("UFAL", "AL", "Maceió"),
    "UNCISAL": ("UNCISAL", "AL", "Maceió"),
    "UFS": ("UFS", "SE", "Aracaju"),
    "UFMA": ("UFMA", "MA", "São Luís"),
    "UEMA": ("UEMA", "MA", "São Luís"),
    "UFPI": ("UFPI", "PI", "Teresina"),
    "UESPI": ("UESPI", "PI", "Teresina"),
    "UFDPar": ("UFDPar", "PI", "Parnaíba"),
    # Sul
    "UFPR": ("UFPR", "PR", "Curitiba"),
    "UTFPR": ("UTFPR", "PR", "Curitiba"),
    "UEL": ("UEL", "PR", "Londrina"),
    "UEM": ("UEM", "PR", "Maringá"),
    "UEPG": ("UEPG", "PR", "Ponta Grossa"),
    "UNIOESTE": ("UNIOESTE", "PR", "Cascavel"),
    "PUCPR": ("PUCPR", "PR", "Curitiba"),
    "PUC-PR": ("PUCPR", "PR", "Curitiba"),
    "UFSC": ("UFSC", "SC", "Florianópolis"),
    "UDESC": ("UDESC", "SC", "Florianópolis"),
    "UFFS": ("UFFS", "SC", "Chapecó"),
    "UNIVALI": ("UNIVALI", "SC", "Itajaí"),
    "UFRGS": ("UFRGS", "RS", "Porto Alegre"),
    "UFSM": ("UFSM", "RS", "Santa Maria"),
    "UFPel": ("UFPel", "RS", "Pelotas"),
    "FURG": ("FURG", "RS", "Rio Grande"),
    "UFCSPA": ("UFCSPA", "RS", "Porto Alegre"),
    "PUCRS": ("PUCRS", "RS", "Porto Alegre"),
    "UNISINOS": ("UNISINOS", "RS", "São Leopoldo"),
    "UNISC": ("UNISC", "RS", "Santa Cruz do Sul"),
    # Centro-Oeste
    "UnB": ("UnB", "DF", "Brasília"),
    "UCB": ("UCB", "DF", "Brasília"),
    "UFG": ("UFG", "GO", "Goiânia"),
    "UFCAT": ("UFCAT", "GO", "Catalão"),
    "UFJ": ("UFJ", "GO", "Jataí"),
    "UEG": ("UEG", "GO", "Anápolis"),
    "PUC Goiás": ("PUC Goiás", "GO", "Goiânia"),
    "UFMT": ("UFMT", "MT", "Cuiabá"),
    "UNEMAT": ("UNEMAT", "MT", ""),
    "UFMS": ("UFMS", "MS", "Campo Grande"),
    "UFGD": ("UFGD", "MS", "Dourados"),
    "UCDB": ("UCDB", "MS", "Campo Grande"),
    # Espírito Santo e Norte
    "UFES": ("UFES", "ES", "Vitória"),
    "UFPA": ("UFPA", "PA", "Belém"),
    "UEPA": ("UEPA", "PA", "Belém"),
    "UFOPA": ("UFOPA", "PA", "Santarém"),
    "UFAM": ("UFAM", "AM", "Manaus"),
    "UEA": ("UEA", "AM", "Manaus"),
    "UNIR": ("UNIR", "RO", "Porto Velho"),
    "UFAC": ("UFAC", "AC", "Rio Branco"),
    "UFRR": ("UFRR", "RR", "Boa Vista"),
    "UNIFAP": ("UNIFAP", "AP", "Macapá"),
    "UFT": ("UFT", "TO", "Palmas"),
}

# Instituições com nomes longos (>= 5 letras) que frequentemente aparecem em Title Case (ex: "Unifor", "Unicamp")
CI_INSTITUICOES = {k for k in INSTITUICOES_POS if len(k) >= 5}

# Agências estaduais de fomento (dão pista forte tanto de bolsa quanto de UF)
FOMENTO_UF: dict[str, str] = {
    "FAPESB": "BA",
    "FAPESP": "SP",
    "FAPERJ": "RJ",
    "FAPEMIG": "MG",
    "FACEPE": "PE",
    "FUNCAP": "CE",
    "FAPERGS": "RS",
    "FAPESC": "SC",
    "FAPDF": "DF",
    "FAPEAM": "AM",
    "FAPEMA": "MA",
    "FAPEG": "GO",
    "FAPEPI": "PI",
    "FAPEAL": "AL",
    "FAPITEC": "SE",
    "FAPERN": "RN",
    "FAPESQ": "PB",
    "FAPES": "ES",
    "FAPEMAT": "MT",
    "FUNDECT": "MS",
    "FAPESPA": "PA",
    "FAPAC": "AC",
    "FAPERO": "RO",
    "FAPT": "TO",
    "FAPEAP": "AP",
}

MESES_PT: dict[str, int] = {
    "janeiro": 1,
    "jan": 1,
    "fevereiro": 2,
    "fev": 2,
    "marco": 3,
    "mar": 3,
    "abril": 4,
    "abr": 4,
    "maio": 5,
    "mai": 5,
    "junho": 6,
    "jun": 6,
    "julho": 7,
    "jul": 7,
    "agosto": 8,
    "ago": 8,
    "setembro": 9,
    "set": 9,
    "outubro": 10,
    "out": 10,
    "novembro": 11,
    "nov": 11,
    "dezembro": 12,
    "dez": 12,
}

POS_ACTION_PATTERNS = [
    r"\bedital\b",
    r"\beditais\b",
    r"\bsele[cç][aã]o\b",
    r"\bseletivo\b",
    r"\binscri[cç][oõ]e?s?\b",
    r"\bvagas?\b",
    r"\bbolsas?\b",
    r"\babre\b",
    r"\babrem\b",
    r"\babertas?\b",
    r"\babertos?\b",
    r"\bchamada\b",
    r"\bingresso\b",
    r"\baluno\s+(?:regular|especial)\b",
    r"\bautoriza\s+cria[cç][aã]o\b",
    r"\bnovas?\s+op[cç][oõ]es?\b",
    r"\bnovo\s+(?:mestrado|doutorado|curso\s+de\s+mestrado|curso\s+de\s+doutorado)\b",
    r"\baprov[ao]\w*\s+(?:novo\s+)?(?:mestrado|doutorado)\b",
    r"\bprorroga\b",
    r"\blan[cç]a\b",
    r"\boferece\b",
    r"\boferta\b",
    r"\bcursos?\s+de\s+mestrado\b",
]

# Exclusões: vagas de professor, resultados internos de etapas, graduação/Sisu e ruídos comerciais
POS_EXCLUDE_PATTERNS = [
    r"\bprofessor\s+doutor\b",
    r"\bprofessor(?:es|as)?\s+(?:substitut|adjunt|assistent|efetiv|titular|de\s+)",
    r"\bconcurso\s+(?:para|com\s+\d+\s+vagas\s+para)\s+(?:professor|docente)",
    r"\bvagas?\s+para\s+(?:professor|docente)\b",
    r"\bresultado\s+(?:preliminar|final)\s+da\b",
    r"\bresultado\s+final\s+da\s+prova\b",
    r"\bretifica[cç][aã]o\s+d[ao]\s+(?:resultado|lista)\b",
    r"\blista\s+de\s+candidat[oa]s?\b",
    r"\brela[cç][aã]o\s+d[eo]s(?:\(as\))?\s+candidat[oa]s?",
    r"\bprova\s+(?:escrita|do\s+curr[ií]culo)\b",
    r"\bhomologa[cç][aã]o\s+das\s+inscri[cç][oõ]es\b",
    r"\bcronograma\s+de\s+entrevistas\b",
    r"\bsisu\b",
    r"\bvestibular\b",
    r"\benem\b",
    r"\bgradua[cç][aã]o\s+em\s+psicologia\b",
    r"\bmelhores\s+cursos\b",
    r"\bdia\s+do\s+psic[oó]logo\b",
    r"\bpremiad[oa]s?\s+em\s+congresso\b",
    r"\blan[cç]a\s+cartilha\b",
    r"\bdefesa\s+de\s+(?:tese|disserta[cç][aã]o)\b",
    r"\bdisserta[cç][aã]o\s+de\s+mestrado\s+(?:analisa|investiga|estuda|mostra)\b",
    r"\btese\s+de\s+doutorado\s+(?:analisa|investiga|estuda|mostra)\b",
    r"\buniversidade\s+do\s+porto\b",
    r"\buniversidade\s+de\s+lisboa\b",
    r"\buniversidade\s+de\s+coimbra\b",
    r"\buniversidade\s+do\s+minho\b",
    r"\buniversidad\s+nacional\b",
    r"\bfaleceu\b",
    r"\bmorreu\b",
    r"\bpreso\b",
    r"\bassassinat[oa]\b",
    r"\bcrime\b",
]

# Áreas claramente alheias à Psicologia quando a manchete não menciona Psicologia
UNRELATED_POS_AREAS = [
    r"\b(?:mestrado|doutorado)\s+(?:em|de)\s+(?:direito|engenharia|agronomia|zootecnia|veterinaria|computacao|fisica|matematica|quimica|odontologia|contabilidade|administracao|economia|geografia|historia|letras|arquitetura|farmacia|biologia|geologia)\b",
    r"\b(?:mestrado|doutorado)\s+profissional\s+em\s+(?:direito|engenharia|administracao|economia|matematica|letras|historia|ensino\s+de\s+fisica)\b",
]

EXCLUDED_POS_SOURCES = set(av.FOREIGN_SOURCES) | {
    "quero bolsa",
    "rtp",
    "sapo",
    "tsf",
    "eco",
    "exame informatica",
    "jornal economico",
    "noticias ao minuto",
    "visao",
}


def fetch_rss_with_retry(query: str) -> bytes | None:
    """Consulta o feed RSS do Google News com 1 tentativa extra em caso de 429/503."""
    params = urllib.parse.urlencode(
        {"q": query, "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"}
    )
    url = f"{av.RSS_BASE_URL}?{params}"
    for attempt in range(2):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": av.USER_AGENT,
                "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
                "Accept-Language": "pt-BR,pt;q=0.9",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=av.REQUEST_TIMEOUT_SECONDS) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt == 0:
                time.sleep(2.5)
                continue
            print(f"[AVISO] Falha ao consultar query '{query[:60]}': {exc}", file=sys.stderr)
            return None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"[AVISO] Falha ao consultar query '{query[:60]}': {exc}", file=sys.stderr)
            return None
    return None


def is_pos_relevant(title: str, summary: str, source: str = "") -> bool:
    """Verifica se o item é uma seleção/edital/notícia real de Mestrado ou Doutorado em Psicologia (ou multiárea incluindo Psicologia)."""
    if source and av.normalize_text(source) in EXCLUDED_POS_SOURCES:
        return False

    title_norm = av.normalize_text(title)
    combined_norm = av.normalize_text(f"{title} {summary}")

    if any(re.search(pat, title_norm) for pat in POS_EXCLUDE_PATTERNS):
        return False

    # Precisa tratar explicitamente de stricto sensu (mestrado, doutorado, PPGPSI, PPGP)
    has_stricto = bool(
        re.search(
            r"\b(mestrado|doutorado|stricto\s+sensu|ppgpsi|ppgp|ppg[- ]?psi)\b",
            combined_norm,
        )
    )
    if not has_stricto:
        return False

    # Precisa ter indicador de edital/seleção/vagas/inscrições/bolsa/programa
    if not any(re.search(pat, combined_norm) for pat in POS_ACTION_PATTERNS):
        return False

    has_psi_topic = bool(
        re.search(
            r"\b(?:neuro)?psicolog|\bpsicanalis|\bsaude\s+mental\b|\bpsicossocial\b|\bpsicobiologia\b|\bppgpsi\b|\bppgp\b",
            combined_norm,
        )
    )
    if not has_psi_topic:
        # Como todas as queries já ancoram em "psicologia" no Google News, aceita editais
        # gerais/multiárea de universidades (ex: "UFGD abre inscrições para 23 programas de mestrado e doutorado"),
        # mas rejeita editais específicos de outras áreas isoladas (ex: "mestrado em direito").
        if any(re.search(pat, title_norm) for pat in UNRELATED_POS_AREAS):
            return False
        has_university_or_multi = bool(
            re.search(
                r"\b(programas?\s+de\s+p[oó]s|cursos?\s+de\s+(?:mestrado|p[oó]s)|bolsas?\s+(?:para|de)|uf[a-z]{2,4}|ue[a-z]{2,3}|uneb|unb|puc|usp|unesp|unicamp|capes|cnpq)\b",
                title_norm,
            )
        )
        if not has_university_or_multi:
            return False

    return True


def classify_nivel(title: str, summary: str) -> str:
    """Classifica o nível em Mestrado, Doutorado, Mestrado e Doutorado ou Mestrado Profissional."""
    text = av.normalize_text(f"{title} {summary}")
    has_mestrado = bool(re.search(r"\bmestrad[oa]s?\b", text))
    has_doutorado = bool(re.search(r"\bdoutorad[oa]s?\b", text))
    has_profissional = bool(
        re.search(
            r"\bmestrado\s+profissional\b|\bprofissional\s+em\s+(?:psicologia|saude\s+mental)\b",
            text,
        )
    )

    if has_mestrado and has_doutorado:
        return "Mestrado e Doutorado"
    if has_profissional:
        return "Mestrado Profissional"
    if has_doutorado:
        return "Doutorado"
    if has_mestrado:
        return "Mestrado"
    return "Mestrado e Doutorado"


def classify_bolsa(title: str, summary: str) -> str:
    """Classifica o status de bolsa em 'Com bolsa', 'Sem bolsa' ou 'Não informado'."""
    text = av.normalize_text(f"{title} {summary}")

    no_bolsa_patterns = [
        r"\bsem\s+bolsas?\b",
        r"\bnao\s+(?:oferece|ha|disponibiliza|concede|preve)\s+bolsas?\b",
        r"\bsem\s+concessao\s+de\s+bolsas?\b",
        r"\bsem\s+financiamento\b",
    ]
    if any(re.search(p, text) for p in no_bolsa_patterns):
        return "Sem bolsa"

    fomento_alt = "|".join(k.lower() for k in FOMENTO_UF.keys())
    with_bolsa_patterns = [
        r"\bbolsas?\b",
        r"\bbolsistas?\b",
        r"\bcapes\b",
        r"\bcnpq\b",
        r"\bprosup\b",
        r"\bproex\b",
        r"\bauxilio\s+financeiro\b",
        rf"\b(?:{fomento_alt})\b",
    ]
    if any(re.search(p, text) for p in with_bolsa_patterns):
        return "Com bolsa"

    return "Não informado"


def _match_instituicao(text: str) -> tuple[str, str, str] | None:
    """Procura siglas/nomes de universidades conhecidas em um texto."""
    for key in sorted(INSTITUICOES_POS.keys(), key=len, reverse=True):
        flags = re.IGNORECASE if key in CI_INSTITUICOES else 0
        if re.search(rf"\b{re.escape(key)}\b", text, flags=flags):
            return INSTITUICOES_POS[key]
    return None


def extract_instituicao_and_location(
    title: str,
    summary: str,
    source: str,
) -> tuple[str, str, str]:
    """
    Identifica (instituicao, uf, cidade) a partir do título, resumo e fonte.
    Retorna uf como sigla (ex: 'BA'), 'Nacional' ou 'Indefinida'.
    """
    raw = f"{title} {summary}".strip()
    instituicao = ""
    inst_uf = ""
    inst_city = ""

    # 1. Siglas / instituições conhecidas no título/resumo
    matched = _match_instituicao(raw)
    if matched:
        instituicao, inst_uf, inst_city = matched

    # 2. Nome por extenso de universidade / instituto / faculdade / fundação
    if not instituicao:
        cap_word = r"[A-ZÀ-Ú][a-zà-úA-ZÀ-Ú'\-]*"
        cont = rf"(?:\s+(?:d[aeo]s?|e|em|{cap_word}))"
        full_patterns = [
            rf"\b(Pontif[ií]cia\s+Universidade\s+Cat[oó]lica{cont}{{0,5}})",
            rf"\b(Universidade\s+(?:Federal|Estadual|Cat[oó]lica|Presbiteriana|Metodista|Regional|Municipal|de|do|da){cont}{{0,5}})",
            rf"\b(Instituto\s+(?:Federal|de\s+Psicologia){cont}{{0,4}})",
            rf"\b(Faculdade\s+{cap_word}{cont}{{0,4}})",
            rf"\b(Escola\s+Bahiana{cont}{{0,5}})",
            rf"\b(Funda[çc][aã]o\s+{cap_word}{cont}{{0,4}})",
        ]
        for pat in full_patterns:
            m = re.search(pat, title)
            if m:
                cand = re.split(
                    r"\s+(?:Abre|Abrem|Lança|Divulga|Publica|Tem|Oferta|Oferece|Realiza|Prorroga|Anuncia|Com|Para|Recebe)\b",
                    m.group(1),
                    maxsplit=1,
                )[0].strip(" -–—,.;:")
                if len(cand) >= 6:
                    instituicao = cand
                    break

    # 3. Sigla/instituição na própria fonte (ex: "Notícias UEM", "O Perobal - UEL", "Unifor")
    if not instituicao and source:
        matched_src = _match_instituicao(source)
        if matched_src:
            instituicao, inst_uf, inst_city = matched_src

    if not instituicao:
        if re.search(r"\bCAPES\b", raw, flags=re.IGNORECASE):
            instituicao = "CAPES"
        elif re.search(r"\bCNPq\b", raw, flags=re.IGNORECASE):
            instituicao = "CNPq"
        else:
            instituicao = source.strip() if source else "Instituição não informada"

    # 4. Localização (UF + Cidade) combinando extrator base + instituição + fomento estadual
    uf_raw, _estado, cidade = av.extract_location(title, summary, source)

    if not uf_raw and inst_uf:
        uf_raw = inst_uf
    if not cidade and inst_city and (not uf_raw or uf_raw == inst_uf):
        cidade = inst_city

    if not uf_raw:
        for ag, ag_uf in FOMENTO_UF.items():
            if re.search(rf"\b{re.escape(ag)}\b", raw, flags=re.IGNORECASE):
                uf_raw = ag_uf
                break

    if not uf_raw and re.search(r"\b(CAPES|CNPq|todo\s+o\s+brasil|nacional)\b", raw, flags=re.IGNORECASE):
        uf_raw = "NACIONAL"

    if uf_raw == "NACIONAL":
        uf = "Nacional"
    elif uf_raw in av.ESTADOS_BR:
        uf = uf_raw
    else:
        uf = "Indefinida"

    return instituicao, uf, cidade


def extract_closing_date(title: str, summary: str, pub_dt: datetime) -> str | None:
    """
    Extrai data de encerramento das inscrições via regex quando mencionada no texto.
    Retorna string 'YYYY-MM-DD' ou None.
    """
    raw = f"{title} {summary}"
    norm = av.normalize_text(raw)
    meses_alt = "|".join(sorted(MESES_PT.keys(), key=len, reverse=True))

    def _resolve_date(day: int, month: int, year_str: str | None) -> str | None:
        if not (1 <= day <= 31 and 1 <= month <= 12):
            return None
        if year_str:
            year = int(year_str)
            if year < 100:
                year += 2000
        else:
            year = pub_dt.year
            try:
                candidate = datetime(year, month, day, tzinfo=BRT)
            except ValueError:
                return None
            if (pub_dt - candidate).days > 15:
                year += 1
        try:
            dt = datetime(year, month, day)
        except ValueError:
            return None
        if abs(dt.year - pub_dt.year) > 2:
            return None
        return dt.strftime("%Y-%m-%d")

    pat_extenso = (
        rf"(?:ate(?:\s+o\s+dia)?|encerram(?:-se)?\s+(?:em|no\s+dia)|terminam\s+(?:em|no\s+dia)|prazo(?:\s+final)?\s+(?:e|vai\s+ate|ate))"
        rf"\s+(\d{{1,2}})\s+de\s+({meses_alt})(?:\s+de\s+(\d{{4}}))?"
    )
    m = re.search(pat_extenso, norm)
    if m:
        res = _resolve_date(int(m.group(1)), MESES_PT[m.group(2)], m.group(3))
        if res:
            return res

    pat_num = (
        r"(?:ate(?:\s+o\s+dia)?|encerram(?:-se)?\s+(?:em|no\s+dia)|terminam\s+(?:em|no\s+dia)|prazo\s+(?:vai\s+ate|ate))"
        r"\s+(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?"
    )
    m2 = re.search(pat_num, norm)
    if m2:
        res = _resolve_date(int(m2.group(1)), int(m2.group(2)), m2.group(3))
        if res:
            return res

    return None


def normalize_link(link: str) -> str:
    """Normaliza URL para deduplicação."""
    try:
        parsed = urllib.parse.urlsplit(link.strip())
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
    except ValueError:
        return link.strip()


def parse_pos_rss(xml_bytes: bytes, now: datetime) -> list[dict[str, Any]]:
    """Faz parsing do XML RSS e retorna registros válidos de Mestrado & Doutorado."""
    items: list[dict[str, Any]] = []
    cutoff = now - timedelta(days=RETENTION_DAYS)

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        print(f"[AVISO] Erro ao interpretar XML RSS: {exc}", file=sys.stderr)
        return items

    for item in root.findall("./channel/item"):
        raw_title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        raw_desc = (item.findtext("description") or "").strip()
        pub_date_raw = item.findtext("pubDate")
        source_el = item.find("source")
        source = (
            (source_el.text or "").strip()
            if source_el is not None and source_el.text
            else ""
        )

        if not raw_title or not link:
            continue

        title = av.clean_title(raw_title, source)
        # Limpa caracteres invisíveis (ex: word joiner \u2060 presente em alguns portais)
        title = re.sub(r"[\u200b\u2060\ufeff]", "", title).strip()
        if not title:
            continue

        summary = av.clean_summary(raw_desc, title, source)
        if not is_pos_relevant(title, summary, source):
            continue

        pub_dt = av.parse_pub_date(pub_date_raw)
        if pub_dt < cutoff:
            continue
        if pub_dt > now + timedelta(days=1):
            pub_dt = now

        instituicao, uf, cidade = extract_instituicao_and_location(title, summary, source)
        nivel = classify_nivel(title, summary)
        bolsa = classify_bolsa(title, summary)
        data_encerramento = extract_closing_date(title, summary, pub_dt)
        dedup_id = av.make_dedup_key(title)

        items.append(
            {
                "id": dedup_id,
                "titulo": title,
                "instituicao": instituicao,
                "fonte": source or "Google News",
                "uf": uf,
                "cidade": cidade,
                "nivel": nivel,
                "bolsa": bolsa,
                "data_publicacao": pub_dt.isoformat(),
                "data_encerramento": data_encerramento,
                "link": link,
                "resumo": summary,
            }
        )

    return items


def load_existing_pos(path: Path) -> list[dict[str, Any]]:
    """Carrega registros existentes em data/pos.json."""
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        items = payload.get("pos", [])
        return items if isinstance(items, list) else []
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[AVISO] Não foi possível ler {path}: {exc}", file=sys.stderr)
        return []


def merge_and_prune_pos(
    existing: list[dict[str, Any]],
    collected: list[dict[str, Any]],
    now: datetime,
) -> list[dict[str, Any]]:
    """Mescla histórico e novos registros, deduplica por título e link e retém 120 dias."""
    cutoff = now - timedelta(days=RETENTION_DAYS)
    by_id: dict[str, dict[str, Any]] = {}
    seen_links: set[str] = set()

    for item in existing:
        pub_dt = av.parse_iso_dt(item.get("data_publicacao"), now)
        iid = item.get("id") or av.make_dedup_key(item.get("titulo", ""))
        nlink = normalize_link(item.get("link", ""))
        if pub_dt < cutoff:
            continue
        if not is_pos_relevant(
            item.get("titulo", ""),
            item.get("resumo", ""),
            item.get("fonte", ""),
        ):
            continue
        item["id"] = iid
        by_id[iid] = item
        if nlink:
            seen_links.add(nlink)

    for item in collected:
        iid = item["id"]
        nlink = normalize_link(item["link"])
        if iid in by_id:
            prev = by_id[iid]
            if item.get("uf") == "Indefinida" and prev.get("uf") not in ("", "Indefinida"):
                item["uf"] = prev["uf"]
            if not item.get("cidade") and prev.get("cidade"):
                item["cidade"] = prev["cidade"]
            if not item.get("data_encerramento") and prev.get("data_encerramento"):
                item["data_encerramento"] = prev["data_encerramento"]
            if not item.get("resumo") and prev.get("resumo"):
                item["resumo"] = prev["resumo"]
            by_id[iid] = item
            seen_links.add(nlink)
            continue
        if nlink and nlink in seen_links:
            continue
        by_id[iid] = item
        if nlink:
            seen_links.add(nlink)

    ordered = sorted(
        by_id.values(),
        key=lambda x: av.parse_iso_dt(x.get("data_publicacao"), now),
        reverse=True,
    )
    return ordered[:MAX_POS]


def build_payload(
    pos_list: list[dict[str, Any]],
    now: datetime,
    feeds_ok: int,
) -> dict[str, Any]:
    """Monta a estrutura final de data/pos.json."""
    por_nivel = Counter(p.get("nivel", "Mestrado") for p in pos_list)
    por_bolsa = Counter(p.get("bolsa", "Não informado") for p in pos_list)
    por_uf = Counter(p.get("uf", "Indefinida") for p in pos_list)

    return {
        "atualizado_em": now.isoformat(),
        "total_pos": len(pos_list),
        "dias_retencao": RETENTION_DAYS,
        "feeds_consultados": len(POS_QUERIES),
        "feeds_com_sucesso": feeds_ok,
        "estatisticas": {
            "por_nivel": {
                k: por_nivel.get(k, 0)
                for k in NIVEIS_VALIDOS
                if por_nivel.get(k, 0) > 0
            },
            "por_bolsa": {
                k: por_bolsa.get(k, 0)
                for k in BOLSAS_VALIDAS
                if por_bolsa.get(k, 0) > 0
            },
            "por_uf": dict(sorted(por_uf.items())),
        },
        "pos": pos_list,
    }


def main() -> int:
    now = datetime.now(BRT).replace(microsecond=0)
    print(
        f"PsicoVagas BR (Mestrado & Doutorado) — Iniciando atualização em "
        f"{now.strftime('%d/%m/%Y %H:%M:%S')} (BRT)"
    )

    existing = load_existing_pos(OUTPUT_FILE)
    collected: list[dict[str, Any]] = []
    feeds_ok = 0

    for idx, query in enumerate(POS_QUERIES, start=1):
        print(f"  [{idx}/{len(POS_QUERIES)}] Consultando: {query}")
        xml_bytes = fetch_rss_with_retry(query)
        if xml_bytes:
            feeds_ok += 1
            parsed = parse_pos_rss(xml_bytes, now)
            print(f"      -> {len(parsed)} seleção(ões) encontrada(s)")
            collected.extend(parsed)
        if idx < len(POS_QUERIES):
            time.sleep(0.8)

    if feeds_ok == 0:
        print(
            "[ERRO] Nenhum feed RSS pôde ser consultado. Verifique a conexão com a internet.",
            file=sys.stderr,
        )
        return 1

    pos_list = merge_and_prune_pos(existing, collected, now)
    payload = build_payload(pos_list, now, feeds_ok)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(
        f"Concluído! {len(pos_list)} seleções salvas em {OUTPUT_FILE} "
        f"({feeds_ok}/{len(POS_QUERIES)} feeds consultados com sucesso)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
