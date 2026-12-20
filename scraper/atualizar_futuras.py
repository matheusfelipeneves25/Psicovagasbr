#!/usr/bin/env python3
"""
PsicoVagas BR — Coletor automático do Radar (Previstos / Possíveis).

Consulta feeds RSS do Google News em busca de notícias e sinais pré-edital
(autorizações, comissões formadas, bancas definidas, previsões e estudos)
para concursos e seleções de Psicologia no Brasil, ignorando editais já abertos,
deduplicando com o histórico de 120 dias e salvando em data/futuras.json.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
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
VAGAS_ABERTAS_FILE = DATA_DIR / "vagas.json"
OUTPUT_FILE = DATA_DIR / "futuras.json"

RETENTION_DAYS = 120
MAX_FUTURAS = 150

# Rótulos oficiais e honestos de estágio pré-edital
ESTAGIOS_ORDEM = [
    "Banca definida",
    "Comissão formada",
    "Autorizado",
    "Previsto",
    "Rumor / Em estudo",
]

# Consultas RSS diretas (o Google News indexa "psicólogo"/"psicologia" no corpo da matéria
# mesmo quando a manchete cita apenas o órgão, como "Concurso TJ BA: novo edital em estudos").
# Cada tupla indica (query, require_specific_topic_in_title).
RADAR_QUERIES: list[tuple[str, bool]] = [
    ('concurso previsto psicólogo', False),
    ('concurso previsto psicologia', False),
    ('concurso autorizado psicólogo', False),
    ('"comissão formada" concurso psicólogo', False),
    ('"banca definida" concurso psicólogo', False),
    ('"novo concurso" psicologia', False),
    ('concurso prefeitura previsto psicólogo', False),
    ('concurso psicólogo Bahia previsto OR autorizado OR comissão OR banca OR "novo concurso"', False),
    ('concurso bombeiros previsto', True),
    ('concurso bombeiros autorizado OR "comissão formada" OR "banca definida"', True),
]

# Sinais claros de pré-edital / movimentação futura (pelo menos um deve estar no título/resumo)
PRE_EDITAL_PATTERNS = [
    r"\bprevist[oa]s?\b",
    r"\bprevis[aã]o\b",
    r"\bprev[eê]\b",
    r"\bautorizad[oa]s?\b",
    r"\bautoriza[cç][aã]o\b",
    r"\bautoriza\s+(?:novo\s+)?concurso\b",
    r"\bcomiss[aã]o\s+(?:[eé]\s+)?(?:formada|organizadora|definida|institu[ií]da|criada|do\s+concurso)\b",
    r"\bforma\s+comiss[aã]o\b",
    r"\binstitui\s+comiss[aã]o\b",
    r"\bcria\s+comiss[aã]o\b",
    r"\bgrupo\s+de\s+trabalho\b",
    r"\bbanca\s+(?:definida|escolhida|contratada|organizadora)\b",
    r"\b(?:[eé]|ser[aá])\s+a\s+banca\b",
    r"\bdefine\s+(?:a\s+)?banca\b",
    r"\bescolhe\s+(?:a\s+)?banca\b",
    r"\bescolha\s+da\s+banca\b",
    r"\bcontrata[cç][aã]o\s+(?:da\s+|de\s+)?banca\b",
    r"\bnovo\s+(?:concurso|edital)\b",
    r"\bpr[oó]ximo\s+(?:concurso|edital)\b",
    r"\bedital\s+(?:previsto|iminente|em\s+breve|pode\s+sair|ainda\s+em|para\s+202[6-9]|em\s+202[6-9])\b",
    r"\bem\s+estudos?\b",
    r"\bestudo\s+t[eé]cnico\b",
    r"\bestuda\s+(?:novo\s+)?concurso\b",
    r"\bpode\s+abrir\b",
    r"\bpode\s+sair\b",
    r"\bdeve\s+abrir\b",
    r"\bplaneja\s+(?:novo\s+)?concurso\b",
    r"\bsolicita\s+(?:novo\s+)?concurso\b",
    r"\bconfirma\s+pedido\b",
    r"\bpedido\s+de\s+(?:concurso|\d+)\b",
    r"\bpede\s+(?:novo\s+)?concurso\b",
    r"\bprepara\s+(?:novo\s+)?concurso\b",
    r"\banuncia\s+concurso\b",
    r"\btermo\s+de\s+refer[eê]ncia\b",
    r"\bconcurso\b.*\b202[7-9]\b",
]

# Sinais fortes de edital JÁ ABERTO ou fase pós-prova (evita duplicar com Vagas Abertas)
ALREADY_OPEN_OR_PAST_PATTERNS = [
    r"\bsaiu\b",
    r"\binscri[cç][oõ]es\s+abertas\b",
    r"\binscri[cç][oõ]es\s+seguem\s+abertas\b",
    r"\babre\s+inscri[cç][oõ]es\b",
    r"\babrem\s+inscri[cç][oõ]es\b",
    r"\binscri[cç][oõ]es\s+abrem\b",
    r"\binscri[cç][oõ]es\s+come[cç]am\b",
    r"\binscri[cç][oõ]es\s+at[eé]\b",
    r"\b[uú]ltimos\s+dias\s+de\s+inscri[cç][aã]o\b",
    r"\bprorroga\s+inscri[cç][oõ]es\b",
    r"\breabre\s+inscri[cç][oõ]es\b",
    r"\bedital\s+publicado\b",
    r"\bedital\s+aberto\b",
    r"\bpublica\s+edital\b",
    r"\blan[cç]a\s+edital\b",
    r"\babre\s+concurso\b",
    r"\babre\s+processo\s+seletivo\b",
    r"\babre\s+sele[cç][aã]o\b",
    r"\babre\s+vagas?\b",
    r"\bgabarito\b",
    r"\bresultado\s+final\b",
    r"\bdivulga\s+resultado\b",
    r"\bhomologa[cç][aã]o\b",
    r"\bconvoca\s+aprovados\b",
    r"\bprova\s+em\s+\d{1,2}/\d{1,2}\b",
    r"\bprovas?\s+aplicadas?\b",
]

# Descarta listas genéricas regionais muito amplas que não citam órgão específico nem psicologia/saúde/bombeiros
GENERIC_ROUNDUP_PATTERNS = [
    r"^concursos\s+(?:sudeste|nordeste|sul|norte|centro[- ]oeste|abertos|previstos|202[6-9]|df|sp|rj|mg|ba|pr|rs|sc|pe|ce|go)\b",
    r"\bconfira\s+os\s+editais\s+abertos\s+e\s+previstos\b",
    r"\boportunidades\s+atualizadas\s+para\s+a\s+regi[aã]o\b",
    r"\babertos\s+e\s+previstos\s*\(atualizado\)",
    r"\bconfira\s+editais\s+previstos\s+no\b",
]

# Exclui áreas totalmente desconexas quando a manchete não menciona psicologia
UNRELATED_CAREER_PATTERNS = [
    r"\bpetrobras\b",
    r"\bguarda\s+municipal\b",
    r"\bbanco\s+do\s+brasil\b",
    r"\bcaixa\s+econ[oô]mica\b",
    r"\bsefaz\b",
    r"\biss\b",
    r"\breceita\s+federal\b",
    r"\bmotorista\b",
    r"\bengenheir[oa]\b",
    r"\bcontador(?:es)?\b",
    r"\bmagistratura\b",
    r"\bjuiz\b",
    r"\bpromotor\s+de\s+justi[cç]a\b",
    r"\bdefensor\s+p[uú]blico\b",
    r"\bdelegado\b",
    r"\banalista\s+jur[ií]dico\b",
    r"\boficial\s+de\s+promotoria\b",
]


def is_radar_candidate(
    title: str,
    summary: str,
    source: str = "",
    require_bombeiros_or_psi: bool = False,
) -> bool:
    """Verifica se a notícia é um sinal relevante e honesto de movimentação pré-edital."""
    if source and av.normalize_text(source) in av.FOREIGN_SOURCES:
        return False

    title_norm = av.normalize_text(title)
    combined_norm = av.normalize_text(f"{title} {summary}")

    # Descarta notícias acadêmicas (Sisu, vestibular, mestrado, lançamento de cursos)
    if any(re.search(pat, title_norm) for pat in av.ACADEMIC_OR_NON_JOB_PATTERNS):
        return False

    # Precisa tratar de concurso / edital / certame / seleção
    if not re.search(r"\b(concurso|seletivo|selecao|edital|certame|banca|comissao)\b", combined_norm):
        return False

    # Precisa conter sinal claro pré-edital
    if not any(re.search(pat, combined_norm) for pat in PRE_EDITAL_PATTERNS):
        return False

    # Ignora editais já publicados / inscrições abertas / resultados
    if any(re.search(pat, title_norm) for pat in ALREADY_OPEN_OR_PAST_PATTERNS):
        return False

    # Ignora matérias genéricas de panorama regional ("Concursos Sudeste...") sem menção a Psicologia/Saúde/Bombeiros
    has_psi = bool(re.search(r"\b(?:neuro)?psicolog|\bcrp\b", combined_norm))
    has_bombeiros = bool(re.search(r"\bbombeiro|\bcbm[a-z]{0,2}\b", title_norm))
    if require_bombeiros_or_psi and not (has_psi or has_bombeiros):
        return False

    if not has_psi and any(re.search(pat, title_norm) for pat in GENERIC_ROUNDUP_PATTERNS):
        return False

    # Descarta carreiras claramente fora de Psicologia quando o título não cita psicologia
    if not has_psi and any(re.search(pat, title_norm) for pat in UNRELATED_CAREER_PATTERNS):
        return False

    # Para matérias sem "psicolog" no título, garante que mencionam órgão público relevante
    # (prefeituras, secretarias, tribunais, MP, defensoria, saúde, bombeiros, EBSERH, INSS, etc.)
    if not has_psi:
        relevant_org = bool(
            re.search(
                r"\b(prefeitura|smed|sme|seduc|seds|ses|saude|hospital|ebserh|bombeiro|cbm|tj\s?[a-z]{2}|mp\s?[a-z]{2}|trt|trf|tjsp|tjba|tjmg|tjrj|dpe|defensoria|inss|ibge|unificado|educacao|assistencia)\b",
                title_norm,
            )
        )
        if not relevant_org:
            return False

    return True


def classify_stage(title: str, summary: str) -> str:
    """
    Classifica o estágio pré-edital em um dos 5 rótulos honestos:
    - "Banca definida"
    - "Comissão formada"
    - "Autorizado"
    - "Previsto"
    - "Rumor / Em estudo"
    """
    text = av.normalize_text(f"{title} {summary}")

    # 1. Banca definida
    banca_patterns = [
        r"\bbanca\s+(?:definida|escolhida|contratada)\b",
        r"\b(?:e|sera)\s+a\s+banca\b",
        r"\bdefine\s+(?:a\s+)?banca\b",
        r"\bescolhe\s+(?:a\s+)?banca\b",
        r"\bcontrata\s+(?:a\s+)?banca\b",
        r"\bdispensa\s+de\s+licitacao\b.*\bbanca\b",
        r"\bbanca\s+organizadora\s+(?:definida|escolhida|contratada)\b",
    ]
    if any(re.search(p, text) for p in banca_patterns):
        return "Banca definida"

    # 2. Comissão formada
    comissao_patterns = [
        r"\bcomissao\s+(?:e\s+)?(?:formada|organizadora|definida|instituida|criada|designada|do\s+concurso)\b",
        r"\bforma\s+comissao\b",
        r"\binstitui\s+comissao\b",
        r"\bcria\s+comissao\b",
        r"\bdesigna\s+comissao\b",
        r"\bgrupo\s+de\s+trabalho\b",
        r"\bescolha\s+da\s+banca\b",
        r"\bcontratacao\s+(?:da\s+|de\s+)?banca\b",
        r"\btermo\s+de\s+referencia\b",
    ]
    if any(re.search(p, text) for p in comissao_patterns):
        return "Comissão formada"

    # 3. Autorizado
    autorizado_patterns = [
        r"\bautorizad[oa]s?\b",
        r"\bautorizacao\b",
        r"\bautoriza\s+(?:novo\s+)?concurso\b",
        r"\brecebe\s+aval\b",
        r"\baval\s+para\s+(?:novo\s+)?concurso\b",
    ]
    if any(re.search(p, text) for p in autorizado_patterns):
        return "Autorizado"

    # 4. Rumor / Em estudo
    estudo_patterns = [
        r"\bem\s+estudos?\b",
        r"\bestudo\s+tecnico\b",
        r"\bestuda\s+(?:novo\s+|realizar\s+)?concurso\b",
        r"\bem\s+analise\b",
        r"\banalisa\s+(?:novo\s+)?concurso\b",
        r"\bavalia\s+(?:novo\s+)?concurso\b",
        r"\bpode\s+abrir\b",
        r"\bpode\s+ter\b",
        r"\bsolicita\s+(?:novo\s+)?concurso\b",
        r"\bconfirma\s+pedido\b",
        r"\bpedido\s+de\s+(?:concurso|\d+)\b",
        r"\bpede\s+(?:novo\s+)?concurso\b",
        r"\brumor\b",
        r"\btramitacao\b",
    ]
    if any(re.search(p, text) for p in estudo_patterns):
        return "Rumor / Em estudo"

    # 5. Previsto
    return "Previsto"


def estimate_window(estagio: str, title: str, summary: str) -> str:
    """Estima janela temporal conservadora sem prometer data exata."""
    text = av.normalize_text(f"{title} {summary}")

    if estagio == "Banca definida":
        return "Próximos 6 meses"
    if estagio == "Comissão formada":
        return "Próximos 6 meses"
    if estagio == "Autorizado":
        if re.search(r"\b(iminente|em\s+breve|proximo\s+semestre|1o\s+semestre)\b", text):
            return "Próximos 6 meses"
        return "6 a 12 meses"
    if estagio == "Previsto":
        if re.search(r"\b(iminente|em\s+breve|ainda\s+em\s+2026|esta\s+semana)\b", text):
            return "Próximos 6 meses"
        if re.search(r"\b(loa|orcamento|2027|2028|proximo\s+ano|previsto)\b", text):
            return "6 a 12 meses"
        return "Sem data definida"
    return "Sem data definida"


def extract_radar_location(title: str, summary: str, source: str) -> tuple[str, str]:
    """
    Identifica (uf, cidade) para registros do Radar.
    Retorna uf como sigla (ex: 'BA'), 'Nacional' ou 'Indefinida'.
    """
    raw = f"{title} {summary}"
    if re.search(r"\bBH\b", raw):
        return "MG", "Belo Horizonte"

    uf_raw, _estado, cidade = av.extract_location(title, summary, source)

    if not uf_raw:
        m = re.search(
            rf"\b(?:SEDS|SEDUC|Seduc|SES|SESA|SESAU|SME|SMED|Bombeiros?|CBM|TJ|MP|DPE|CRP|Unificado|TRT|TRF)[ -]({av._UF_ALT})\b",
            raw,
        )
        if m and m.group(1) in av._UF_SET:
            uf_raw = m.group(1)

    if not uf_raw:
        m2 = re.search(
            rf"\b({av._UF_ALT})(?=\s*(?::|202[6-9]|tem\b|previsto\b|autorizado\b|unificado\b))",
            raw,
        )
        if m2 and m2.group(1) in av._UF_SET:
            uf_raw = m2.group(1)

    if not uf_raw and re.search(r"\bconcurso\s+psicologia\b", raw, flags=re.IGNORECASE):
        uf_raw = "NACIONAL"

    # Limpa eventuais sufixos de secretaria colados ao nome da cidade (ex: "Pelotas Saúde" -> "Pelotas")
    if cidade:
        cidade = re.sub(r"\s+(?:Sa[uú]de|Educa[cç][aã]o)$", "", cidade, flags=re.IGNORECASE).strip()

    if uf_raw == "NACIONAL":
        return "Nacional", cidade
    if uf_raw in av.ESTADOS_BR:
        return uf_raw, cidade
    return "Indefinida", cidade


def extract_radar_orgao(title: str, source: str) -> str:
    """Extrai o órgão público citado em manchetes pré-edital (ex: TJ BA, MP PA, SMED BH, Bombeiros MT)."""
    org_pat = (
        rf"\b("
        rf"(?:TJ|MP|DPE|CBM|SES|SEDS|SEDUC|Seduc|CRP|TRT|TRF)[ -]?(?:{av._UF_ALT})"
        rf"|SMED\s+BH"
        rf"|Bombeiros?\s+(?:{av._UF_ALT})"
        rf"|Prefeitura(?:\s+Municipal)?(?:\s+de)?\s+[A-ZÀ-Ú][a-zà-ú'\-]+(?:\s+(?:d[aeo]s?|e|[A-ZÀ-Ú][a-zà-ú'\-]+)){{0,3}}"
        rf")\b"
    )
    m = re.search(org_pat, title)
    if m:
        org = re.sub(r"\s+", " ", m.group(1)).strip(" -–—,.;:")
        org = re.split(
            r"\s+(?:Prev[eê]|Prepara|Anuncia|Abre|Tem|Divulga|Publica)\b",
            org,
            maxsplit=1,
        )[0].strip(" -–—,.;:")
        org = re.sub(rf"^(Prefeitura.+?)\s+(?:{av._UF_ALT})$", r"\1", org).strip()
        return org

    org = av.extract_orgao(title, source)
    if org == source:
        m_city_saude = re.search(
            r"\bConcurso\s+([A-ZÀ-Ú][a-zà-ú'\-]+(?:\s+[A-ZÀ-Ú][a-zà-ú'\-]+)?\s+Sa[uú]de)\b",
            title,
        )
        if m_city_saude:
            return m_city_saude.group(1)
        if re.search(r"\bbombeiros?\b", title, flags=re.IGNORECASE):
            return "Corpo de Bombeiros"
        if re.search(r"\bconcursos?\s+sa[uú]de\b", title, flags=re.IGNORECASE):
            return "Área da Saúde (Panorama)"
        if re.search(r"\bconcurso\s+psicologia\b", title, flags=re.IGNORECASE):
            return "Panorama Nacional de Psicologia"
    return org


def build_honest_summary(raw_summary: str, estagio: str, orgao: str, fonte: str) -> str:
    """Usa o resumo da matéria quando útil ou gera nota curta e honesta sem prometer data exata."""
    if raw_summary and len(raw_summary) >= 35:
        return raw_summary

    stage_notes = {
        "Banca definida": (
            f"Matéria repercutida por {fonte} aponta definição ou contratação de banca ligada a {orgao}. "
            "Ainda não há garantia de data de publicação — leia a fonte para conferir o andamento."
        ),
        "Comissão formada": (
            f"Movimentação interna ({estagio.lower()}) reportada por {fonte} para {orgao}. "
            "O edital ainda não foi lançado; acompanhe pela fonte original."
        ),
        "Autorizado": (
            f"Sinal de autorização pré-edital ligada a {orgao}, segundo {fonte}. "
            "Inscrições ainda não abertas — consulte a fonte para ver cargos e critérios previstos."
        ),
        "Previsto": (
            f"Previsão de novo certame envolvendo {orgao}, divulgada por {fonte}. "
            "Não há edital publicado nem garantia de data."
        ),
        "Rumor / Em estudo": (
            f"Estudo ou pedido preliminar noticiado por {fonte} envolvendo {orgao}. "
            "Fase inicial sem confirmação de edital ou calendário."
        ),
    }
    return stage_notes.get(
        estagio,
        f"Sinal pré-edital repercutido por {fonte}. Leia na fonte original para acompanhar.",
    )


def normalize_link(link: str) -> str:
    """Normaliza URL para deduplicação."""
    try:
        parsed = urllib.parse.urlsplit(link.strip())
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
    except ValueError:
        return link.strip()


def load_open_jobs_signatures(path: Path) -> tuple[set[str], set[str]]:
    """Carrega IDs e links de data/vagas.json para não duplicar editais já abertos."""
    if not path.exists():
        return set(), set()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        ids = {item["id"] for item in payload.get("vagas", []) if item.get("id")}
        links = {
            normalize_link(item["link"])
            for item in payload.get("vagas", [])
            if item.get("link")
        }
        return ids, links
    except (OSError, json.JSONDecodeError):
        return set(), set()


def parse_radar_rss(
    xml_bytes: bytes,
    now: datetime,
    open_ids: set[str],
    open_links: set[str],
    require_bombeiros_or_psi: bool,
) -> list[dict[str, Any]]:
    """Interpreta XML RSS e retorna sinais pré-edital válidos."""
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
        if not title:
            continue

        raw_summary = av.clean_summary(raw_desc, title, source)
        if not is_radar_candidate(title, raw_summary, source, require_bombeiros_or_psi):
            continue

        pub_dt = av.parse_pub_date(pub_date_raw)
        if pub_dt < cutoff:
            continue
        if pub_dt > now + timedelta(days=1):
            pub_dt = now

        dedup_id = av.make_dedup_key(title)
        norm_link = normalize_link(link)
        if dedup_id in open_ids or norm_link in open_links:
            continue

        uf, cidade = extract_radar_location(title, raw_summary, source)
        orgao = extract_radar_orgao(title, source)
        estagio = classify_stage(title, raw_summary)
        janela = estimate_window(estagio, title, raw_summary)
        fonte = source or "Google News"
        resumo = build_honest_summary(raw_summary, estagio, orgao, fonte)

        items.append(
            {
                "id": dedup_id,
                "titulo": title,
                "orgao": orgao,
                "fonte": fonte,
                "uf": uf,
                "cidade": cidade,
                "estagio": estagio,
                "janela_estimada": janela,
                "data_publicacao": pub_dt.isoformat(),
                "link": link,
                "resumo": resumo,
            }
        )

    return items


def load_existing_futuras(path: Path) -> list[dict[str, Any]]:
    """Carrega registros existentes em data/futuras.json."""
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        items = payload.get("futuras", [])
        return items if isinstance(items, list) else []
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[AVISO] Não foi possível ler {path}: {exc}", file=sys.stderr)
        return []


def merge_and_prune_futuras(
    existing: list[dict[str, Any]],
    collected: list[dict[str, Any]],
    now: datetime,
    open_ids: set[str],
    open_links: set[str],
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
        if iid in open_ids or (nlink and nlink in open_links):
            continue
        if not is_radar_candidate(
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
    return ordered[:MAX_FUTURAS]


def build_payload(
    futuras: list[dict[str, Any]],
    now: datetime,
    feeds_ok: int,
) -> dict[str, Any]:
    """Monta a estrutura final de data/futuras.json."""
    por_estagio = Counter(f.get("estagio", "Previsto") for f in futuras)
    por_uf = Counter(f.get("uf", "Indefinida") for f in futuras)

    return {
        "atualizado_em": now.isoformat(),
        "total_futuras": len(futuras),
        "dias_retencao": RETENTION_DAYS,
        "feeds_consultados": len(RADAR_QUERIES),
        "feeds_com_sucesso": feeds_ok,
        "estatisticas": {
            "por_estagio": {
                k: por_estagio.get(k, 0)
                for k in ESTAGIOS_ORDEM
                if por_estagio.get(k, 0) > 0
            },
            "por_uf": dict(sorted(por_uf.items())),
        },
        "futuras": futuras,
    }


def main() -> int:
    now = datetime.now(BRT).replace(microsecond=0)
    print(
        f"PsicoVagas BR (Radar) — Iniciando atualização em "
        f"{now.strftime('%d/%m/%Y %H:%M:%S')} (BRT)"
    )

    open_ids, open_links = load_open_jobs_signatures(VAGAS_ABERTAS_FILE)
    existing = load_existing_futuras(OUTPUT_FILE)
    collected: list[dict[str, Any]] = []
    feeds_ok = 0

    for idx, (query, req_topic) in enumerate(RADAR_QUERIES, start=1):
        print(f"  [{idx}/{len(RADAR_QUERIES)}] Consultando: {query}")
        xml_bytes = av.fetch_rss_feed(query)
        if xml_bytes:
            feeds_ok += 1
            parsed = parse_radar_rss(xml_bytes, now, open_ids, open_links, req_topic)
            print(f"      -> {len(parsed)} sinal(is) pré-edital encontrado(s)")
            collected.extend(parsed)
        if idx < len(RADAR_QUERIES):
            time.sleep(0.35)

    if feeds_ok == 0:
        print(
            "[ERRO] Nenhum feed RSS pôde ser consultado. Verifique a conexão com a internet.",
            file=sys.stderr,
        )
        return 1

    futuras = merge_and_prune_futuras(existing, collected, now, open_ids, open_links)
    payload = build_payload(futuras, now, feeds_ok)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(
        f"Concluído! {len(futuras)} registros do Radar salvos em {OUTPUT_FILE} "
        f"({feeds_ok}/{len(RADAR_QUERIES)} feeds consultados com sucesso)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
