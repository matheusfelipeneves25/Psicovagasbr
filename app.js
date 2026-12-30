/**
 * PsicoVagas BR — Lógica do frontend (JavaScript puro)
 * Gerencia as três abas editoriais:
 *   1. Vagas Abertas (data/vagas.json)
 *   2. Radar — Previstos / Possíveis (data/futuras.json)
 *   3. Mestrado & Doutorado (data/pos.json)
 */

(function () {
  "use strict";

  const DATA_URL = "data/vagas.json";
  const RADAR_DATA_URL = "data/futuras.json";
  const POS_DATA_URL = "data/pos.json";
  const STORAGE_THEME_KEY = "psicovagas_theme";
  const STORAGE_SAVED_KEY = "psicovagas_saved_ids";
  const NEW_THRESHOLD_MS = 48 * 60 * 60 * 1000; // 48 horas
  const PAGE_SIZE = 24;

  const ESTADOS_BR = [
    ["AC", "Acre"],
    ["AL", "Alagoas"],
    ["AP", "Amapá"],
    ["AM", "Amazonas"],
    ["BA", "Bahia"],
    ["CE", "Ceará"],
    ["DF", "Distrito Federal"],
    ["ES", "Espírito Santo"],
    ["GO", "Goiás"],
    ["MA", "Maranhão"],
    ["MT", "Mato Grosso"],
    ["MS", "Mato Grosso do Sul"],
    ["MG", "Minas Gerais"],
    ["PA", "Pará"],
    ["PB", "Paraíba"],
    ["PR", "Paraná"],
    ["PE", "Pernambuco"],
    ["PI", "Piauí"],
    ["RJ", "Rio de Janeiro"],
    ["RN", "Rio Grande do Norte"],
    ["RS", "Rio Grande do Sul"],
    ["RO", "Rondônia"],
    ["RR", "Roraima"],
    ["SC", "Santa Catarina"],
    ["SP", "São Paulo"],
    ["SE", "Sergipe"],
    ["TO", "Tocantins"],
  ];

  const RADAR_STAGE_CLASSES = {
    "Banca definida": "stage-banca",
    "Comissão formada": "stage-comissao",
    Autorizado: "stage-autorizado",
    Previsto: "stage-previsto",
    "Rumor / Em estudo": "stage-rumor",
  };

  const POS_BOLSA_CLASSES = {
    "Com bolsa": "bolsa-com",
    "Sem bolsa": "bolsa-sem",
    "Não informado": "bolsa-nd",
  };

  // Padrões explícitos para sinalizar carimbo "ENCERRADA" caso não haja flag booleana no JSON
  const CLOSED_TITLE_PATTERNS = [
    /\binscricoes\s+encerradas\b/,
    /\bprazo\s+encerrado\b/,
    /\bedital\s+encerrado\b/,
    /\bconcurso\s+encerrado\b/,
    /\bselecao\s+encerrada\b/,
    /\bdivulga\s+resultado\b/,
    /\bresultado\s+final\b/,
    /\bhomologacao\b/,
  ];

  // Estado global: aba ativa + Vagas Abertas + Radar + Mestrado & Doutorado
  const state = {
    activeTab: "abertas", // "abertas" | "radar" | "pos"

    // Vagas Abertas
    allJobs: [],
    filteredJobs: [],
    lastUpdated: null,
    uf: "TODOS",
    cidade: "TODAS",
    tipo: "TODOS",
    query: "",
    sort: "recentes",
    onlyNew: false,
    onlySaved: false,
    visibleCount: PAGE_SIZE,
    savedIds: loadSavedIds(),

    // Radar (Previstos / Possíveis)
    radarAll: [],
    radarFiltered: [],
    radarLastUpdated: null,
    radarUf: "TODOS",
    radarStage: "TODOS",
    radarQuery: "",
    radarVisibleCount: PAGE_SIZE,

    // Mestrado & Doutorado
    posAll: [],
    posFiltered: [],
    posLastUpdated: null,
    posUf: "TODOS",
    posLevel: "TODOS",
    posBolsa: "TODOS",
    posQuery: "",
    posVisibleCount: PAGE_SIZE,
  };

  const dom = {
    // Cabeçalho & Abas principais
    themeToggle: document.getElementById("theme-toggle"),
    btnToggleSaved: document.getElementById("btn-toggle-saved"),
    savedCountBadge: document.getElementById("saved-count-badge"),
    statTotalFiltered: document.getElementById("stat-total-filtered"),
    statTotalAll: document.getElementById("stat-total-all"),
    statTotalLabel: document.getElementById("stat-total-label"),
    statNewDivider: document.getElementById("stat-new-divider"),
    statNew48h: document.getElementById("stat-new-48h"),
    statNewBtn: document.getElementById("stat-new-btn"),
    statLastUpdated: document.getElementById("stat-last-updated"),
    tabBtnAbertas: document.getElementById("tab-btn-abertas"),
    tabBtnRadar: document.getElementById("tab-btn-radar"),
    tabBtnPos: document.getElementById("tab-btn-pos"),
    tabCountAbertas: document.getElementById("tab-count-abertas"),
    tabCountRadar: document.getElementById("tab-count-radar"),
    tabCountPos: document.getElementById("tab-count-pos"),
    panelAbertas: document.getElementById("panel-abertas"),
    panelRadar: document.getElementById("panel-radar"),
    panelPos: document.getElementById("panel-pos"),

    // Controles Vagas Abertas
    searchInput: document.getElementById("search-input"),
    clearSearchBtn: document.getElementById("clear-search-btn"),
    typeChips: document.getElementById("type-chips"),
    filterUf: document.getElementById("filter-uf"),
    filterCidade: document.getElementById("filter-cidade"),
    filterSort: document.getElementById("filter-sort"),
    filterOnlyNew: document.getElementById("filter-only-new"),
    btnResetFilters: document.getElementById("btn-reset-filters"),
    btnEmptyReset: document.getElementById("btn-empty-reset"),
    btnRetryLoad: document.getElementById("btn-retry-load"),
    resultsSummary: document.getElementById("results-summary"),
    activeFilterPills: document.getElementById("active-filter-pills"),
    loadingState: document.getElementById("loading-state"),
    errorState: document.getElementById("error-state"),
    errorMessage: document.getElementById("error-message"),
    emptyState: document.getElementById("empty-state"),
    jobsGrid: document.getElementById("jobs-grid"),
    loadMoreWrapper: document.getElementById("load-more-wrapper"),
    btnLoadMore: document.getElementById("btn-load-more"),
    loadMoreRemaining: document.getElementById("load-more-remaining"),

    // Controles Radar (Previstos / Possíveis)
    radarSearchInput: document.getElementById("radar-search-input"),
    radarClearSearchBtn: document.getElementById("radar-clear-search-btn"),
    radarFilterUf: document.getElementById("radar-filter-uf"),
    radarStageChips: document.getElementById("radar-stage-chips"),
    radarBtnReset: document.getElementById("radar-btn-reset"),
    radarResultsSummary: document.getElementById("radar-results-summary"),
    radarActivePills: document.getElementById("radar-active-pills"),
    radarLoadingState: document.getElementById("radar-loading-state"),
    radarErrorState: document.getElementById("radar-error-state"),
    radarErrorMessage: document.getElementById("radar-error-message"),
    radarBtnRetry: document.getElementById("radar-btn-retry"),
    radarEmptyState: document.getElementById("radar-empty-state"),
    radarBtnEmptyReset: document.getElementById("radar-btn-empty-reset"),
    radarGrid: document.getElementById("radar-grid"),
    radarLoadMoreWrapper: document.getElementById("radar-load-more-wrapper"),
    radarBtnLoadMore: document.getElementById("radar-btn-load-more"),
    radarLoadMoreRemaining: document.getElementById("radar-load-more-remaining"),

    // Controles Mestrado & Doutorado
    posSearchInput: document.getElementById("pos-search-input"),
    posClearSearchBtn: document.getElementById("pos-clear-search-btn"),
    posFilterUf: document.getElementById("pos-filter-uf"),
    posFilterBolsa: document.getElementById("pos-filter-bolsa"),
    posLevelChips: document.getElementById("pos-level-chips"),
    posBtnReset: document.getElementById("pos-btn-reset"),
    posResultsSummary: document.getElementById("pos-results-summary"),
    posActivePills: document.getElementById("pos-active-pills"),
    posLoadingState: document.getElementById("pos-loading-state"),
    posErrorState: document.getElementById("pos-error-state"),
    posErrorMessage: document.getElementById("pos-error-message"),
    posBtnRetry: document.getElementById("pos-btn-retry"),
    posEmptyState: document.getElementById("pos-empty-state"),
    posBtnEmptyReset: document.getElementById("pos-btn-empty-reset"),
    posGrid: document.getElementById("pos-grid"),
    posLoadMoreWrapper: document.getElementById("pos-load-more-wrapper"),
    posBtnLoadMore: document.getElementById("pos-btn-load-more"),
    posLoadMoreRemaining: document.getElementById("pos-load-more-remaining"),

    // Utilitários
    btnBackTop: document.getElementById("btn-back-top"),
    toast: document.getElementById("toast"),
    toastMessage: document.getElementById("toast-message"),
  };

  let toastTimer = null;

  /* -------------------------------------------------------------------------- */
  /* Utilitários                                                                */
  /* -------------------------------------------------------------------------- */

  function normalizeText(value) {
    return String(value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  }

  function escapeHtml(value) {
    return String(value || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(raw) {
    try {
      const url = new URL(raw);
      if (url.protocol === "http:" || url.protocol === "https:") {
        return url.href;
      }
    } catch (_) {}
    return "#";
  }

  function parseDateSafe(iso) {
    if (!iso) return null;
    // Evita deslocamento de fuso em datas puras "YYYY-MM-DD"
    const normalized = /^\d{4}-\d{2}-\d{2}$/.test(String(iso).trim())
      ? `${String(iso).trim()}T12:00:00-03:00`
      : iso;
    const d = new Date(normalized);
    return Number.isNaN(d.getTime()) ? null : d;
  }

  function isJobClosed(job) {
    if (job.encerrada === true || job.encerrado === true) return true;
    const statusNorm = normalizeText(job.status);
    if (statusNorm === "encerrada" || statusNorm === "encerrado") return true;
    const titleNorm = normalizeText(job.titulo);
    return CLOSED_TITLE_PATTERNS.some((re) => re.test(titleNorm));
  }

  function isJobNew(job, nowMs) {
    if (job._isClosed) return false;
    const pubDate = parseDateSafe(job.data_publicacao);
    const seenDate = parseDateSafe(job.primeira_vez_vista);
    const pubIsNew =
      pubDate !== null && nowMs - pubDate.getTime() <= NEW_THRESHOLD_MS;
    const seenIsNew =
      seenDate !== null && nowMs - seenDate.getTime() <= NEW_THRESHOLD_MS;
    return pubIsNew || seenIsNew;
  }

  function formatDateTimePtBR(iso) {
    const date = parseDateSafe(iso);
    if (!date) return "INDISPONÍVEL";
    const datePart = new Intl.DateTimeFormat("pt-BR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    }).format(date);
    const timePart = new Intl.DateTimeFormat("pt-BR", {
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
    return `${datePart} · ${timePart}`;
  }

  function formatDateShort(iso) {
    const date = parseDateSafe(iso);
    if (!date) return "S/ DATA";
    return new Intl.DateTimeFormat("pt-BR", {
      day: "2-digit",
      month: "short",
      year: "numeric",
    })
      .format(date)
      .replace(/\./g, "")
      .toUpperCase();
  }

  function formatRelativeTime(iso) {
    const date = parseDateSafe(iso);
    if (!date) return "";
    const diffMs = Date.now() - date.getTime();
    if (diffMs < 0) return "AGORA";
    const minutes = Math.floor(diffMs / 60000);
    if (minutes < 60) return minutes <= 1 ? "AGORA" : `HÁ ${minutes} MIN`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return hours === 1 ? "HÁ 1H" : `HÁ ${hours}H`;
    const days = Math.floor(hours / 24);
    if (days === 1) return "ONTEM";
    if (days < 30) return `HÁ ${days} DIAS`;
    const months = Math.floor(days / 30);
    return months === 1 ? "HÁ 1 MÊS" : `HÁ ${months} MESES`;
  }

  function getStateNameByUf(uf) {
    const found = ESTADOS_BR.find(([sigla]) => sigla === uf);
    return found ? found[1] : "";
  }

  function normalizeSimpleUfKey(rawUf) {
    const clean = String(rawUf || "").trim();
    const upper = clean.toUpperCase();
    if (!clean || upper === "INDEFINIDA") return "INDEFINIDA";
    if (upper === "NACIONAL") return "NACIONAL";
    return upper;
  }

  function formatLocationParts(item) {
    const cidade = (item.cidade || "").trim();
    const ufRaw = (item.uf || "").trim();
    const ufUpper = ufRaw.toUpperCase();
    const estado = (item.estado || "").trim() || getStateNameByUf(ufUpper);

    if (ufUpper === "NACIONAL") {
      return {
        ufCode: "NACIONAL",
        place: cidade || "",
      };
    }
    if (ufUpper === "INDEFINIDA" || !ufRaw) {
      return {
        ufCode: "BR",
        place: cidade || "Abrangência a definir",
      };
    }
    if (cidade) {
      return { ufCode: ufUpper, place: cidade };
    }
    if (estado && estado !== "Não informado") {
      return { ufCode: ufUpper, place: estado };
    }
    return { ufCode: ufUpper, place: "" };
  }

  function formatLocationPlain(item) {
    const { ufCode, place } = formatLocationParts(item);
    return place ? `${place} (${ufCode})` : ufCode;
  }

  function loadSavedIds() {
    try {
      const raw = localStorage.getItem(STORAGE_SAVED_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return new Set(Array.isArray(parsed) ? parsed : []);
    } catch (_) {
      return new Set();
    }
  }

  function persistSavedIds() {
    try {
      localStorage.setItem(
        STORAGE_SAVED_KEY,
        JSON.stringify(Array.from(state.savedIds))
      );
    } catch (_) {}
  }

  function showToast(message) {
    if (!dom.toast || !dom.toastMessage) return;
    dom.toastMessage.textContent = message;
    dom.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      dom.toast.classList.remove("show");
    }, 2200);
  }

  /* -------------------------------------------------------------------------- */
  /* Tema claro / escuro                                                        */
  /* -------------------------------------------------------------------------- */

  function toggleTheme() {
    const isDark = document.documentElement.classList.toggle("dark");
    try {
      localStorage.setItem(STORAGE_THEME_KEY, isDark ? "dark" : "light");
    } catch (_) {}
  }

  /* -------------------------------------------------------------------------- */
  /* Abas principais (Vagas Abertas / Radar / Mestrado & Doutorado)             */
  /* -------------------------------------------------------------------------- */

  function switchMainTab(tabName) {
    const valid = tabName === "radar" || tabName === "pos" ? tabName : "abertas";
    state.activeTab = valid;

    const tabs = [
      { key: "abertas", btn: dom.tabBtnAbertas, panel: dom.panelAbertas },
      { key: "radar", btn: dom.tabBtnRadar, panel: dom.panelRadar },
      { key: "pos", btn: dom.tabBtnPos, panel: dom.panelPos },
    ];

    for (const t of tabs) {
      const active = t.key === valid;
      t.btn.classList.toggle("active", active);
      t.btn.setAttribute("aria-selected", String(active));
      t.panel.classList.toggle("hidden", !active);
    }

    renderMastheadStats();
    syncFiltersToUrl();
  }

  function renderMastheadStats() {
    const nowMs = Date.now();

    if (state.activeTab === "radar") {
      const totalAll = state.radarAll.length;
      const totalFiltered = state.radarFiltered.length;

      dom.statTotalFiltered.textContent = String(totalFiltered);
      dom.statTotalAll.textContent =
        totalFiltered !== totalAll ? ` de ${totalAll}` : "";
      dom.statTotalLabel.textContent =
        totalFiltered === 1 ? " sinal no radar" : " sinais no radar";
      dom.statLastUpdated.textContent = formatDateTimePtBR(
        state.radarLastUpdated || state.lastUpdated
      );
      dom.statNewDivider.classList.add("hidden");
      dom.statNewBtn.classList.add("hidden");
      return;
    }

    if (state.activeTab === "pos") {
      const totalAll = state.posAll.length;
      const totalFiltered = state.posFiltered.length;

      dom.statTotalFiltered.textContent = String(totalFiltered);
      dom.statTotalAll.textContent =
        totalFiltered !== totalAll ? ` de ${totalAll}` : "";
      dom.statTotalLabel.textContent =
        totalFiltered === 1 ? " seleção de pós" : " seleções de pós";
      dom.statLastUpdated.textContent = formatDateTimePtBR(
        state.posLastUpdated || state.lastUpdated
      );
      dom.statNewDivider.classList.add("hidden");
      dom.statNewBtn.classList.add("hidden");
      return;
    }

    const totalAll = state.allJobs.length;
    const totalFiltered = state.filteredJobs.length;
    const newCount = state.allJobs.filter((job) => isJobNew(job, nowMs)).length;

    dom.statTotalFiltered.textContent = String(totalFiltered);
    dom.statTotalAll.textContent =
      totalFiltered !== totalAll ? ` de ${totalAll}` : "";
    dom.statTotalLabel.textContent =
      totalFiltered === 1 ? " vaga encontrada" : " vagas encontradas";
    dom.statNew48h.textContent = String(newCount);
    dom.statLastUpdated.textContent = formatDateTimePtBR(state.lastUpdated);
    dom.statNewDivider.classList.remove("hidden");
    dom.statNewBtn.classList.remove("hidden");
  }

  /* -------------------------------------------------------------------------- */
  /* Sincronização com parâmetros de URL                                        */
  /* -------------------------------------------------------------------------- */

  function readFiltersFromUrl() {
    try {
      const params = new URLSearchParams(window.location.search);
      const aba = params.get("aba");
      if (aba === "radar" || aba === "pos") state.activeTab = aba;

      // Vagas Abertas
      if (params.get("uf")) state.uf = params.get("uf");
      if (params.get("cidade")) state.cidade = params.get("cidade");
      if (params.get("tipo")) state.tipo = params.get("tipo");
      if (params.get("q")) state.query = params.get("q");
      if (params.get("ordem")) state.sort = params.get("ordem");
      if (params.get("novas") === "1") state.onlyNew = true;

      // Radar
      if (params.get("ruf")) state.radarUf = params.get("ruf");
      if (params.get("estagio")) state.radarStage = params.get("estagio");
      if (params.get("rq")) state.radarQuery = params.get("rq");

      // Mestrado & Doutorado
      if (params.get("puf")) state.posUf = params.get("puf");
      if (params.get("nivel")) state.posLevel = params.get("nivel");
      if (params.get("bolsa")) state.posBolsa = params.get("bolsa");
      if (params.get("pq")) state.posQuery = params.get("pq");
    } catch (_) {}
  }

  function syncFiltersToUrl() {
    if (window.location.protocol === "file:") return;
    try {
      const params = new URLSearchParams();
      if (state.activeTab === "radar") {
        params.set("aba", "radar");
        if (state.radarUf !== "TODOS") params.set("ruf", state.radarUf);
        if (state.radarStage !== "TODOS") params.set("estagio", state.radarStage);
        if (state.radarQuery.trim()) params.set("rq", state.radarQuery.trim());
      } else if (state.activeTab === "pos") {
        params.set("aba", "pos");
        if (state.posUf !== "TODOS") params.set("puf", state.posUf);
        if (state.posLevel !== "TODOS") params.set("nivel", state.posLevel);
        if (state.posBolsa !== "TODOS") params.set("bolsa", state.posBolsa);
        if (state.posQuery.trim()) params.set("pq", state.posQuery.trim());
      } else {
        if (state.uf !== "TODOS") params.set("uf", state.uf);
        if (state.cidade !== "TODAS") params.set("cidade", state.cidade);
        if (state.tipo !== "TODOS") params.set("tipo", state.tipo);
        if (state.query.trim()) params.set("q", state.query.trim());
        if (state.sort !== "recentes") params.set("ordem", state.sort);
        if (state.onlyNew) params.set("novas", "1");
      }

      const qs = params.toString();
      const target = qs
        ? `${window.location.pathname}?${qs}`
        : window.location.pathname;
      window.history.replaceState(null, "", target);
    } catch (_) {}
  }

  /* -------------------------------------------------------------------------- */
  /* ABA 1: VAGAS ABERTAS — Selects, Filtros e Renderização                     */
  /* -------------------------------------------------------------------------- */

  function populateUfSelect() {
    const countsByUf = new Map();
    let nacionalCount = 0;
    let unknownCount = 0;

    for (const job of state.allJobs) {
      const uf = (job.uf || "").trim().toUpperCase();
      if (!uf) {
        unknownCount++;
      } else if (uf === "NACIONAL") {
        nacionalCount++;
      } else {
        countsByUf.set(uf, (countsByUf.get(uf) || 0) + 1);
      }
    }

    const options = [
      `<option value="TODOS">Todos os estados (${state.allJobs.length})</option>`,
    ];

    if (nacionalCount > 0) {
      options.push(
        `<option value="NACIONAL">Nacional / Brasil (${nacionalCount})</option>`
      );
    }

    for (const [sigla, nome] of ESTADOS_BR) {
      const count = countsByUf.get(sigla) || 0;
      const suffix = count > 0 ? ` (${count})` : "";
      options.push(
        `<option value="${sigla}">${sigla} — ${nome}${suffix}</option>`
      );
    }

    if (unknownCount > 0) {
      options.push(
        `<option value="NAO_INFORMADO">Sem UF definida (${unknownCount})</option>`
      );
    }

    dom.filterUf.innerHTML = options.join("");

    const exists = Array.from(dom.filterUf.options).some(
      (opt) => opt.value === state.uf
    );
    if (!exists) state.uf = "TODOS";
    dom.filterUf.value = state.uf;
  }

  function populateCitySelect() {
    const cityCounts = new Map();

    for (const job of state.allJobs) {
      const jobUf = (job.uf || "").trim().toUpperCase() || "NAO_INFORMADO";
      if (state.uf !== "TODOS" && jobUf !== state.uf) {
        continue;
      }
      const city = (job.cidade || "").trim();
      if (!city) continue;
      cityCounts.set(city, (cityCounts.get(city) || 0) + 1);
    }

    const sortedCities = Array.from(cityCounts.entries()).sort((a, b) =>
      a[0].localeCompare(b[0], "pt-BR")
    );

    const ufLabel =
      state.uf === "TODOS"
        ? "Todas"
        : state.uf === "NACIONAL"
        ? "Todas (BR)"
        : state.uf === "NAO_INFORMADO"
        ? "Todas"
        : `Todas (${state.uf})`;

    const options = [`<option value="TODAS">${escapeHtml(ufLabel)}</option>`];

    for (const [city, count] of sortedCities) {
      options.push(
        `<option value="${escapeHtml(city)}">${escapeHtml(city)} (${count})</option>`
      );
    }

    dom.filterCidade.innerHTML = options.join("");

    const cityStillValid = sortedCities.some(([c]) => c === state.cidade);
    if (!cityStillValid) {
      state.cidade = "TODAS";
    }
    dom.filterCidade.value = state.cidade;
    dom.filterCidade.disabled =
      sortedCities.length === 0 && state.uf !== "TODOS";
  }

  function matchesBaseFilters(job, nowMs, { ignoreType = false } = {}) {
    if (state.onlySaved && !state.savedIds.has(job.id)) {
      return false;
    }

    if (state.onlyNew && !isJobNew(job, nowMs)) {
      return false;
    }

    if (state.uf !== "TODOS") {
      const jobUf = (job.uf || "").trim().toUpperCase() || "NAO_INFORMADO";
      if (jobUf !== state.uf) return false;
    }

    if (state.cidade !== "TODAS") {
      if ((job.cidade || "").trim() !== state.cidade) return false;
    }

    if (!ignoreType && state.tipo !== "TODOS") {
      if ((job.tipo || "") !== state.tipo) return false;
    }

    const normalizedQuery = normalizeText(state.query);
    if (normalizedQuery) {
      const terms = normalizedQuery.split(/\s+/).filter(Boolean);
      const haystack = job._searchIndex;
      for (const term of terms) {
        if (!haystack.includes(term)) return false;
      }
    }

    return true;
  }

  function updateTypeCounts(nowMs) {
    const counts = {
      TODOS: 0,
      Concurso: 0,
      "Processo Seletivo": 0,
      "CLT/PJ": 0,
      "Residência/Estágio": 0,
    };

    for (const job of state.allJobs) {
      if (!matchesBaseFilters(job, nowMs, { ignoreType: true })) continue;
      counts.TODOS++;
      const t = job.tipo || "CLT/PJ";
      if (Object.prototype.hasOwnProperty.call(counts, t)) {
        counts[t]++;
      }
    }

    dom.typeChips.querySelectorAll("[data-count-type]").forEach((el) => {
      const key = el.getAttribute("data-count-type");
      el.textContent = `[${counts[key] ?? 0}]`;
    });
  }

  function applyFilters({ resetPagination = true } = {}) {
    if (resetPagination) {
      state.visibleCount = PAGE_SIZE;
    }

    const nowMs = Date.now();
    updateTypeCounts(nowMs);

    const matched = state.allJobs.filter((job) =>
      matchesBaseFilters(job, nowMs)
    );

    matched.sort((a, b) => {
      if (state.sort === "antigas") {
        return a._pubMs - b._pubMs;
      }
      if (state.sort === "uf") {
        const ufA = a.uf || "ZZZ";
        const ufB = b.uf || "ZZZ";
        const cmp = ufA.localeCompare(ufB, "pt-BR");
        return cmp !== 0 ? cmp : b._pubMs - a._pubMs;
      }
      return b._pubMs - a._pubMs;
    });

    state.filteredJobs = matched;
    dom.tabCountAbertas.textContent = String(state.allJobs.length);
    syncControlsToState();
    syncFiltersToUrl();
    renderOpenSummary();
    renderMastheadStats();
    renderActiveFilterPills();
    renderJobsList(nowMs);
  }

  function syncControlsToState() {
    dom.searchInput.value = state.query;
    dom.clearSearchBtn.classList.toggle("hidden", !state.query.trim());
    dom.filterUf.value = state.uf;
    dom.filterCidade.value = state.cidade;
    dom.filterSort.value = state.sort;
    dom.filterOnlyNew.checked = state.onlyNew;

    dom.typeChips.querySelectorAll(".type-tab").forEach((btn) => {
      const isSelected = btn.getAttribute("data-type") === state.tipo;
      btn.classList.toggle("active", isSelected);
      btn.setAttribute("aria-pressed", String(isSelected));
    });

    const normQ = normalizeText(state.query);
    document.querySelectorAll("[data-quick-term]").forEach((btn) => {
      const term = normalizeText(btn.getAttribute("data-quick-term"));
      btn.classList.toggle("is-active", Boolean(normQ) && normQ === term);
    });

    dom.savedCountBadge.textContent = String(state.savedIds.size);
    dom.btnToggleSaved.setAttribute("aria-pressed", String(state.onlySaved));
    dom.btnToggleSaved.classList.toggle("text-royal", state.onlySaved);
    dom.btnToggleSaved.classList.toggle("dark:text-royal-light", state.onlySaved);
    dom.btnToggleSaved.classList.toggle("font-semibold", state.onlySaved);

    const hasActiveFilter =
      state.uf !== "TODOS" ||
      state.cidade !== "TODAS" ||
      state.tipo !== "TODOS" ||
      Boolean(state.query.trim()) ||
      state.onlyNew ||
      state.onlySaved;

    dom.btnResetFilters.classList.toggle("hidden", !hasActiveFilter);
  }

  function renderOpenSummary() {
    const totalAll = state.allJobs.length;
    const totalFiltered = state.filteredJobs.length;

    if (totalFiltered === 0) {
      dom.resultsSummary.textContent = "0 editais encontrados";
    } else if (totalFiltered === totalAll) {
      dom.resultsSummary.textContent =
        totalFiltered === 1
          ? "1 registro indexado"
          : `${totalFiltered} registros indexados`;
    } else {
      dom.resultsSummary.textContent = `Exibindo ${totalFiltered} de ${totalAll} registros`;
    }
  }

  function renderActiveFilterPills() {
    const pills = [];

    if (state.uf !== "TODOS") {
      const label =
        state.uf === "NACIONAL"
          ? "UF: NACIONAL"
          : state.uf === "NAO_INFORMADO"
          ? "SEM UF"
          : `UF: ${state.uf}`;
      pills.push({ key: "uf", label });
    }
    if (state.cidade !== "TODAS") {
      pills.push({ key: "cidade", label: `CIDADE: ${state.cidade}` });
    }
    if (state.tipo !== "TODOS") {
      pills.push({ key: "tipo", label: state.tipo });
    }
    if (state.query.trim()) {
      pills.push({ key: "query", label: `"${state.query.trim()}"` });
    }
    if (state.onlyNew) {
      pills.push({ key: "onlyNew", label: "NOVAS (48H)" });
    }
    if (state.onlySaved) {
      pills.push({ key: "onlySaved", label: "SALVAS" });
    }

    dom.activeFilterPills.innerHTML = pills
      .map(
        (pill) => `
        <button
          type="button"
          data-remove-filter="${pill.key}"
          class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-[2px] border border-royal/40 dark:border-royal-light/40 bg-white dark:bg-graphite-card font-mono text-[10px] uppercase tracking-[0.06em] text-royal dark:text-royal-light hover:bg-royal hover:text-white dark:hover:bg-royal-light dark:hover:text-graphite-bg transition-colors cursor-pointer"
          title="Remover filtro"
        >
          <span>${escapeHtml(pill.label)}</span>
          <span aria-hidden="true">×</span>
        </button>
      `
      )
      .join("");
  }

  function buildJobCardHtml(job, nowMs) {
    const isClosed = job._isClosed;
    const isNew = isJobNew(job, nowMs);
    const isSaved = state.savedIds.has(job.id);
    const tipo = job.tipo || "CLT/PJ";

    const { ufCode, place } = formatLocationParts(job);
    const orgao = (job.orgao || "").trim() || (job.fonte || "Fonte pública");
    const fonte = (job.fonte || "").trim();
    const showSeparateFonte =
      fonte && normalizeText(fonte) !== normalizeText(orgao);

    const dateFormatted = formatDateShort(job.data_publicacao);
    const relativeLabel = formatRelativeTime(job.data_publicacao);
    const url = safeUrl(job.link);

    const summaryHtml = job.resumo
      ? `<p class="mt-2.5 text-[13.5px] text-muted dark:text-graphite-muted line-clamp-2 leading-relaxed">${escapeHtml(
          job.resumo
        )}</p>`
      : "";

    const cardStateClass = isClosed
      ? "is-closed-card"
      : isNew
      ? "is-new-card"
      : "";

    return `
      <article class="job-card group ${cardStateClass}">
        <div>
          <!-- Linha de catálogo: UF / Cidade, Tipo e Selos -->
          <div class="flex flex-wrap items-center justify-between gap-2 pb-2.5 mb-3 border-b border-hairline dark:border-graphite-border">
            <div class="flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[11px] uppercase tracking-[0.06em]">
              <span class="font-semibold text-royal dark:text-royal-light">${escapeHtml(ufCode)}</span>
              ${
                place
                  ? `<span class="text-rule dark:text-graphite-border" aria-hidden="true">/</span>
                     <span class="text-ink dark:text-graphite-ink font-medium">${escapeHtml(place)}</span>`
                  : ""
              }
            </div>

            <div class="flex items-center gap-1.5 shrink-0">
              <span class="tag-tipo">${escapeHtml(tipo)}</span>
              ${
                isClosed
                  ? `<span class="stamp-closed" title="Edital ou prazo encerrado">Encerrada</span>`
                  : isNew
                  ? `<span class="tag-nova" title="Publicada ou adicionada nas últimas 48 horas">Nova</span>`
                  : ""
              }
            </div>
          </div>

          <!-- Título em serifada editorial -->
          <h2 class="font-serif text-[1.2rem] sm:text-[1.28rem] font-medium leading-[1.3] tracking-[-0.01em] ${
            isClosed
              ? "text-muted dark:text-graphite-muted"
              : "text-ink dark:text-graphite-ink"
          }">
            <a
              href="${escapeHtml(url)}"
              target="_blank"
              rel="noopener noreferrer"
              class="hover:text-royal dark:hover:text-royal-light hover:underline decoration-1 underline-offset-4 transition-colors"
            >
              ${escapeHtml(job.titulo)}
            </a>
          </h2>

          <!-- Órgão / Empresa e Fonte -->
          <p class="mt-2.5 text-[13.5px] text-muted dark:text-graphite-muted leading-snug">
            <strong class="font-medium text-ink dark:text-graphite-ink">${escapeHtml(orgao)}</strong>${
              showSeparateFonte
                ? ` <span class="text-rule dark:text-graphite-border mx-1">·</span> <span>${escapeHtml(fonte)}</span>`
                : ""
            }
          </p>

          ${summaryHtml}
        </div>

        <!-- Rodapé seco: data em monoespaçada, ações discretas e link direto -->
        <div class="mt-4 pt-3 border-t border-hairline dark:border-graphite-border flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <div class="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[11px] uppercase tracking-[0.05em] text-muted dark:text-graphite-muted">
            <time datetime="${escapeHtml(job.data_publicacao || "")}">
              ${escapeHtml(dateFormatted)}${
                relativeLabel ? ` · ${escapeHtml(relativeLabel)}` : ""
              }
            </time>

            <span class="text-rule dark:text-graphite-border" aria-hidden="true">|</span>

            <button
              type="button"
              data-action="save"
              data-id="${escapeHtml(job.id)}"
              class="hover:text-royal dark:hover:text-royal-light transition-colors cursor-pointer ${
                isSaved
                  ? "text-royal dark:text-royal-light font-semibold"
                  : ""
              }"
              aria-label="${isSaved ? "Remover das salvas" : "Salvar vaga"}"
            >
              ${isSaved ? "Salva" : "Salvar"}
            </button>

            <button
              type="button"
              data-action="share"
              data-id="${escapeHtml(job.id)}"
              class="hover:text-royal dark:hover:text-royal-light transition-colors cursor-pointer"
              aria-label="Copiar link da vaga"
            >
              Link
            </button>
          </div>

          <a
            href="${escapeHtml(url)}"
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex items-center gap-1 text-[13.5px] font-semibold text-royal dark:text-royal-light hover:text-royal-hover hover:underline decoration-1 underline-offset-4 transition-colors shrink-0"
          >
            <span>Acessar edital</span>
            <span aria-hidden="true" class="transition-transform group-hover:translate-x-0.5">→</span>
          </a>
        </div>
      </article>
    `;
  }

  function renderJobsList(nowMs) {
    const total = state.filteredJobs.length;

    dom.loadingState.classList.add("hidden");
    dom.errorState.classList.add("hidden");

    if (total === 0) {
      dom.jobsGrid.innerHTML = "";
      dom.emptyState.classList.remove("hidden");
      dom.loadMoreWrapper.classList.add("hidden");
      return;
    }

    dom.emptyState.classList.add("hidden");

    const slice = state.filteredJobs.slice(0, state.visibleCount);
    dom.jobsGrid.innerHTML = slice
      .map((job) => buildJobCardHtml(job, nowMs))
      .join("");

    const remaining = total - slice.length;
    if (remaining > 0) {
      dom.loadMoreWrapper.classList.remove("hidden");
      dom.loadMoreRemaining.textContent = `(${remaining} restante${
        remaining > 1 ? "s" : ""
      })`;
    } else {
      dom.loadMoreWrapper.classList.add("hidden");
    }
  }

  /* -------------------------------------------------------------------------- */
  /* ABA 2: RADAR (PREVISTOS / POSSÍVEIS) — Selects, Filtros e Renderização     */
  /* -------------------------------------------------------------------------- */

  function populateSimpleUfSelect(selectEl, items, currentValue) {
    const countsByUf = new Map();
    let nacionalCount = 0;
    let unknownCount = 0;

    for (const item of items) {
      const ufKey = normalizeSimpleUfKey(item.uf);
      if (ufKey === "NACIONAL") {
        nacionalCount++;
      } else if (ufKey === "INDEFINIDA") {
        unknownCount++;
      } else {
        countsByUf.set(ufKey, (countsByUf.get(ufKey) || 0) + 1);
      }
    }

    const options = [
      `<option value="TODOS">Todos os estados (${items.length})</option>`,
    ];

    if (nacionalCount > 0) {
      options.push(
        `<option value="NACIONAL">Nacional / Brasil (${nacionalCount})</option>`
      );
    }

    for (const [sigla, nome] of ESTADOS_BR) {
      const count = countsByUf.get(sigla) || 0;
      const suffix = count > 0 ? ` (${count})` : "";
      options.push(
        `<option value="${sigla}">${sigla} — ${nome}${suffix}</option>`
      );
    }

    if (unknownCount > 0) {
      options.push(
        `<option value="INDEFINIDA">Abrangência indefinida (${unknownCount})</option>`
      );
    }

    selectEl.innerHTML = options.join("");
    const exists = Array.from(selectEl.options).some(
      (opt) => opt.value === currentValue
    );
    const resolved = exists ? currentValue : "TODOS";
    selectEl.value = resolved;
    return resolved;
  }

  function matchesRadarFilters(item, { ignoreStage = false } = {}) {
    if (state.radarUf !== "TODOS") {
      if (normalizeSimpleUfKey(item.uf) !== state.radarUf) return false;
    }

    if (!ignoreStage && state.radarStage !== "TODOS") {
      if ((item.estagio || "") !== state.radarStage) return false;
    }

    const normalizedQuery = normalizeText(state.radarQuery);
    if (normalizedQuery) {
      const terms = normalizedQuery.split(/\s+/).filter(Boolean);
      const haystack = item._searchIndex;
      for (const term of terms) {
        if (!haystack.includes(term)) return false;
      }
    }

    return true;
  }

  function updateRadarStageCounts() {
    const counts = {
      TODOS: 0,
      "Banca definida": 0,
      "Comissão formada": 0,
      Autorizado: 0,
      Previsto: 0,
      "Rumor / Em estudo": 0,
    };

    for (const item of state.radarAll) {
      if (!matchesRadarFilters(item, { ignoreStage: true })) continue;
      counts.TODOS++;
      const stage = item.estagio || "Previsto";
      if (Object.prototype.hasOwnProperty.call(counts, stage)) {
        counts[stage]++;
      }
    }

    dom.radarStageChips.querySelectorAll("[data-count-stage]").forEach((el) => {
      const key = el.getAttribute("data-count-stage");
      el.textContent = `[${counts[key] ?? 0}]`;
    });
  }

  function applyRadarFilters({ resetPagination = true } = {}) {
    if (resetPagination) {
      state.radarVisibleCount = PAGE_SIZE;
    }

    updateRadarStageCounts();

    const matched = state.radarAll
      .filter((item) => matchesRadarFilters(item))
      .sort((a, b) => b._pubMs - a._pubMs);

    state.radarFiltered = matched;
    dom.tabCountRadar.textContent = String(state.radarAll.length);
    syncRadarControlsToState();
    syncFiltersToUrl();
    renderRadarSummary();
    renderMastheadStats();
    renderRadarActivePills();
    renderRadarList();
  }

  function syncRadarControlsToState() {
    dom.radarSearchInput.value = state.radarQuery;
    dom.radarClearSearchBtn.classList.toggle(
      "hidden",
      !state.radarQuery.trim()
    );
    dom.radarFilterUf.value = state.radarUf;

    dom.radarStageChips.querySelectorAll(".type-tab").forEach((btn) => {
      const isSelected = btn.getAttribute("data-stage") === state.radarStage;
      btn.classList.toggle("active", isSelected);
      btn.setAttribute("aria-pressed", String(isSelected));
    });

    const hasActive =
      state.radarUf !== "TODOS" ||
      state.radarStage !== "TODOS" ||
      Boolean(state.radarQuery.trim());
    dom.radarBtnReset.classList.toggle("hidden", !hasActive);
  }

  function renderRadarSummary() {
    const totalAll = state.radarAll.length;
    const totalFiltered = state.radarFiltered.length;

    if (totalFiltered === 0) {
      dom.radarResultsSummary.textContent = "0 sinais encontrados no radar";
    } else if (totalFiltered === totalAll) {
      dom.radarResultsSummary.textContent =
        totalFiltered === 1
          ? "1 sinal pré-edital acompanhado"
          : `${totalFiltered} sinais pré-edital acompanhados`;
    } else {
      dom.radarResultsSummary.textContent = `Exibindo ${totalFiltered} de ${totalAll} sinais no radar`;
    }
  }

  function renderRadarActivePills() {
    const pills = [];

    if (state.radarUf !== "TODOS") {
      const label =
        state.radarUf === "NACIONAL"
          ? "UF: NACIONAL"
          : state.radarUf === "INDEFINIDA"
          ? "ABRANGÊNCIA INDEFINIDA"
          : `UF: ${state.radarUf}`;
      pills.push({ key: "uf", label });
    }
    if (state.radarStage !== "TODOS") {
      pills.push({ key: "stage", label: state.radarStage });
    }
    if (state.radarQuery.trim()) {
      pills.push({ key: "query", label: `"${state.radarQuery.trim()}"` });
    }

    dom.radarActivePills.innerHTML = pills
      .map(
        (pill) => `
        <button
          type="button"
          data-remove-radar-filter="${pill.key}"
          class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-[2px] border border-royal/40 dark:border-royal-light/40 bg-white dark:bg-graphite-card font-mono text-[10px] uppercase tracking-[0.06em] text-royal dark:text-royal-light hover:bg-royal hover:text-white dark:hover:bg-royal-light dark:hover:text-graphite-bg transition-colors cursor-pointer"
          title="Remover filtro"
        >
          <span>${escapeHtml(pill.label)}</span>
          <span aria-hidden="true">×</span>
        </button>
      `
      )
      .join("");
  }

  function buildRadarCardHtml(item) {
    const estagio = item.estagio || "Previsto";
    const stageClass = RADAR_STAGE_CLASSES[estagio] || "stage-previsto";
    const { ufCode, place } = formatLocationParts(item);

    const orgao = (item.orgao || "").trim() || (item.fonte || "Fonte pública");
    const fonte = (item.fonte || "").trim();
    const showSeparateFonte =
      fonte && normalizeText(fonte) !== normalizeText(orgao);

    const janela = (item.janela_estimada || "Sem data definida").trim();
    const dateFormatted = formatDateShort(item.data_publicacao);
    const relativeLabel = formatRelativeTime(item.data_publicacao);
    const url = safeUrl(item.link);

    const resumoHtml = item.resumo
      ? `<p class="mt-2.5 text-[13.5px] text-muted dark:text-graphite-muted leading-relaxed">${escapeHtml(
          item.resumo
        )}</p>`
      : "";

    return `
      <article class="job-card group">
        <div>
          <div class="flex flex-wrap items-center justify-between gap-2 pb-2.5 mb-3 border-b border-hairline dark:border-graphite-border">
            <div class="flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[11px] uppercase tracking-[0.06em]">
              <span class="font-semibold text-royal dark:text-royal-light">${escapeHtml(ufCode)}</span>
              ${
                place
                  ? `<span class="text-rule dark:text-graphite-border" aria-hidden="true">/</span>
                     <span class="text-ink dark:text-graphite-ink font-medium">${escapeHtml(place)}</span>`
                  : ""
              }
            </div>

            <span class="stage-tag ${stageClass}">${escapeHtml(estagio)}</span>
          </div>

          <h2 class="font-serif text-[1.2rem] sm:text-[1.28rem] font-medium leading-[1.3] tracking-[-0.01em] text-ink dark:text-graphite-ink">
            <a
              href="${escapeHtml(url)}"
              target="_blank"
              rel="noopener noreferrer"
              class="hover:text-royal dark:hover:text-royal-light hover:underline decoration-1 underline-offset-4 transition-colors"
            >
              ${escapeHtml(item.titulo)}
            </a>
          </h2>

          <p class="mt-2.5 text-[13.5px] text-muted dark:text-graphite-muted leading-snug">
            <strong class="font-medium text-ink dark:text-graphite-ink">${escapeHtml(orgao)}</strong>${
              showSeparateFonte
                ? ` <span class="text-rule dark:text-graphite-border mx-1">·</span> <span>${escapeHtml(fonte)}</span>`
                : ""
            }
          </p>

          ${resumoHtml}

          <div class="mt-3 pt-2.5 border-t border-hairline/70 dark:border-graphite-border/70 flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[11px] uppercase tracking-[0.06em]">
            <span class="text-muted dark:text-graphite-muted">Janela estimada:</span>
            <span class="font-semibold text-ink dark:text-graphite-ink">${escapeHtml(janela)}</span>
          </div>
        </div>

        <div class="mt-3.5 pt-3 border-t border-hairline dark:border-graphite-border flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <div class="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[11px] uppercase tracking-[0.05em] text-muted dark:text-graphite-muted">
            <time datetime="${escapeHtml(item.data_publicacao || "")}">
              ${escapeHtml(dateFormatted)}${
                relativeLabel ? ` · ${escapeHtml(relativeLabel)}` : ""
              }
            </time>

            <span class="text-rule dark:text-graphite-border" aria-hidden="true">|</span>

            <button
              type="button"
              data-radar-action="share"
              data-id="${escapeHtml(item.id)}"
              class="hover:text-royal dark:hover:text-royal-light transition-colors cursor-pointer"
              aria-label="Copiar link da matéria"
            >
              Link
            </button>
          </div>

          <a
            href="${escapeHtml(url)}"
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex items-center gap-1 text-[13.5px] font-semibold text-royal dark:text-royal-light hover:text-royal-hover hover:underline decoration-1 underline-offset-4 transition-colors shrink-0"
          >
            <span>Ler na fonte</span>
            <span aria-hidden="true" class="transition-transform group-hover:translate-x-0.5">→</span>
          </a>
        </div>
      </article>
    `;
  }

  function renderRadarList() {
    const total = state.radarFiltered.length;

    dom.radarLoadingState.classList.add("hidden");
    dom.radarErrorState.classList.add("hidden");

    if (total === 0) {
      dom.radarGrid.innerHTML = "";
      dom.radarEmptyState.classList.remove("hidden");
      dom.radarLoadMoreWrapper.classList.add("hidden");
      return;
    }

    dom.radarEmptyState.classList.add("hidden");

    const slice = state.radarFiltered.slice(0, state.radarVisibleCount);
    dom.radarGrid.innerHTML = slice.map((item) => buildRadarCardHtml(item)).join("");

    const remaining = total - slice.length;
    if (remaining > 0) {
      dom.radarLoadMoreWrapper.classList.remove("hidden");
      dom.radarLoadMoreRemaining.textContent = `(${remaining} restante${
        remaining > 1 ? "s" : ""
      })`;
    } else {
      dom.radarLoadMoreWrapper.classList.add("hidden");
    }
  }

  /* -------------------------------------------------------------------------- */
  /* ABA 3: MESTRADO & DOUTORADO — Filtros e Renderização                       */
  /* -------------------------------------------------------------------------- */

  function matchesPosFilters(
    item,
    { ignoreLevel = false, ignoreBolsa = false } = {}
  ) {
    if (state.posUf !== "TODOS") {
      if (normalizeSimpleUfKey(item.uf) !== state.posUf) return false;
    }

    if (!ignoreLevel && state.posLevel !== "TODOS") {
      if ((item.nivel || "") !== state.posLevel) return false;
    }

    if (!ignoreBolsa && state.posBolsa !== "TODOS") {
      if ((item.bolsa || "Não informado") !== state.posBolsa) return false;
    }

    const normalizedQuery = normalizeText(state.posQuery);
    if (normalizedQuery) {
      const terms = normalizedQuery.split(/\s+/).filter(Boolean);
      const haystack = item._searchIndex;
      for (const term of terms) {
        if (!haystack.includes(term)) return false;
      }
    }

    return true;
  }

  function updatePosFilterCounts() {
    // Contadores de Nível
    const levelCounts = {
      TODOS: 0,
      Mestrado: 0,
      Doutorado: 0,
      "Mestrado e Doutorado": 0,
      "Mestrado Profissional": 0,
    };
    for (const item of state.posAll) {
      if (!matchesPosFilters(item, { ignoreLevel: true })) continue;
      levelCounts.TODOS++;
      const lv = item.nivel || "Mestrado";
      if (Object.prototype.hasOwnProperty.call(levelCounts, lv)) {
        levelCounts[lv]++;
      }
    }
    dom.posLevelChips.querySelectorAll("[data-count-level]").forEach((el) => {
      const key = el.getAttribute("data-count-level");
      el.textContent = `[${levelCounts[key] ?? 0}]`;
    });

    // Contadores no select de Bolsa
    const bolsaCounts = {
      TODOS: 0,
      "Com bolsa": 0,
      "Sem bolsa": 0,
      "Não informado": 0,
    };
    for (const item of state.posAll) {
      if (!matchesPosFilters(item, { ignoreBolsa: true })) continue;
      bolsaCounts.TODOS++;
      const b = item.bolsa || "Não informado";
      if (Object.prototype.hasOwnProperty.call(bolsaCounts, b)) {
        bolsaCounts[b]++;
      }
    }
    dom.posFilterBolsa.innerHTML = [
      `<option value="TODOS">Todos (${bolsaCounts.TODOS})</option>`,
      `<option value="Com bolsa">Com bolsa (${bolsaCounts["Com bolsa"]})</option>`,
      `<option value="Sem bolsa">Sem bolsa (${bolsaCounts["Sem bolsa"]})</option>`,
      `<option value="Não informado">Não informado (${bolsaCounts["Não informado"]})</option>`,
    ].join("");
    dom.posFilterBolsa.value = state.posBolsa;
  }

  function applyPosFilters({ resetPagination = true } = {}) {
    if (resetPagination) {
      state.posVisibleCount = PAGE_SIZE;
    }

    updatePosFilterCounts();

    const matched = state.posAll
      .filter((item) => matchesPosFilters(item))
      .sort((a, b) => b._pubMs - a._pubMs);

    state.posFiltered = matched;
    dom.tabCountPos.textContent = String(state.posAll.length);
    syncPosControlsToState();
    syncFiltersToUrl();
    renderPosSummary();
    renderMastheadStats();
    renderPosActivePills();
    renderPosList();
  }

  function syncPosControlsToState() {
    dom.posSearchInput.value = state.posQuery;
    dom.posClearSearchBtn.classList.toggle("hidden", !state.posQuery.trim());
    dom.posFilterUf.value = state.posUf;
    dom.posFilterBolsa.value = state.posBolsa;

    dom.posLevelChips.querySelectorAll(".type-tab").forEach((btn) => {
      const isSelected = btn.getAttribute("data-level") === state.posLevel;
      btn.classList.toggle("active", isSelected);
      btn.setAttribute("aria-pressed", String(isSelected));
    });

    const hasActive =
      state.posUf !== "TODOS" ||
      state.posLevel !== "TODOS" ||
      state.posBolsa !== "TODOS" ||
      Boolean(state.posQuery.trim());
    dom.posBtnReset.classList.toggle("hidden", !hasActive);
  }

  function renderPosSummary() {
    const totalAll = state.posAll.length;
    const totalFiltered = state.posFiltered.length;

    if (totalFiltered === 0) {
      dom.posResultsSummary.textContent = "0 seleções encontradas";
    } else if (totalFiltered === totalAll) {
      dom.posResultsSummary.textContent =
        totalFiltered === 1
          ? "1 seleção de pós-graduação indexada"
          : `${totalFiltered} seleções de pós-graduação indexadas`;
    } else {
      dom.posResultsSummary.textContent = `Exibindo ${totalFiltered} de ${totalAll} seleções`;
    }
  }

  function renderPosActivePills() {
    const pills = [];

    if (state.posUf !== "TODOS") {
      const label =
        state.posUf === "NACIONAL"
          ? "UF: NACIONAL"
          : state.posUf === "INDEFINIDA"
          ? "ABRANGÊNCIA INDEFINIDA"
          : `UF: ${state.posUf}`;
      pills.push({ key: "uf", label });
    }
    if (state.posLevel !== "TODOS") {
      pills.push({ key: "level", label: state.posLevel });
    }
    if (state.posBolsa !== "TODOS") {
      pills.push({ key: "bolsa", label: state.posBolsa });
    }
    if (state.posQuery.trim()) {
      pills.push({ key: "query", label: `"${state.posQuery.trim()}"` });
    }

    dom.posActivePills.innerHTML = pills
      .map(
        (pill) => `
        <button
          type="button"
          data-remove-pos-filter="${pill.key}"
          class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-[2px] border border-royal/40 dark:border-royal-light/40 bg-white dark:bg-graphite-card font-mono text-[10px] uppercase tracking-[0.06em] text-royal dark:text-royal-light hover:bg-royal hover:text-white dark:hover:bg-royal-light dark:hover:text-graphite-bg transition-colors cursor-pointer"
          title="Remover filtro"
        >
          <span>${escapeHtml(pill.label)}</span>
          <span aria-hidden="true">×</span>
        </button>
      `
      )
      .join("");
  }

  function buildPosCardHtml(item) {
    const nivel = item.nivel || "Mestrado";
    const bolsa = item.bolsa || "Não informado";
    const bolsaClass = POS_BOLSA_CLASSES[bolsa] || "bolsa-nd";

    const { ufCode, place } = formatLocationParts(item);
    const instituicao =
      (item.instituicao || "").trim() || (item.fonte || "Instituição não informada");
    const fonte = (item.fonte || "").trim();
    const showSeparateFonte =
      fonte && normalizeText(fonte) !== normalizeText(instituicao);

    const dateFormatted = formatDateShort(item.data_publicacao);
    const relativeLabel = formatRelativeTime(item.data_publicacao);
    const url = safeUrl(item.link);

    const resumoHtml = item.resumo
      ? `<p class="mt-2.5 text-[13.5px] text-muted dark:text-graphite-muted line-clamp-3 leading-relaxed">${escapeHtml(
          item.resumo
        )}</p>`
      : "";

    let deadlineHtml = "";
    if (item.data_encerramento) {
      const endDate = parseDateSafe(item.data_encerramento);
      const isPast = endDate !== null && endDate.getTime() < Date.now() - 86400000;
      deadlineHtml = `
        <div class="mt-3 pt-2.5 border-t border-hairline/70 dark:border-graphite-border/70 flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[11px] uppercase tracking-[0.06em]">
          <span class="text-muted dark:text-graphite-muted">Inscrições até:</span>
          <span class="font-semibold ${
            isPast
              ? "text-muted dark:text-graphite-muted line-through"
              : "text-ink dark:text-graphite-ink"
          }">${escapeHtml(formatDateShort(item.data_encerramento))}</span>
          ${
            isPast
              ? `<span class="stamp-closed">Prazo encerrado</span>`
              : ""
          }
        </div>
      `;
    }

    return `
      <article class="job-card group">
        <div>
          <!-- Linha de catálogo: UF / Cidade e as duas tags sóbrias (Nível + Bolsa) -->
          <div class="flex flex-wrap items-center justify-between gap-2 pb-2.5 mb-3 border-b border-hairline dark:border-graphite-border">
            <div class="flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[11px] uppercase tracking-[0.06em]">
              <span class="font-semibold text-royal dark:text-royal-light">${escapeHtml(ufCode)}</span>
              ${
                place
                  ? `<span class="text-rule dark:text-graphite-border" aria-hidden="true">/</span>
                     <span class="text-ink dark:text-graphite-ink font-medium">${escapeHtml(place)}</span>`
                  : ""
              }
            </div>

            <div class="flex flex-wrap items-center gap-1.5 shrink-0">
              <span class="pos-tag pos-nivel">${escapeHtml(nivel)}</span>
              <span class="pos-tag ${bolsaClass}">${escapeHtml(bolsa)}</span>
            </div>
          </div>

          <!-- Título em serifada editorial -->
          <h2 class="font-serif text-[1.2rem] sm:text-[1.28rem] font-medium leading-[1.3] tracking-[-0.01em] text-ink dark:text-graphite-ink">
            <a
              href="${escapeHtml(url)}"
              target="_blank"
              rel="noopener noreferrer"
              class="hover:text-royal dark:hover:text-royal-light hover:underline decoration-1 underline-offset-4 transition-colors"
            >
              ${escapeHtml(item.titulo)}
            </a>
          </h2>

          <!-- Instituição e Fonte -->
          <p class="mt-2.5 text-[13.5px] text-muted dark:text-graphite-muted leading-snug">
            <strong class="font-medium text-ink dark:text-graphite-ink">${escapeHtml(instituicao)}</strong>${
              showSeparateFonte
                ? ` <span class="text-rule dark:text-graphite-border mx-1">·</span> <span>${escapeHtml(fonte)}</span>`
                : ""
            }
          </p>

          ${resumoHtml}
          ${deadlineHtml}
        </div>

        <!-- Rodapé seco: data + copiar link + botão "Acessar edital / notícia →" -->
        <div class="mt-3.5 pt-3 border-t border-hairline dark:border-graphite-border flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <div class="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[11px] uppercase tracking-[0.05em] text-muted dark:text-graphite-muted">
            <time datetime="${escapeHtml(item.data_publicacao || "")}">
              ${escapeHtml(dateFormatted)}${
                relativeLabel ? ` · ${escapeHtml(relativeLabel)}` : ""
              }
            </time>

            <span class="text-rule dark:text-graphite-border" aria-hidden="true">|</span>

            <button
              type="button"
              data-pos-action="share"
              data-id="${escapeHtml(item.id)}"
              class="hover:text-royal dark:hover:text-royal-light transition-colors cursor-pointer"
              aria-label="Copiar link do edital ou notícia"
            >
              Link
            </button>
          </div>

          <a
            href="${escapeHtml(url)}"
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex items-center gap-1 text-[13.5px] font-semibold text-royal dark:text-royal-light hover:text-royal-hover hover:underline decoration-1 underline-offset-4 transition-colors shrink-0"
          >
            <span>Acessar edital / notícia</span>
            <span aria-hidden="true" class="transition-transform group-hover:translate-x-0.5">→</span>
          </a>
        </div>
      </article>
    `;
  }

  function renderPosList() {
    const total = state.posFiltered.length;

    dom.posLoadingState.classList.add("hidden");
    dom.posErrorState.classList.add("hidden");

    if (total === 0) {
      dom.posGrid.innerHTML = "";
      dom.posEmptyState.classList.remove("hidden");
      dom.posLoadMoreWrapper.classList.add("hidden");
      return;
    }

    dom.posEmptyState.classList.add("hidden");

    const slice = state.posFiltered.slice(0, state.posVisibleCount);
    dom.posGrid.innerHTML = slice.map((item) => buildPosCardHtml(item)).join("");

    const remaining = total - slice.length;
    if (remaining > 0) {
      dom.posLoadMoreWrapper.classList.remove("hidden");
      dom.posLoadMoreRemaining.textContent = `(${remaining} restante${
        remaining > 1 ? "s" : ""
      })`;
    } else {
      dom.posLoadMoreWrapper.classList.add("hidden");
    }
  }

  /* -------------------------------------------------------------------------- */
  /* Carregamento de dados (vagas.json, futuras.json e pos.json)                */
  /* -------------------------------------------------------------------------- */

  async function loadJobsData() {
    dom.loadingState.classList.remove("hidden");
    dom.errorState.classList.add("hidden");
    dom.emptyState.classList.add("hidden");
    dom.jobsGrid.innerHTML = "";

    try {
      const response = await fetch(`${DATA_URL}?v=${Date.now()}`, {
        cache: "no-store",
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status} ao carregar ${DATA_URL}`);
      }
      const payload = await response.json();
      const rawJobs = Array.isArray(payload.vagas) ? payload.vagas : [];

      state.lastUpdated = payload.atualizado_em || null;
      state.allJobs = rawJobs.map((job) => {
        const pubDate = parseDateSafe(job.data_publicacao);
        return {
          ...job,
          _pubMs: pubDate ? pubDate.getTime() : 0,
          _isClosed: isJobClosed(job),
          _searchIndex: normalizeText(
            [
              job.titulo,
              job.orgao,
              job.fonte,
              job.cidade,
              job.estado,
              job.uf,
              job.tipo,
              job.resumo,
            ].join(" ")
          ),
        };
      });

      populateUfSelect();
      populateCitySelect();
      applyFilters();
    } catch (err) {
      dom.loadingState.classList.add("hidden");
      dom.errorState.classList.remove("hidden");
      const isFileProtocol = window.location.protocol === "file:";
      dom.errorMessage.textContent = isFileProtocol
        ? "Você abriu o arquivo diretamente pelo navegador (file://), o que bloqueia a leitura de data/vagas.json por segurança. Abra com um servidor local (ex: python -m http.server) ou hospede no GitHub Pages."
        : `Não foi possível ler data/vagas.json (${err.message}). Execute o script scraper/atualizar_vagas.py e recarregue a página.`;
      dom.tabCountAbertas.textContent = "0";
      if (state.activeTab === "abertas") {
        dom.statLastUpdated.textContent = "INDISPONÍVEL";
      }
      dom.resultsSummary.textContent = "Erro ao carregar mural";
    }
  }

  async function loadRadarData() {
    dom.radarLoadingState.classList.remove("hidden");
    dom.radarErrorState.classList.add("hidden");
    dom.radarEmptyState.classList.add("hidden");
    dom.radarGrid.innerHTML = "";

    try {
      const response = await fetch(`${RADAR_DATA_URL}?v=${Date.now()}`, {
        cache: "no-store",
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status} ao carregar ${RADAR_DATA_URL}`);
      }
      const payload = await response.json();
      const rawItems = Array.isArray(payload.futuras) ? payload.futuras : [];

      state.radarLastUpdated = payload.atualizado_em || null;
      state.radarAll = rawItems.map((item) => {
        const pubDate = parseDateSafe(item.data_publicacao);
        const ufUpper = normalizeSimpleUfKey(item.uf);
        const stateName = getStateNameByUf(ufUpper);
        return {
          ...item,
          _pubMs: pubDate ? pubDate.getTime() : 0,
          _searchIndex: normalizeText(
            [
              item.titulo,
              item.orgao,
              item.fonte,
              item.uf,
              stateName,
              item.cidade,
              item.estagio,
              item.janela_estimada,
              item.resumo,
            ].join(" ")
          ),
        };
      });

      state.radarUf = populateSimpleUfSelect(
        dom.radarFilterUf,
        state.radarAll,
        state.radarUf
      );
      applyRadarFilters();
    } catch (err) {
      dom.radarLoadingState.classList.add("hidden");
      dom.radarErrorState.classList.remove("hidden");
      const isFileProtocol = window.location.protocol === "file:";
      dom.radarErrorMessage.textContent = isFileProtocol
        ? "Você abriu o arquivo diretamente pelo navegador (file://), o que bloqueia a leitura de data/futuras.json. Abra com um servidor local (ex: python -m http.server) ou hospede no GitHub Pages."
        : `Não foi possível ler data/futuras.json (${err.message}). Execute o script scraper/atualizar_futuras.py e recarregue a página.`;
      dom.tabCountRadar.textContent = "0";
      dom.radarResultsSummary.textContent = "Erro ao carregar radar";
    }
  }

  async function loadPosData() {
    dom.posLoadingState.classList.remove("hidden");
    dom.posErrorState.classList.add("hidden");
    dom.posEmptyState.classList.add("hidden");
    dom.posGrid.innerHTML = "";

    try {
      const response = await fetch(`${POS_DATA_URL}?v=${Date.now()}`, {
        cache: "no-store",
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status} ao carregar ${POS_DATA_URL}`);
      }
      const payload = await response.json();
      const rawItems = Array.isArray(payload.pos) ? payload.pos : [];

      state.posLastUpdated = payload.atualizado_em || null;
      state.posAll = rawItems.map((item) => {
        const pubDate = parseDateSafe(item.data_publicacao);
        const ufUpper = normalizeSimpleUfKey(item.uf);
        const stateName = getStateNameByUf(ufUpper);
        return {
          ...item,
          _pubMs: pubDate ? pubDate.getTime() : 0,
          _searchIndex: normalizeText(
            [
              item.titulo,
              item.instituicao,
              item.fonte,
              item.uf,
              stateName,
              item.cidade,
              item.nivel,
              item.bolsa,
              item.resumo,
            ].join(" ")
          ),
        };
      });

      state.posUf = populateSimpleUfSelect(
        dom.posFilterUf,
        state.posAll,
        state.posUf
      );
      applyPosFilters();
    } catch (err) {
      dom.posLoadingState.classList.add("hidden");
      dom.posErrorState.classList.remove("hidden");
      const isFileProtocol = window.location.protocol === "file:";
      dom.posErrorMessage.textContent = isFileProtocol
        ? "Você abriu o arquivo diretamente pelo navegador (file://), o que bloqueia a leitura de data/pos.json. Abra com um servidor local (ex: python -m http.server) ou hospede no GitHub Pages."
        : `Não foi possível ler data/pos.json (${err.message}). Execute o script scraper/atualizar_pos.py e recarregue a página.`;
      dom.tabCountPos.textContent = "0";
      dom.posResultsSummary.textContent = "Erro ao carregar pós-graduação";
    }
  }

  /* -------------------------------------------------------------------------- */
  /* Interações e Eventos                                                       */
  /* -------------------------------------------------------------------------- */

  function resetAllFilters() {
    state.uf = "TODOS";
    state.cidade = "TODAS";
    state.tipo = "TODOS";
    state.query = "";
    state.sort = "recentes";
    state.onlyNew = false;
    state.onlySaved = false;
    populateCitySelect();
    applyFilters();
  }

  function resetRadarFilters() {
    state.radarUf = "TODOS";
    state.radarStage = "TODOS";
    state.radarQuery = "";
    applyRadarFilters();
  }

  function resetPosFilters() {
    state.posUf = "TODOS";
    state.posLevel = "TODOS";
    state.posBolsa = "TODOS";
    state.posQuery = "";
    applyPosFilters();
  }

  function handleSaveJob(jobId) {
    if (state.savedIds.has(jobId)) {
      state.savedIds.delete(jobId);
      showToast("Vaga removida das salvas");
    } else {
      state.savedIds.add(jobId);
      showToast("Vaga salva no navegador");
    }
    persistSavedIds();
    applyFilters({ resetPagination: false });
  }

  async function shareOrCopyItem(item) {
    if (!item) return;

    const shareData = {
      title: `PsicoVagas BR — ${item.titulo}`,
      text: `${item.titulo} — ${formatLocationPlain(item)}`,
      url: item.link,
    };

    if (navigator.share) {
      try {
        await navigator.share(shareData);
        return;
      } catch (_) {}
    }

    try {
      await navigator.clipboard.writeText(`${item.titulo}\n${item.link}`);
      showToast("Link copiado");
    } catch (_) {
      showToast("Abra a fonte para copiar o endereço");
    }
  }

  function bindEvents() {
    dom.themeToggle.addEventListener("click", toggleTheme);

    // Alternância entre as três abas principais
    dom.tabBtnAbertas.addEventListener("click", () => switchMainTab("abertas"));
    dom.tabBtnRadar.addEventListener("click", () => switchMainTab("radar"));
    dom.tabBtnPos.addEventListener("click", () => switchMainTab("pos"));

    dom.btnToggleSaved.addEventListener("click", () => {
      if (state.activeTab !== "abertas") {
        switchMainTab("abertas");
      }
      state.onlySaved = !state.onlySaved;
      applyFilters();
    });

    dom.statNewBtn.addEventListener("click", () => {
      if (state.activeTab !== "abertas") {
        switchMainTab("abertas");
      }
      state.onlyNew = !state.onlyNew;
      applyFilters();
    });

    /* --- Eventos Vagas Abertas --- */
    let searchTimer = null;
    dom.searchInput.addEventListener("input", (event) => {
      const val = event.target.value;
      dom.clearSearchBtn.classList.toggle("hidden", !val.trim());
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.query = val;
        applyFilters();
      }, 160);
    });

    dom.clearSearchBtn.addEventListener("click", () => {
      state.query = "";
      dom.searchInput.value = "";
      dom.searchInput.focus();
      applyFilters();
    });

    document.querySelectorAll("[data-quick-term]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const term = btn.getAttribute("data-quick-term") || "";
        state.query =
          normalizeText(state.query) === normalizeText(term) ? "" : term;
        applyFilters();
      });
    });

    dom.typeChips.addEventListener("click", (event) => {
      const btn = event.target.closest(".type-tab");
      if (!btn) return;
      state.tipo = btn.getAttribute("data-type") || "TODOS";
      applyFilters();
    });

    dom.filterUf.addEventListener("change", (event) => {
      state.uf = event.target.value;
      state.cidade = "TODAS";
      populateCitySelect();
      applyFilters();
    });

    dom.filterCidade.addEventListener("change", (event) => {
      state.cidade = event.target.value;
      applyFilters();
    });

    dom.filterSort.addEventListener("change", (event) => {
      state.sort = event.target.value;
      applyFilters();
    });

    dom.filterOnlyNew.addEventListener("change", (event) => {
      state.onlyNew = event.target.checked;
      applyFilters();
    });

    dom.btnResetFilters.addEventListener("click", resetAllFilters);
    dom.btnEmptyReset.addEventListener("click", resetAllFilters);
    dom.btnRetryLoad.addEventListener("click", loadJobsData);

    dom.activeFilterPills.addEventListener("click", (event) => {
      const btn = event.target.closest("[data-remove-filter]");
      if (!btn) return;
      const key = btn.getAttribute("data-remove-filter");
      if (key === "uf") {
        state.uf = "TODOS";
        state.cidade = "TODAS";
        populateCitySelect();
      } else if (key === "cidade") {
        state.cidade = "TODAS";
      } else if (key === "tipo") {
        state.tipo = "TODOS";
      } else if (key === "query") {
        state.query = "";
      } else if (key === "onlyNew") {
        state.onlyNew = false;
      } else if (key === "onlySaved") {
        state.onlySaved = false;
      }
      applyFilters();
    });

    dom.jobsGrid.addEventListener("click", (event) => {
      const btn = event.target.closest("button[data-action]");
      if (!btn) return;
      const action = btn.getAttribute("data-action");
      const id = btn.getAttribute("data-id");
      if (!id) return;
      if (action === "save") handleSaveJob(id);
      if (action === "share") {
        const job = state.allJobs.find((item) => item.id === id);
        shareOrCopyItem(job);
      }
    });

    dom.btnLoadMore.addEventListener("click", () => {
      state.visibleCount += PAGE_SIZE;
      renderJobsList(Date.now());
    });

    /* --- Eventos Radar (Previstos / Possíveis) --- */
    let radarSearchTimer = null;
    dom.radarSearchInput.addEventListener("input", (event) => {
      const val = event.target.value;
      dom.radarClearSearchBtn.classList.toggle("hidden", !val.trim());
      clearTimeout(radarSearchTimer);
      radarSearchTimer = setTimeout(() => {
        state.radarQuery = val;
        applyRadarFilters();
      }, 160);
    });

    dom.radarClearSearchBtn.addEventListener("click", () => {
      state.radarQuery = "";
      dom.radarSearchInput.value = "";
      dom.radarSearchInput.focus();
      applyRadarFilters();
    });

    dom.radarFilterUf.addEventListener("change", (event) => {
      state.radarUf = event.target.value;
      applyRadarFilters();
    });

    dom.radarStageChips.addEventListener("click", (event) => {
      const btn = event.target.closest(".type-tab");
      if (!btn) return;
      state.radarStage = btn.getAttribute("data-stage") || "TODOS";
      applyRadarFilters();
    });

    dom.radarBtnReset.addEventListener("click", resetRadarFilters);
    dom.radarBtnEmptyReset.addEventListener("click", resetRadarFilters);
    dom.radarBtnRetry.addEventListener("click", loadRadarData);

    dom.radarActivePills.addEventListener("click", (event) => {
      const btn = event.target.closest("[data-remove-radar-filter]");
      if (!btn) return;
      const key = btn.getAttribute("data-remove-radar-filter");
      if (key === "uf") state.radarUf = "TODOS";
      else if (key === "stage") state.radarStage = "TODOS";
      else if (key === "query") state.radarQuery = "";
      applyRadarFilters();
    });

    dom.radarGrid.addEventListener("click", (event) => {
      const btn = event.target.closest("button[data-radar-action]");
      if (!btn) return;
      if (btn.getAttribute("data-radar-action") === "share") {
        const id = btn.getAttribute("data-id");
        const item = state.radarAll.find((x) => x.id === id);
        shareOrCopyItem(item);
      }
    });

    dom.radarBtnLoadMore.addEventListener("click", () => {
      state.radarVisibleCount += PAGE_SIZE;
      renderRadarList();
    });

    /* --- Eventos Mestrado & Doutorado --- */
    let posSearchTimer = null;
    dom.posSearchInput.addEventListener("input", (event) => {
      const val = event.target.value;
      dom.posClearSearchBtn.classList.toggle("hidden", !val.trim());
      clearTimeout(posSearchTimer);
      posSearchTimer = setTimeout(() => {
        state.posQuery = val;
        applyPosFilters();
      }, 160);
    });

    dom.posClearSearchBtn.addEventListener("click", () => {
      state.posQuery = "";
      dom.posSearchInput.value = "";
      dom.posSearchInput.focus();
      applyPosFilters();
    });

    dom.posFilterUf.addEventListener("change", (event) => {
      state.posUf = event.target.value;
      applyPosFilters();
    });

    dom.posFilterBolsa.addEventListener("change", (event) => {
      state.posBolsa = event.target.value;
      applyPosFilters();
    });

    dom.posLevelChips.addEventListener("click", (event) => {
      const btn = event.target.closest(".type-tab");
      if (!btn) return;
      state.posLevel = btn.getAttribute("data-level") || "TODOS";
      applyPosFilters();
    });

    dom.posBtnReset.addEventListener("click", resetPosFilters);
    dom.posBtnEmptyReset.addEventListener("click", resetPosFilters);
    dom.posBtnRetry.addEventListener("click", loadPosData);

    dom.posActivePills.addEventListener("click", (event) => {
      const btn = event.target.closest("[data-remove-pos-filter]");
      if (!btn) return;
      const key = btn.getAttribute("data-remove-pos-filter");
      if (key === "uf") state.posUf = "TODOS";
      else if (key === "level") state.posLevel = "TODOS";
      else if (key === "bolsa") state.posBolsa = "TODOS";
      else if (key === "query") state.posQuery = "";
      applyPosFilters();
    });

    dom.posGrid.addEventListener("click", (event) => {
      const btn = event.target.closest("button[data-pos-action]");
      if (!btn) return;
      if (btn.getAttribute("data-pos-action") === "share") {
        const id = btn.getAttribute("data-id");
        const item = state.posAll.find((x) => x.id === id);
        shareOrCopyItem(item);
      }
    });

    dom.posBtnLoadMore.addEventListener("click", () => {
      state.posVisibleCount += PAGE_SIZE;
      renderPosList();
    });

    /* --- Voltar ao topo --- */
    window.addEventListener(
      "scroll",
      () => {
        const show = window.scrollY > 420;
        dom.btnBackTop.classList.toggle("hidden", !show);
      },
      { passive: true }
    );

    dom.btnBackTop.addEventListener("click", () => {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  /* -------------------------------------------------------------------------- */
  /* Inicialização                                                              */
  /* -------------------------------------------------------------------------- */

  document.addEventListener("DOMContentLoaded", () => {
    readFiltersFromUrl();
    bindEvents();
    switchMainTab(state.activeTab);
    loadJobsData();
    loadRadarData();
    loadPosData();
  });
})();
