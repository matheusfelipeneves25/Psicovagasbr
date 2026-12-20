#!/usr/bin/env python3
"""
PsicoVagas BR — Coletor automático de vagas de Psicologia via Google News RSS.

Utiliza apenas bibliotecas padrão do Python para coletar editais, concursos,
processos seletivos, vagas CLT/PJ e residências/estágios em Psicologia no Brasil,
classificar automaticamente UF, cidade, órgão e tipo, deduplicar com o histórico
e salvar em data/vagas.json.
"""

from __future__ import annotations

import email.utils
import hashlib
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Fuso horário de Brasília (UTC-3)
BRT = timezone(timedelta(hours=-3))

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_FILE = DATA_DIR / "vagas.json"

RSS_BASE_URL = "https://news.google.com/rss/search"
USER_AGENT = (
    "Mozilla/5.0 (compatible; PsicoVagasBR/1.0; +https://github.com/psicovagas-br)"
)
REQUEST_TIMEOUT_SECONDS = 20
RETENTION_DAYS = 45
MAX_VAGAS = 300

# Consultas configuradas para cobertura nacional, estadual e de prefeituras do interior.
# Usamos combinações booleanas flexíveis (sem colar "concurso" e "psicólogo" nas mesmas aspas)
# para capturar manchetes reais como "Prefeitura de X abre concurso com vagas para psicólogo".
SEARCH_QUERIES: list[str] = [
    'concurso (psicólogo OR psicóloga OR psicologia) when:30d',
    '"processo seletivo" (psicólogo OR psicóloga OR psicologia) when:30d',
    '(vaga OR vagas) (psicólogo OR psicóloga OR psicologia) when:30d',
    '(residência OR estágio OR estagiário) psicologia when:30d',
    '(concurso OR "processo seletivo" OR vaga OR edital OR seleção OR REDA) (psicólogo OR psicologia) (Bahia OR Salvador OR "Feira de Santana" OR "Vitória da Conquista" OR "Cruz das Almas" OR SESAB OR "CRP-03") when:30d',
    '("processo seletivo" OR concurso) (psicólogo OR psicologia) prefeitura when:30d',
    '(edital OR seleção OR REDA OR PSS) (psicólogo OR psicologia) when:30d',
    '(vaga OR concurso OR seleção) (psicólogo OR psicologia) (hospital OR saúde OR bombeiro OR esporte OR CAPS OR CRAS) when:30d',
    '(concurso OR "processo seletivo") (psicólogo OR psicologia) (Pernambuco OR Ceará OR Sergipe OR Alagoas OR Paraíba OR Maranhão OR Piauí OR "Rio Grande do Norte") when:30d',
    '(concurso OR "processo seletivo") (psicólogo OR psicologia) ("São Paulo" OR "Minas Gerais" OR "Rio de Janeiro" OR "Espírito Santo") when:30d',
    '(concurso OR "processo seletivo") (psicólogo OR psicologia) (Paraná OR "Santa Catarina" OR "Rio Grande do Sul") when:30d',
    '(concurso OR "processo seletivo") (psicólogo OR psicologia) (Goiás OR "Distrito Federal" OR "Mato Grosso" OR Pará OR Amazonas OR Tocantins) when:30d',
]

ESTADOS_BR: dict[str, str] = {
    "AC": "Acre",
    "AL": "Alagoas",
    "AP": "Amapá",
    "AM": "Amazonas",
    "BA": "Bahia",
    "CE": "Ceará",
    "DF": "Distrito Federal",
    "ES": "Espírito Santo",
    "GO": "Goiás",
    "MA": "Maranhão",
    "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais",
    "PA": "Pará",
    "PB": "Paraíba",
    "PR": "Paraná",
    "PE": "Pernambuco",
    "PI": "Piauí",
    "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul",
    "RO": "Rondônia",
    "RR": "Roraima",
    "SC": "Santa Catarina",
    "SP": "São Paulo",
    "SE": "Sergipe",
    "TO": "Tocantins",
}

# Gentílicos e termos inequívocos ligados a estados
GENTILICOS_UF: dict[str, str] = {
    "acreano": "AC",
    "alagoano": "AL",
    "amapaense": "AP",
    "amazonense": "AM",
    "baiano": "BA",
    "baiana": "BA",
    "cearense": "CE",
    "brasiliense": "DF",
    "capixaba": "ES",
    "goiano": "GO",
    "goiana": "GO",
    "maranhense": "MA",
    "mato-grossense": "MT",
    "sul-mato-grossense": "MS",
    "mineiro": "MG",
    "mineira": "MG",
    "paraense": "PA",
    "paraibano": "PB",
    "paraibana": "PB",
    "paranaense": "PR",
    "pernambucano": "PE",
    "pernambucana": "PE",
    "piauiense": "PI",
    "fluminense": "RJ",
    "carioca": "RJ",
    "potiguar": "RN",
    "gaucho": "RS",
    "gaucha": "RS",
    "rondoniense": "RO",
    "roraimense": "RR",
    "catarinense": "SC",
    "paulista": "SP",
    "paulistano": "SP",
    "sergipano": "SE",
    "sergipana": "SE",
    "tocantinense": "TO",
}

# Instituições/siglas estaduais fortes (case-sensitive no texto original)
INSTITUICOES_UF: dict[str, str] = {
    "SESAB": "BA",
    "UFBA": "BA",
    "UFRB": "BA",
    "UNEB": "BA",
    "UEFS": "BA",
    "UESB": "BA",
    "UESC": "BA",
    "UFOB": "BA",
    "UFSB": "BA",
    "IFBA": "BA",
    "IF Baiano": "BA",
    "EMBASA": "BA",
    "USP": "SP",
    "UNESP": "SP",
    "UNICAMP": "SP",
    "UFSCar": "SP",
    "UNIFESP": "SP",
    "FUVEST": "SP",
    "UFRJ": "RJ",
    "UERJ": "RJ",
    "UFF": "RJ",
    "UNIRIO": "RJ",
    "UFMG": "MG",
    "UFJF": "MG",
    "UFU": "MG",
    "UFV": "MG",
    "UFLA": "MG",
    "UFSJ": "MG",
    "FHEMIG": "MG",
    "UFPE": "PE",
    "UPE": "PE",
    "UFRPE": "PE",
    "UFC": "CE",
    "UECE": "CE",
    "URCA": "CE",
    "UVA": "CE",
    "UFPR": "PR",
    "UEL": "PR",
    "UEM": "PR",
    "UEPG": "PR",
    "UNIOESTE": "PR",
    "UFRGS": "RS",
    "UFSM": "RS",
    "UFPel": "RS",
    "FURG": "RS",
    "UFSC": "SC",
    "UDESC": "SC",
    "UFG": "GO",
    "UEG": "GO",
    "UnB": "DF",
    "GDF": "DF",
    "SES-DF": "DF",
    "UFES": "ES",
    "UFPA": "PA",
    "UEPA": "PA",
    "UFAM": "AM",
    "UEA": "AM",
    "UFPB": "PB",
    "UEPB": "PB",
    "UFRN": "RN",
    "UERN": "RN",
    "UFAL": "AL",
    "UNCISAL": "AL",
    "UFS": "SE",
    "UFMA": "MA",
    "UEMA": "MA",
    "UFPI": "PI",
    "UESPI": "PI",
    "UFMT": "MT",
    "UNEMAT": "MT",
    "UFMS": "MS",
    "UEMS": "MS",
    "UFAC": "AC",
    "UNIR": "RO",
    "UFRR": "RR",
    "UNIFAP": "AP",
    "UFT": "TO",
    "ISGH": "CE",
    "FAMESP": "SP",
    "UNC": "SC",
}

# Conselhos Regionais de Psicologia (CRP) -> UF sede
CRP_REGIAO_UF: dict[str, str] = {
    "01": "DF",
    "1": "DF",
    "02": "PE",
    "2": "PE",
    "03": "BA",
    "3": "BA",
    "04": "MG",
    "4": "MG",
    "05": "RJ",
    "5": "RJ",
    "06": "SP",
    "6": "SP",
    "07": "RS",
    "7": "RS",
    "08": "PR",
    "8": "PR",
    "09": "GO",
    "9": "GO",
    "10": "PA",
    "11": "CE",
    "12": "SC",
    "13": "PB",
    "14": "MS",
    "15": "AL",
    "16": "ES",
    "17": "RN",
    "18": "MT",
    "19": "SE",
    "20": "AM",
    "21": "PI",
    "22": "MA",
    "23": "TO",
    "24": "RO",
}

# Cidades conhecidas -> UF (capitais + cidades polo + ampla cobertura da Bahia e interior)
# Evita nomes que colidem com palavras comuns (ex: "Natal" é tratado com regra própria).
CIDADES_CONHECIDAS: dict[str, str] = {
    # Bahia (capital + principais municípios do interior)
    "Salvador": "BA",
    "Feira de Santana": "BA",
    "Vitória da Conquista": "BA",
    "Camaçari": "BA",
    "Juazeiro": "BA",
    "Lauro de Freitas": "BA",
    "Itabuna": "BA",
    "Ilhéus": "BA",
    "Porto Seguro": "BA",
    "Barreiras": "BA",
    "Jequié": "BA",
    "Alagoinhas": "BA",
    "Teixeira de Freitas": "BA",
    "Simões Filho": "BA",
    "Paulo Afonso": "BA",
    "Eunápolis": "BA",
    "Luís Eduardo Magalhães": "BA",
    "Santo Antônio de Jesus": "BA",
    "Valença": "BA",
    "Candeias": "BA",
    "Guanambi": "BA",
    "Jacobina": "BA",
    "Serrinha": "BA",
    "Senhor do Bonfim": "BA",
    "Dias d'Ávila": "BA",
    "Itapetinga": "BA",
    "Irecê": "BA",
    "Campo Formoso": "BA",
    "Casa Nova": "BA",
    "Brumado": "BA",
    "Bom Jesus da Lapa": "BA",
    "Conceição do Coité": "BA",
    "Cruz das Almas": "BA",
    "Euclides da Cunha": "BA",
    "Santo Amaro": "BA",
    "Itaberaba": "BA",
    "Catu": "BA",
    "Jaguaquara": "BA",
    "Santo Estêvão": "BA",
    "Ribeira do Pombal": "BA",
    "Caetité": "BA",
    "Mata de São João": "BA",
    "Ipiaú": "BA",
    "São Sebastião do Passé": "BA",
    "Poções": "BA",
    "Seabra": "BA",
    "Tucano": "BA",
    "Amargosa": "BA",
    "Cachoeira": "BA",
    "São Francisco do Conde": "BA",
    "Santa Maria da Vitória": "BA",
    "Xique-Xique": "BA",
    "Livramento de Nossa Senhora": "BA",
    "Monte Santo": "BA",
    "Remanso": "BA",
    "Itamaraju": "BA",
    "Mucuri": "BA",
    "Pojuca": "BA",
    "Itaparica": "BA",
    "Maragogipe": "BA",
    "Muritiba": "BA",
    "Conceição do Almeida": "BA",
    "São Félix": "BA",
    "Governador Mangabeira": "BA",
    "Sapeaçu": "BA",
    "Castro Alves": "BA",
    "Gandu": "BA",
    "Camamu": "BA",
    "Ubaitaba": "BA",
    "Ibicaraí": "BA",
    "Coaraci": "BA",
    "Canavieiras": "BA",
    "Belmonte": "BA",
    "Itabela": "BA",
    "Guaratinga": "BA",
    "Medeiros Neto": "BA",
    "Caravelas": "BA",
    "Alcobaça": "BA",
    "Riachão do Jacuípe": "BA",
    "Capim Grosso": "BA",
    "Ipirá": "BA",
    "Ruy Barbosa": "BA",
    "Morro do Chapéu": "BA",
    "Miguel Calmon": "BA",
    "Macaúbas": "BA",
    "Paramirim": "BA",
    "Barra do Choça": "BA",
    "Cândido Sales": "BA",
    "Correntina": "BA",
    "São Desidério": "BA",
    "Formosa do Rio Preto": "BA",
    "Riacho de Santana": "BA",
    "Paratinga": "BA",
    "Cícero Dantas": "BA",
    "Jeremoabo": "BA",
    "Inhambupe": "BA",
    "Esplanada": "BA",
    # Capitais e grandes cidades — Nordeste
    "Recife": "PE",
    "Jaboatão dos Guararapes": "PE",
    "Olinda": "PE",
    "Caruaru": "PE",
    "Petrolina": "PE",
    "Cabo de Santo Agostinho": "PE",
    "Garanhuns": "PE",
    "Vitória de Santo Antão": "PE",
    "Fortaleza": "CE",
    "Caucaia": "CE",
    "Juazeiro do Norte": "CE",
    "Maracanaú": "CE",
    "Sobral": "CE",
    "Crato": "CE",
    "Quiterianópolis": "CE",
    "Maceió": "AL",
    "Arapiraca": "AL",
    "Aracaju": "SE",
    "Nossa Senhora do Socorro": "SE",
    "Lagarto": "SE",
    "Itabaiana": "SE",
    "João Pessoa": "PB",
    "Campina Grande": "PB",
    "Mossoró": "RN",
    "Parnamirim": "RN",
    "São Luís": "MA",
    "Imperatriz": "MA",
    "Timon": "MA",
    "Teresina": "PI",
    "Parnaíba": "PI",
    "Picos": "PI",
    # Sudeste
    "Guarulhos": "SP",
    "Campinas": "SP",
    "São Bernardo do Campo": "SP",
    "Santo André": "SP",
    "Osasco": "SP",
    "Sorocaba": "SP",
    "Ribeirão Preto": "SP",
    "São José dos Campos": "SP",
    "São José do Rio Preto": "SP",
    "Santos": "SP",
    "Mogi das Cruzes": "SP",
    "Diadema": "SP",
    "Jundiaí": "SP",
    "Piracicaba": "SP",
    "Carapicuíba": "SP",
    "Bauru": "SP",
    "Itaquaquecetuba": "SP",
    "São Vicente": "SP",
    "Franca": "SP",
    "Praia Grande": "SP",
    "Guarujá": "SP",
    "Taubaté": "SP",
    "Limeira": "SP",
    "Suzano": "SP",
    "Taboão da Serra": "SP",
    "Sumaré": "SP",
    "Barueri": "SP",
    "Embu das Artes": "SP",
    "Indaiatuba": "SP",
    "Cotia": "SP",
    "Americana": "SP",
    "Marília": "SP",
    "Araraquara": "SP",
    "Presidente Prudente": "SP",
    "Araçatuba": "SP",
    "São Carlos": "SP",
    "Belo Horizonte": "MG",
    "Uberlândia": "MG",
    "Contagem": "MG",
    "Juiz de Fora": "MG",
    "Betim": "MG",
    "Montes Claros": "MG",
    "Ribeirão das Neves": "MG",
    "Uberaba": "MG",
    "Governador Valadares": "MG",
    "Ipatinga": "MG",
    "Sete Lagoas": "MG",
    "Divinópolis": "MG",
    "Santa Luzia": "MG",
    "Ibirité": "MG",
    "Poços de Caldas": "MG",
    "Patos de Minas": "MG",
    "Pouso Alegre": "MG",
    "Teófilo Otoni": "MG",
    "Barbacena": "MG",
    "Varginha": "MG",
    "Conselheiro Lafaiete": "MG",
    "Ouro Preto": "MG",
    "Timóteo": "MG",
    "Leopoldina": "MG",
    "Niterói": "RJ",
    "São Gonçalo": "RJ",
    "Duque de Caxias": "RJ",
    "Nova Iguaçu": "RJ",
    "Campos dos Goytacazes": "RJ",
    "Belford Roxo": "RJ",
    "São João de Meriti": "RJ",
    "Petrópolis": "RJ",
    "Volta Redonda": "RJ",
    "Macaé": "RJ",
    "Magé": "RJ",
    "Itaboraí": "RJ",
    "Cabo Frio": "RJ",
    "Angra dos Reis": "RJ",
    "Nova Friburgo": "RJ",
    "Teresópolis": "RJ",
    "Barra Mansa": "RJ",
    "Resende": "RJ",
    "Vitória": "ES",
    "Vila Velha": "ES",
    "Cariacica": "ES",
    "Cachoeiro de Itapemirim": "ES",
    "Linhares": "ES",
    "Colatina": "ES",
    "Guarapari": "ES",
    # Sul
    "Curitiba": "PR",
    "Londrina": "PR",
    "Maringá": "PR",
    "Ponta Grossa": "PR",
    "Cascavel": "PR",
    "São José dos Pinhais": "PR",
    "Foz do Iguaçu": "PR",
    "Guarapuava": "PR",
    "Paranaguá": "PR",
    "Araucária": "PR",
    "Toledo": "PR",
    "Apucarana": "PR",
    "Florianópolis": "SC",
    "Joinville": "SC",
    "Blumenau": "SC",
    "Chapecó": "SC",
    "Itajaí": "SC",
    "Criciúma": "SC",
    "Jaraguá do Sul": "SC",
    "Palhoça": "SC",
    "Lages": "SC",
    "Mafra": "SC",
    "Jaguaruna": "SC",
    "Lindóia do Sul": "SC",
    "Balneário Camboriú": "SC",
    "Brusque": "SC",
    "Tubarão": "SC",
    "Porto Alegre": "RS",
    "Caxias do Sul": "RS",
    "Canoas": "RS",
    "Pelotas": "RS",
    "Gravataí": "RS",
    "Viamão": "RS",
    "Novo Hamburgo": "RS",
    "São Leopoldo": "RS",
    "Alvorada": "RS",
    "Passo Fundo": "RS",
    "Sapucaia do Sul": "RS",
    "Uruguaiana": "RS",
    "Santa Cruz do Sul": "RS",
    "Bagé": "RS",
    "Bento Gonçalves": "RS",
    # Centro-Oeste
    "Brasília": "DF",
    "Goiânia": "GO",
    "Aparecida de Goiânia": "GO",
    "Anápolis": "GO",
    "Rio Verde": "GO",
    "Águas Lindas de Goiás": "GO",
    "Luziânia": "GO",
    "Valparaíso de Goiás": "GO",
    "Senador Canedo": "GO",
    "Trindade": "GO",
    "Itumbiara": "GO",
    "Jataí": "GO",
    "Catalão": "GO",
    "Cuiabá": "MT",
    "Várzea Grande": "MT",
    "Rondonópolis": "MT",
    "Sinop": "MT",
    "Tangará da Serra": "MT",
    "Cáceres": "MT",
    "Sorriso": "MT",
    "Aripuanã": "MT",
    "Dom Aquino": "MT",
    "Juruena": "MT",
    "Campo Grande": "MS",
    "Dourados": "MS",
    "Três Lagoas": "MS",
    "Corumbá": "MS",
    "Ponta Porã": "MS",
    "Ladário": "MS",
    # Norte
    "Belém": "PA",
    "Ananindeua": "PA",
    "Santarém": "PA",
    "Marabá": "PA",
    "Parauapebas": "PA",
    "Castanhal": "PA",
    "Abaetetuba": "PA",
    "Manaus": "AM",
    "Parintins": "AM",
    "Itacoatiara": "AM",
    "Manacapuru": "AM",
    "Porto Velho": "RO",
    "Ji-Paraná": "RO",
    "Ariquemes": "RO",
    "Vilhena": "RO",
    "Rio Branco": "AC",
    "Cruzeiro do Sul": "AC",
    "Macapá": "AP",
    "Boa Vista": "RR",
    "Palmas": "TO",
    "Araguaína": "TO",
    "Gurupi": "TO",
}

# Nomes que nunca devem ser extraídos como nome de cidade via regex genérico
CITY_STOPWORDS = {
    "concurso",
    "concursos",
    "processo",
    "seletivo",
    "selecao",
    "vaga",
    "vagas",
    "edital",
    "editais",
    "psicologo",
    "psicologa",
    "psicologia",
    "prefeitura",
    "prefeituras",
    "camara",
    "governo",
    "estado",
    "municipio",
    "municipios",
    "brasil",
    "nacional",
    "federal",
    "estadual",
    "municipal",
    "saude",
    "educacao",
    "assistencia",
    "social",
    "hospital",
    "clinica",
    "universidade",
    "instituto",
    "secretaria",
    "ministerio",
    "tribunal",
    "defensoria",
    "conselho",
    "residencia",
    "estagio",
    "emprego",
    "empregos",
    "trabalho",
    "inscricoes",
    "inscricao",
    "salario",
    "salarios",
    "remuneracao",
    "cargo",
    "cargos",
    "area",
    "nivel",
    "superior",
    "medio",
    "tecnico",
    "temporario",
    "efetivo",
    "cadastro",
    "reserva",
    "publico",
    "publica",
    "abertas",
    "abertos",
    "abre",
    "abrem",
    "lanca",
    "divulga",
    "publica",
    "confira",
    "veja",
    "saiba",
    "como",
    "hoje",
    "agora",
    "ultima",
    "ultimas",
    "noticias",
    "folha",
    "correio",
    "diario",
    "jornal",
    "portal",
    "g1",
    "uol",
    "terra",
    "estadao",
    "globo",
    "agencia",
    "bombeiros",
    "policia",
    "exercito",
    "marinha",
    "aeronautica",
    "esporte",
    "cultura",
    "justica",
    "fazenda",
    "planejamento",
    "administracao",
    "gestao",
    "desenvolvimento",
    "meio ambiente",
    "seguranca",
    "interior",
    "capital",
    "regiao",
    "metropolitana",
}

# Palavras institucionais/de cargo que invalidam um candidato a nome de cidade
CITY_FORBIDDEN_TOKENS = {
    "concurso",
    "concursos",
    "processo",
    "seletivo",
    "selecao",
    "vaga",
    "vagas",
    "edital",
    "psicologo",
    "psicologa",
    "psicologos",
    "psicologia",
    "prefeitura",
    "camara",
    "governo",
    "hospital",
    "clinica",
    "casa",
    "lar",
    "instituto",
    "fundacao",
    "consorcio",
    "universidade",
    "faculdade",
    "escola",
    "secretaria",
    "ministerio",
    "tribunal",
    "defensoria",
    "conselho",
    "associacao",
    "residencia",
    "estagio",
    "emprego",
    "professor",
    "assistente",
    "medico",
    "enfermeiro",
    "fisioterapeuta",
    "auxiliar",
    "cargo",
    "cargos",
    "salario",
    "inscricoes",
    "bombeiro",
    "bombeiros",
    "seduc",
    "seds",
    "smed",
    "unificado",
    "saude",
    "educacao",
}

NATIONAL_INDICATORS = [
    "todo o brasil",
    "todo o pais",
    "ambito nacional",
    "escala nacional",
    "concurso nacional",
    "nacional unificado",
    "cnu",
    "ebserh",
    "inss",
    "ibge",
    "correios",
    "policia federal",
    "prf",
    "exercito brasileiro",
    "marinha do brasil",
    "forca aerea",
    "aeronautica",
    "fiocruz",
    "banco do brasil",
    "caixa economica",
    "ministerio da saude",
    "ministerio publico da uniao",
    "mpu",
    "petrobras",
    "rede sarah",
]

POSITIVE_JOB_PATTERNS = [
    r"\bconcurso[s]?\b",
    r"\bprocesso[s]?\s+seletivo[s]?\b",
    r"\bseletivo[s]?\b",
    r"\bsele[cç][aã]o\b",
    r"\bvaga[s]?\b",
    r"\bedital\b",
    r"\beditais\b",
    r"\binscri[cç][oõ]e?s?\b",
    r"\bcertame[s]?\b",
    r"\bcontrata[cç][aã]o\b",
    r"\bcontrata[rm]?\b",
    r"\bemprego[s]?\b",
    r"\boportunidade[s]?\b",
    r"\bresid[eê]ncia\b",
    r"\best[aá]gio[s]?\b",
    r"\bestagi[aá]ri[oa]s?\b",
    r"\btrainee\b",
    r"\bpss\b",
    r"\breda\b",
    r"\bchamamento\b",
    r"\bcredenciamento\b",
    r"\bcadastro\s+reserva\b",
    r"\brecrutamento\b",
    r"\bcurr[ií]culo[s]?\b",
]

NEGATIVE_NOISE_PATTERNS = [
    r"\bhor[oó]scopo\b",
    r"\bnovela\b",
    r"\bbbb\s*\d*\b",
    r"\bbig brother\b",
    r"\bfutebol\b.*\bgol\b",
    r"\bassassinat[oa]\b",
    r"\bhomic[ií]dio\b",
    r"\bestupr[oa]\b",
    r"\bpreso\s+por\b",
    r"\bpresa\s+por\b",
    r"\bcrime\b",
    r"\bmorreu\b",
    r"\bfaleceu\b",
]

# Padrões de admissão acadêmica/cursos ou notícias fora de escopo (não são vagas de trabalho/edital profissional)
ACADEMIC_OR_NON_JOB_PATTERNS = [
    r"\bsisu\b",
    r"\bvestibular\b",
    r"\benem\b",
    r"\bmestrado\b",
    r"\bdoutorado\b",
    r"\bpos[- ]graduacao\b",
    r"\bcurso(?:\s+presencial)?\s+de\s+psicologia\b",
    r"\bvagas?\s+anuais\b",
    r"\bselecao\s+para\s+graduados\b.*\bcursos?\b",
    r"\bartigo\s+cientifico\b",
    r"\bdiscriminacao\s+salarial\b",
    r"\buniversidad\s+nacional\b",
    r"\bplaza\s+de\s+la\s+memoria\b",
]

FOREIGN_SOURCES = {
    "jm madeira",
    "universidad nacional de rosario",
    "observador",
    "publico",
    "dn",
    "jornal de noticias",
    "correio da manha",
}


def normalize_text(text: str) -> str:
    """Remove acentos e converte para minúsculas para comparação."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", ascii_text).strip().lower()


def strip_html(raw: str) -> str:
    """Remove tags HTML e decodifica entidades."""
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_title(title: str, source: str) -> str:
    """Remove o sufixo '- Nome da Fonte' que o Google News acrescenta ao título."""
    cleaned = html.unescape(title or "").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if source:
        escaped = re.escape(source.strip())
        cleaned = re.sub(rf"\s*[-–—|]\s*{escaped}\s*$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip(" -–—|")


def clean_summary(description: str, title: str, source: str) -> str:
    """Extrai um resumo útil da descrição RSS, descartando duplicação pura do título."""
    text = strip_html(description)
    if not text:
        return ""

    if source:
        escaped = re.escape(source.strip())
        text = re.sub(rf"\s*{escaped}\s*$", "", text, flags=re.IGNORECASE).strip()

    norm_desc = normalize_text(text)
    norm_title = normalize_text(title)
    if not norm_desc or norm_desc == norm_title or norm_title.startswith(norm_desc):
        return ""
    if norm_desc.startswith(norm_title):
        remainder = text[len(title) :].strip(" -–—|:.,;")
        if len(remainder) < 25:
            return ""
        text = remainder

    if len(text) > 220:
        text = text[:217].rsplit(" ", 1)[0].rstrip(".,;:") + "..."
    return text


def parse_pub_date(pub_date_str: str | None) -> datetime:
    """Converte pubDate RSS (RFC 2822) para datetime no fuso de Brasília."""
    if pub_date_str:
        try:
            dt = email.utils.parsedate_to_datetime(pub_date_str.strip())
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(BRT)
        except (TypeError, ValueError):
            pass
    return datetime.now(BRT)


def is_relevant_job(title: str, summary: str, source: str = "") -> bool:
    """Verifica se a notícia/item é realmente uma oportunidade profissional de Psicologia no Brasil."""
    if source and normalize_text(source) in FOREIGN_SOURCES:
        return False

    combined = f"{title} {summary}"
    norm = normalize_text(combined)
    title_norm = normalize_text(title)

    # Descarta notícias acadêmicas (Sisu, vestibular, mestrado, lançamento de curso) e internacionais
    if any(re.search(pat, title_norm) for pat in ACADEMIC_OR_NON_JOB_PATTERNS):
        return False

    # Precisa mencionar psicologia / psicólogo(a)
    if not re.search(r"\b(?:neuro)?psicolog", norm):
        return False

    # Precisa conter algum indicador de vaga/seleção/concurso/estágio
    has_positive = any(re.search(pat, norm) for pat in POSITIVE_JOB_PATTERNS)
    if not has_positive:
        return False

    # Evita notícias que apenas mencionam "estágio" ou "experiência" sem abrir vaga/seleção
    if "estagio" in title_norm and not re.search(
        r"\b(vaga|vagas|selecao|seletivo|abre|abrem|abertas|abertos|inscric|edital|oportunidade|bolsa|concurso)\b",
        title_norm,
    ):
        return False

    # Descarta ruído claro (notícias policiais/entretenimento sem relação com edital)
    has_strong_title_job = bool(
        re.search(
            r"\b(concurso|processo seletivo|seletivo|edital|vagas?|resid[eê]ncia|est[aá]gio|sele[cç][aã]o|reda|pss)\b",
            title_norm,
        )
    )
    if not has_strong_title_job and any(
        re.search(pat, title_norm) for pat in NEGATIVE_NOISE_PATTERNS
    ):
        return False

    return True


def classify_type(title: str, summary: str) -> str:
    """Classifica a vaga em Concurso, Processo Seletivo, CLT/PJ ou Residência/Estágio."""
    t_norm = normalize_text(title)
    s_norm = normalize_text(summary)
    combined = f"{t_norm} {s_norm}"

    # 1. Residência / Estágio (prioridade quando aparece no título ou explicitamente)
    residencia_patterns = [
        r"\bresidencia\b",
        r"\bresidente[s]?\b",
        r"\bestagio[s]?\b",
        r"\bestagiari[oa]s?\b",
        r"\btrainee\b",
        r"\bbolsa[- ]auxilio\b",
    ]
    if any(re.search(p, t_norm) for p in residencia_patterns):
        return "Residência/Estágio"

    # 2. Processo Seletivo
    seletivo_patterns = [
        r"\bprocesso[s]?\s+seletivo[s]?\b",
        r"\bselecao\s+simplificada\b",
        r"\bselecao\s+publica\b",
        r"\bselecao\s+temporaria\b",
        r"\bseletivo\b",
        r"\bpss\b",
        r"\breda\b",
        r"\bcontratacao\s+temporaria\b",
        r"\bvagas?\s+temporarias?\b",
        r"\bchamamento\s+publico\b",
        r"\bcredenciamento\b",
    ]
    # 3. Concurso
    concurso_patterns = [
        r"\bconcurso[s]?\s+publico[s]?\b",
        r"\bconcurso[s]?\b",
        r"\bcertame[s]?\b",
        r"\bcargos?\s+efetivos?\b",
        r"\bestatutari[oa]\b",
    ]
    # 4. CLT/PJ
    clt_patterns = [
        r"\bclt\b",
        r"\bpj\b",
        r"\bvagas?\s+de\s+emprego\b",
        r"\boportunidade[s]?\s+de\s+emprego\b",
        r"\bemprego[s]?\b",
        r"\bcurriculo[s]?\b",
        r"\bhome\s+office\b",
        r"\btrabalho\s+remoto\b",
        r"\bcontrata(?:ndo)?\b",
        r"\bsine\b",
        r"\bsesc\b",
        r"\bsesi\b",
        r"\bsenac\b",
        r"\bsenai\b",
        r"\bclinica\b",
        r"\bempresa\b",
    ]

    scores = {
        "Residência/Estágio": 0,
        "Processo Seletivo": 0,
        "Concurso": 0,
        "CLT/PJ": 0,
    }

    for pat in residencia_patterns:
        if re.search(pat, s_norm):
            scores["Residência/Estágio"] += 2
    for pat in seletivo_patterns:
        if re.search(pat, t_norm):
            scores["Processo Seletivo"] += 4
        elif re.search(pat, s_norm):
            scores["Processo Seletivo"] += 2
    for pat in concurso_patterns:
        if re.search(pat, t_norm):
            scores["Concurso"] += 4
        elif re.search(pat, s_norm):
            scores["Concurso"] += 2
    for pat in clt_patterns:
        if re.search(pat, t_norm):
            scores["CLT/PJ"] += 3
        elif re.search(pat, s_norm):
            scores["CLT/PJ"] += 1

    # Desempate inteligente: se houver pontuação positiva, pega o maior
    best_type, best_score = max(scores.items(), key=lambda item: item[1])
    if best_score > 0:
        # Se Processo Seletivo empatar com Concurso, prioriza o que aparece primeiro no título
        if (
            scores["Processo Seletivo"] == scores["Concurso"]
            and scores["Concurso"] > 0
        ):
            if "seletivo" in t_norm or "reda" in t_norm or "pss" in t_norm:
                return "Processo Seletivo"
            return "Concurso"
        return best_type

    # Fallbacks contextuais
    if re.search(r"\b(prefeitura|governo|secretaria|ministerio|tribunal|ebserh|edital|selecao)\b", combined):
        return "Processo Seletivo"
    return "CLT/PJ"


# Pré-ordena cidades e estados por tamanho decrescente para evitar match parcial
_SORTED_CITIES = sorted(CIDADES_CONHECIDAS.items(), key=lambda x: len(x[0]), reverse=True)
_SORTED_STATES = sorted(ESTADOS_BR.items(), key=lambda x: len(x[1]), reverse=True)
_UF_SET = set(ESTADOS_BR.keys())
_UF_ALT = "|".join(sorted(_UF_SET))


def _is_valid_city_candidate(candidate: str) -> bool:
    """Valida se um trecho capturado via regex parece um nome real de cidade."""
    cleaned = candidate.strip(" -–—,.;:()[]")
    if len(cleaned) < 3 or len(cleaned) > 42:
        return False
    norm = normalize_text(cleaned)
    if norm in CITY_STOPWORDS:
        return False
    words = norm.split()
    if not words or len(words) > 5:
        return False
    # Rejeita se contiver palavras institucionais ou de cargo/edital
    if any(w in CITY_FORBIDDEN_TOKENS for w in words):
        return False
    # Não pode ser só palavras genéricas/stopwords
    meaningful = [w for w in words if w not in {"de", "da", "do", "das", "dos", "e", "d"}]
    if not meaningful or all(w in CITY_STOPWORDS for w in meaningful):
        return False
    # Evita siglas puras de 2-5 letras em maiúsculas (ex: "FAMESP", "ISGH", "UFF")
    if cleaned.isupper() and len(words) == 1:
        return False
    # Evita nomes de estados sendo classificados como cidade via regex genérico
    state_norms = {normalize_text(v) for v in ESTADOS_BR.values()}
    if norm in state_norms and norm not in {"sao paulo", "rio de janeiro"}:
        return False
    return True


def _clean_city_name(name: str) -> str:
    """Normaliza espaçamento e remove prefixos/pontuações sobrando no nome da cidade."""
    cleaned = re.sub(r"\s+", " ", name).strip(" -–—,.;:()[]")
    cleaned = re.sub(
        r"^(?:Concurso|Seletivo|Processo\s+Seletivo|Edital|Vaga|Vagas|Psic[oó]log[oa]s?)\s+(?:de\s+|da\s+|do\s+|em\s+)?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned.strip(" -–—,.;:()[]")


def extract_location(title: str, summary: str, source: str) -> tuple[str, str, str]:
    """
    Identifica (uf, estado, cidade) a partir do título, resumo e (como fallback) fonte.

    Retorna:
      - uf: sigla de 2 letras (ex: "BA"), "NACIONAL", ou ""
      - estado: nome por extenso (ex: "Bahia"), "Nacional", ou "Não informado"
      - cidade: nome da cidade ou ""
    """
    raw_text = f"{title} {summary}".strip()
    norm_text = normalize_text(raw_text)
    norm_title = normalize_text(title)

    uf = ""
    cidade = ""

    # 1. Padrões explícitos de Cidade + UF:
    #    "Prefeitura de Cruz das Almas (BA)", "Itabuna - BA", "Camaçari/BA", "Jaguaruna SC: ...", "em Lindóia do Sul SC"
    city_uf_patterns = [
        rf"\b(?:Prefeitura(?:\s+Municipal)?|Munic[ií]pio|C[aâ]mara(?:\s+Municipal)?)\s+de\s+"
        rf"([A-ZÀ-Ú][a-zà-úA-ZÀ-Ú'\-]+(?:\s+(?:d[aeo]s?|e|[A-ZÀ-Ú][a-zà-úA-ZÀ-Ú'\-]*)){{0,4}})"
        rf"\s*(?:\(\s*({_UF_ALT})\s*\)|[/\-–—]\s*({_UF_ALT})\b|,\s*({_UF_ALT})\b|\s+({_UF_ALT})(?=[:\s\-–—,/]|$))",
        rf"\bem\s+([A-ZÀ-Ú][a-zà-ú'\-]+(?:\s+(?:d[aeo]s?|e|[A-ZÀ-Ú][a-zà-ú'\-]*)){{0,3}})"
        rf"\s*(?:\(\s*({_UF_ALT})\s*\)|[/\-–—]\s*({_UF_ALT})\b|,\s*({_UF_ALT})\b|\s+({_UF_ALT})(?=[:;,\.\s\-–—]|$))",
        rf"\b([A-ZÀ-Ú][a-zà-ú'\-]+(?:\s+(?:d[aeo]s?|e|[A-ZÀ-Ú][a-zà-ú'\-]*)){{0,4}})"
        rf"\s*(?:\(\s*({_UF_ALT})\s*\)|/\s*({_UF_ALT})\b|\s+[-–—]\s+({_UF_ALT})\b|\s+({_UF_ALT})(?=\s*:|\s+(?:abre|abrem|lan[çc]a|publica|divulga|tem)\b))",
    ]
    for pat in city_uf_patterns:
        for match in re.finditer(pat, raw_text):
            cand_city = _clean_city_name(match.group(1))
            cand_uf = (
                match.group(2)
                or match.group(3)
                or match.group(4)
                or match.group(5)
                or ""
            )
            if cand_uf in _UF_SET:
                if not uf:
                    uf = cand_uf
                if not cidade and _is_valid_city_candidate(cand_city):
                    cidade = cand_city
                    break
        if uf and cidade:
            break

    # 2. Cidades conhecidas no dicionário curado (título primeiro, depois resumo)
    # Cidades que coincidem com substantivos comuns exigem inicial maiúscula no texto original
    case_sensitive_cities = {"Vitória", "Fortaleza", "Palmas", "Salvador", "Casa Nova", "Belém", "Trindade", "Cascavel", "Sobral"}
    if not cidade:
        for raw_scope, norm_scope in ((title, norm_title), (raw_text, norm_text)):
            for city_name, city_uf in _SORTED_CITIES:
                if uf and uf != city_uf:
                    continue
                if city_name in case_sensitive_cities:
                    # Evita falso positivo com substantivo comum ou cidade composta (ex: Vitória da Conquista)
                    if city_name == "Vitória":
                        matched = bool(
                            re.search(r"(?<!da\s)(?<!de\s)\bVit[oó]ria\b(?!\s+d[aeo])", raw_scope)
                        )
                    elif city_name == "Palmas":
                        matched = bool(re.search(r"\bPalmas\b(?!\s+de\b)", raw_scope))
                    else:
                        matched = bool(re.search(rf"\b{re.escape(city_name)}\b", raw_scope))
                else:
                    city_norm = normalize_text(city_name)
                    matched = bool(re.search(rf"\b{re.escape(city_norm)}\b", norm_scope))
                if matched:
                    cidade = city_name
                    uf = city_uf
                    break
            if cidade:
                break

    # Caso especial: Natal (RN) — evita falso positivo com feriado de Natal
    if not cidade and re.search(
        r"\b(?:prefeitura\s+de\s+natal|em\s+natal\s*[\(\-/,\s]+(?:rn|rio grande do norte)|natal\s*[\(\-/]\s*rn)\b",
        norm_text,
    ):
        cidade = "Natal"
        uf = "RN"

    # 3. Extrair "Prefeitura de <Cidade>" / "Município de <Cidade>" / "Câmara de <Cidade>" mesmo sem UF explícita
    if not cidade:
        muni_pat = (
            r"\b(?:Prefeitura(?:\s+Municipal)?|Munic[ií]pio|C[aâ]mara(?:\s+Municipal)?)\s+de\s+"
            r"([A-ZÀ-Ú][a-zà-ú'\-]+(?:\s+(?:d[aeo]s?|e|[A-ZÀ-Ú])[a-zà-ú'\-]*){0,4})"
        )
        for match in re.finditer(muni_pat, raw_text):
            cand = _clean_city_name(match.group(1))
            # Corta verbos comuns colados ao fim por letras maiúsculas em títulos
            cand = re.split(
                r"\s+(?:Abre|Abrem|Lança|Divulga|Publica|Tem|Oferta|Oferece|Realiza|Convoca|Prorroga|Anuncia)\b",
                cand,
                maxsplit=1,
            )[0].strip()
            if _is_valid_city_candidate(cand):
                cidade = cand
                # Se a cidade está no dicionário, aproveita para preencher a UF
                for known_city, known_uf in CIDADES_CONHECIDAS.items():
                    if normalize_text(known_city) == normalize_text(cidade):
                        cidade = known_city
                        if not uf:
                            uf = known_uf
                        break
                break

    # 4. Detecção de UF pelo nome completo do estado (título primeiro, depois resumo)
    if not uf:
        for raw_scope, norm_scope in ((title, norm_title), (raw_text, norm_text)):
            for state_uf, state_name in _SORTED_STATES:
                if state_uf == "PA":
                    # "Pará" sem acento colide com a preposição "para"; exige acento ou preposição geográfica
                    matched_state = bool(
                        re.search(r"\bPará\b", raw_scope, flags=re.IGNORECASE)
                        or re.search(r"\b(?:estado\s+do|governo\s+do|no|do)\s+Para\b", raw_scope)
                    )
                else:
                    state_norm = normalize_text(state_name)
                    matched_state = bool(re.search(rf"\b{re.escape(state_norm)}\b", norm_scope))
                if matched_state:
                    uf = state_uf
                    # Para Rio de Janeiro e São Paulo, só define cidade se houver contexto municipal claro
                    if not cidade and state_uf in {"SP", "RJ"}:
                        state_norm = normalize_text(state_name)
                        if re.search(
                            rf"\b(?:prefeitura\s+de\s+{state_norm}|cidade\s+d[eo]\s+{state_norm}|capital\s+(?:paulista|fluminense))\b",
                            norm_scope,
                        ):
                            cidade = state_name
                    break
            if uf:
                break

    # 5. Sigla de UF explícita com delimitadores geográficos (case-sensitive!)
    if not uf:
        explicit_uf_patterns = [
            rf"\(\s*({_UF_ALT})\s*\)",
            rf"(?:\s[-–—]\s|/|,\s*)({_UF_ALT})(?:\b|$)",
            rf"\b(?:no|na|em|do|da|de)\s+({_UF_ALT})\b",
            rf"\b(?:TJ|MP|DPE|PM|PC|CBM|SES|SEE|SEDUC|SEAP|CRP|CRM|COREN|IF|DETRAN|PROCON)[ -]?({_UF_ALT})\b",
            rf"\b({_UF_ALT})(?=\s+(?:abre|abrem|lan[çc]a|publica|divulga|tem|oferta|oferece)\b|\s*[:;,]|\s*$)",
        ]
        for pat in explicit_uf_patterns:
            m = re.search(pat, raw_text)
            if m and m.group(1) in _UF_SET:
                uf = m.group(1)
                break

    # 5b. Conselhos Regionais de Psicologia (CRP-01 .. CRP-24 ou "5ª Região")
    if not uf:
        crp_m = re.search(r"\bCRP[\s\-/]?(\d{1,2})\b", raw_text, flags=re.IGNORECASE)
        if not crp_m and "conselho regional de psicologia" in norm_text:
            crp_m = re.search(r"\b(\d{1,2})[ªa°]?\s*regiao\b", norm_text)
        if crp_m:
            reg_num = crp_m.group(1)
            if reg_num in CRP_REGIAO_UF:
                uf = CRP_REGIAO_UF[reg_num]

    # 6. Instituições estaduais conhecidas (UFBA, SESAB, USP, FHEMIG, etc.)
    if not uf:
        for inst, inst_uf in INSTITUICOES_UF.items():
            if re.search(rf"\b{re.escape(inst)}\b", raw_text):
                uf = inst_uf
                break

    # 7. Gentílicos (baiano, paulista, mineiro, etc.)
    if not uf:
        for gent, gent_uf in GENTILICOS_UF.items():
            if re.search(rf"\b{re.escape(gent)}\b", norm_text):
                uf = gent_uf
                break

    # 8. Indicadores de abrangência nacional antes de recorrer ao nome do portal
    if not uf:
        if any(re.search(rf"\b{re.escape(ind)}\b", norm_text) for ind in NATIONAL_INDICATORS):
            return "NACIONAL", "Nacional", cidade

    # 9. Fallback: nome explícito de estado ou sufixo de UF na fonte (ex: "G1 Bahia", "ConcursosSC")
    if not uf and source:
        norm_source = normalize_text(source)
        for state_uf, state_name in _SORTED_STATES:
            if state_uf == "PA":
                matched_src = bool(re.search(r"\bPará\b", source, flags=re.IGNORECASE))
            else:
                state_norm = normalize_text(state_name)
                matched_src = bool(re.search(rf"\b{re.escape(state_norm)}\b", norm_source))
            if matched_src:
                uf = state_uf
                break
        if not uf:
            src_uf_m = re.search(rf"(?:Concursos|Vagas|G1|Portal)[\s\-]?({_UF_ALT})\b", source)
            if src_uf_m and src_uf_m.group(1) in _UF_SET:
                uf = src_uf_m.group(1)

    if uf in ESTADOS_BR:
        return uf, ESTADOS_BR[uf], cidade

    return "", "Não informado", cidade


def extract_orgao(title: str, source: str) -> str:
    """Extrai o órgão público ou instituição/empresa mencionada no título."""
    cap_word = r"[A-ZÀ-Ú][a-zà-úA-ZÀ-Ú'\-]*"
    cont_word = rf"(?:\s+(?:d[aeo]s?|e|{cap_word}))"
    patterns = [
        rf"\b(Prefeitura(?:\s+Municipal)?\s+de\s+{cap_word}{cont_word}{{0,4}})",
        rf"\b(C[aâ]mara(?:\s+Municipal)?\s+de\s+{cap_word}{cont_word}{{0,4}})",
        rf"\b(Governo\s+(?:do\s+Estado\s+)?d[aeo]\s+{cap_word}{cont_word}{{0,3}})",
        rf"\b(Secretaria\s+(?:Municipal|Estadual)?\s*d[aeo]\s+{cap_word}{cont_word}{{0,4}})",
        rf"\b(Corpo\s+de\s+Bombeiros(?:\s+Militar)?(?:\s+d[aeo]\s+{cap_word}(?:\s+{cap_word}){{0,2}})?)",
        rf"\b(Hospital\s+(?:d[aeo]\s+)?{cap_word}{cont_word}{{0,4}})",
        rf"\b(Casa\s+Lar\s+{cap_word}{cont_word}{{0,3}})",
        rf"\b(Santa\s+Casa(?:\s+de\s+{cap_word}{cont_word}{{0,3}})?)",
        rf"\b(Funda[çc][aã]o\s+{cap_word}{cont_word}{{0,4}})",
        rf"\b(Cons[oó]rcio\s+{cap_word}{cont_word}{{0,4}})",
        rf"\b((?:APAC|APAE)\s+de\s+{cap_word}{cont_word}{{0,3}})",
        rf"\b(Universidade\s+(?:Federal|Estadual|Cat[oó]lica|de)\s+{cap_word}{cont_word}{{0,4}})",
        rf"\b(Instituto\s+Federal(?:\s+d[aeo]\s+{cap_word}(?:\s+{cap_word}){{0,2}})?)",
        rf"\b(Tribunal\s+{cap_word}{cont_word}{{0,4}})",
        rf"\b(Minist[eé]rio\s+{cap_word}{cont_word}{{0,3}})",
        rf"\b(Defensoria\s+P[uú]blica(?:\s+d[aeo]\s+{cap_word}(?:\s+{cap_word}){{0,2}})?)",
        rf"\b(Conselho\s+(?:Regional|Federal)\s+de\s+{cap_word}(?:\s+d[aeo]\s+{cap_word})?)",
    ]

    for pat in patterns:
        m = re.search(pat, title)
        if m:
            org = m.group(1)
            org = re.split(
                r"\s+(?:Abre|Abrem|Lança|Divulga|Publica|Tem|Oferta|Oferece|Realiza|Convoca|Prorroga|Anuncia|Com|Para|Em)\b",
                org,
                maxsplit=1,
            )[0].strip(" -–—,.;:")
            # Remove sigla de UF solta no final (ex: "Prefeitura Municipal de Alto Alegre RR")
            org = re.sub(rf"\s+(?:{_UF_ALT})$", "", org).strip(" -–—,.;:")
            if len(org) >= 6:
                return org

    # Siglas de órgãos públicos estaduais/federais (TJMT, MPBA, CRP-03, UFF, UFPA, etc.)
    acronym_m = re.search(
        r"\b(CRP[\s\-/]?\d{1,2}|(?:TJ|MP|DPE|PM|PC|CBM|SES|UF|IF)[A-Z]{2,4})\b",
        title,
    )
    if acronym_m:
        return acronym_m.group(1)

    # Verifica siglas e instituições conhecidas (case-insensitive para nomes como Sesc/Ebserh)
    known_orgs_ci = [
        ("EBSERH", "EBSERH"),
        ("Fiocruz", "Fiocruz"),
        ("SESAB", "SESAB"),
        ("FHEMIG", "FHEMIG"),
        ("ISGH", "ISGH"),
        ("FAMESP", "FAMESP"),
        ("Rede Sarah", "Rede Sarah"),
        ("Marinha", "Marinha do Brasil"),
        ("Exército", "Exército Brasileiro"),
        ("SESC", "Sesc"),
        ("SENAC", "Senac"),
        ("SESI", "Sesi"),
        ("SENAI", "Senai"),
        ("SENAR", "Senar"),
        ("APAE", "APAE"),
        ("APAC", "APAC"),
        ("INSS", "INSS"),
        ("IBGE", "IBGE"),
        ("UFBA", "UFBA"),
        ("UFRB", "UFRB"),
        ("UNEB", "UNEB"),
        ("UEFS", "UEFS"),
        ("UESB", "UESB"),
        ("UESC", "UESC"),
        ("IFBA", "IFBA"),
        ("IF Baiano", "IF Baiano"),
        ("USP", "USP"),
        ("UNESP", "UNESP"),
        ("UNICAMP", "UNICAMP"),
        ("UFRJ", "UFRJ"),
        ("UFMG", "UFMG"),
        ("UFPE", "UFPE"),
        ("UFC", "UFC"),
        ("UFPR", "UFPR"),
        ("UFRGS", "UFRGS"),
        ("UFSC", "UFSC"),
        ("UnB", "UnB"),
        ("TJBA", "TJBA"),
        ("TJSP", "TJSP"),
        ("TJRJ", "TJRJ"),
        ("TJMG", "TJMG"),
        ("TJPE", "TJPE"),
        ("TJCE", "TJCE"),
        ("TJDFT", "TJDFT"),
        ("MPBA", "MPBA"),
        ("MPSP", "MPSP"),
        ("MPMG", "MPMG"),
        ("MPU", "MPU"),
    ]
    for pattern_text, display_name in known_orgs_ci:
        if re.search(rf"\b{re.escape(pattern_text)}\b", title, flags=re.IGNORECASE):
            return display_name

    return source.strip() if source else "Fonte não informada"


def make_dedup_key(title: str) -> str:
    """Gera chave de deduplicação a partir do título normalizado."""
    norm = normalize_text(title)
    norm = re.sub(r"[^a-z0-9\s]", "", norm)
    tokens = [t for t in norm.split() if len(t) > 2]
    fingerprint = " ".join(tokens[:14])
    return hashlib.sha1(fingerprint.encode("utf-8")).hexdigest()[:12]


def fetch_rss_feed(query: str) -> bytes | None:
    """Baixa o XML RSS do Google News para uma consulta específica."""
    params = urllib.parse.urlencode(
        {
            "q": query,
            "hl": "pt-BR",
            "gl": "BR",
            "ceid": "BR:pt-419",
        }
    )
    url = f"{RSS_BASE_URL}?{params}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
            return resp.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"[AVISO] Falha ao consultar query '{query[:60]}...': {exc}", file=sys.stderr)
        return None


def parse_rss_items(xml_bytes: bytes, now: datetime) -> list[dict[str, Any]]:
    """Faz o parsing de um feed RSS XML e retorna as vagas estruturadas e filtradas."""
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
        source = (source_el.text or "").strip() if source_el is not None and source_el.text else ""

        if not raw_title or not link:
            continue

        title = clean_title(raw_title, source)
        if not title:
            continue

        summary = clean_summary(raw_desc, title, source)
        if not is_relevant_job(title, summary, source):
            continue

        pub_dt = parse_pub_date(pub_date_raw)
        if pub_dt < cutoff:
            continue
        # Proteção contra datas futuras estranhas no RSS
        if pub_dt > now + timedelta(days=1):
            pub_dt = now

        uf, estado, cidade = extract_location(title, summary, source)
        tipo = classify_type(title, summary)
        orgao = extract_orgao(title, source)
        dedup_id = make_dedup_key(title)

        items.append(
            {
                "id": dedup_id,
                "titulo": title,
                "orgao": orgao,
                "fonte": source or "Google News",
                "uf": uf,
                "estado": estado,
                "cidade": cidade,
                "tipo": tipo,
                "data_publicacao": pub_dt.isoformat(),
                "primeira_vez_vista": now.isoformat(),
                "link": link,
                "resumo": summary,
            }
        )

    return items


def load_existing_vagas(path: Path) -> dict[str, dict[str, Any]]:
    """Carrega vagas já existentes em data/vagas.json para preservar histórico."""
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            payload = json.load(f)
        existing: dict[str, dict[str, Any]] = {}
        for vaga in payload.get("vagas", []):
            vid = vaga.get("id")
            if vid:
                existing[vid] = vaga
        return existing
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[AVISO] Não foi possível ler {path}: {exc}", file=sys.stderr)
        return {}


def parse_iso_dt(value: str | None, fallback: datetime) -> datetime:
    if not value:
        return fallback
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=BRT)
        return dt.astimezone(BRT)
    except ValueError:
        return fallback


def merge_and_prune(
    existing: dict[str, dict[str, Any]],
    collected: list[dict[str, Any]],
    now: datetime,
) -> list[dict[str, Any]]:
    """Mescla vagas novas com o histórico, deduplica e descarta itens expirados."""
    cutoff = now - timedelta(days=RETENTION_DAYS)
    is_initial_run = len(existing) == 0
    merged: dict[str, dict[str, Any]] = {}

    # Mantém vagas antigas ainda dentro do prazo de retenção e relevantes
    for vid, vaga in existing.items():
        pub_dt = parse_iso_dt(vaga.get("data_publicacao"), now)
        if pub_dt >= cutoff and is_relevant_job(
            vaga.get("titulo", ""),
            vaga.get("resumo", ""),
            vaga.get("fonte", ""),
        ):
            merged[vid] = vaga

    # Mescla novas coletas preservando 'primeira_vez_vista' se já existia
    for vaga in collected:
        vid = vaga["id"]
        if vid in merged:
            prev = merged[vid]
            vaga["primeira_vez_vista"] = prev.get(
                "primeira_vez_vista", vaga["primeira_vez_vista"]
            )
            # Preserva campos enriquecidos se a nova captura tiver menos info
            if not vaga.get("cidade") and prev.get("cidade"):
                vaga["cidade"] = prev["cidade"]
            if not vaga.get("uf") and prev.get("uf"):
                vaga["uf"] = prev["uf"]
                vaga["estado"] = prev.get("estado", vaga["estado"])
            if not vaga.get("resumo") and prev.get("resumo"):
                vaga["resumo"] = prev["resumo"]
        else:
            pub_dt = parse_iso_dt(vaga.get("data_publicacao"), now)
            # Na carga inicial ou para artigos antigos (>7d), usa a data de publicação
            # para evitar marcar vagas antigas como "Nova" (48h) artificialmente.
            if is_initial_run or (now - pub_dt) > timedelta(days=7):
                vaga["primeira_vez_vista"] = pub_dt.isoformat()
        merged[vid] = vaga

    # Ordena da mais recente para a mais antiga
    vagas_list = sorted(
        merged.values(),
        key=lambda v: parse_iso_dt(v.get("data_publicacao"), now),
        reverse=True,
    )
    return vagas_list[:MAX_VAGAS]


def build_payload(vagas: list[dict[str, Any]], now: datetime, feeds_ok: int) -> dict[str, Any]:
    """Monta a estrutura final do arquivo data/vagas.json."""
    por_tipo = Counter(v.get("tipo", "CLT/PJ") for v in vagas)
    por_uf = Counter(v.get("uf") or "NAO_INFORMADO" for v in vagas)

    return {
        "atualizado_em": now.isoformat(),
        "total_vagas": len(vagas),
        "dias_retencao": RETENTION_DAYS,
        "feeds_consultados": len(SEARCH_QUERIES),
        "feeds_com_sucesso": feeds_ok,
        "estatisticas": {
            "por_tipo": dict(sorted(por_tipo.items())),
            "por_uf": dict(sorted(por_uf.items())),
        },
        "vagas": vagas,
    }


def main() -> int:
    now = datetime.now(BRT).replace(microsecond=0)
    print(f"PsicoVagas BR — Iniciando atualização em {now.strftime('%d/%m/%Y %H:%M:%S')} (BRT)")

    existing = load_existing_vagas(OUTPUT_FILE)
    collected: list[dict[str, Any]] = []
    feeds_ok = 0

    for idx, query in enumerate(SEARCH_QUERIES, start=1):
        print(f"  [{idx}/{len(SEARCH_QUERIES)}] Consultando: {query}")
        xml_bytes = fetch_rss_feed(query)
        if xml_bytes:
            feeds_ok += 1
            parsed = parse_rss_items(xml_bytes, now)
            print(f"      -> {len(parsed)} vaga(s) relevante(s) encontrada(s)")
            collected.extend(parsed)
        if idx < len(SEARCH_QUERIES):
            time.sleep(0.35)

    if feeds_ok == 0:
        print(
            "[ERRO] Nenhum feed RSS pôde ser consultado. Verifique a conexão com a internet.",
            file=sys.stderr,
        )
        return 1

    vagas = merge_and_prune(existing, collected, now)
    payload = build_payload(vagas, now, feeds_ok)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(
        f"Concluído! {len(vagas)} vagas salvas em {OUTPUT_FILE} "
        f"({feeds_ok}/{len(SEARCH_QUERIES)} feeds consultados com sucesso)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
