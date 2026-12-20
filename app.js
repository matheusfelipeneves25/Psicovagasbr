/**
 * PsicoVagas BR — Lógica do frontend (JavaScript puro)
 * Carrega data/vagas.json, aplica filtros combináveis (UF, Cidade dinâmica,
 * Tipo, Palavra-chave, Novas 48h, Salvas), persiste tema e favoritos.
 */

(function () {
  "use strict";

  const DATA_URL = "data/vagas.json";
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

  const TYPE_STYLES = {
    Concurso:
      "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-950/60 dark:text-indigo-300 dark:border-indigo-800/70",
    "Processo Seletivo":
      "bg-teal-50 text-teal-700 border-teal-200 dark:bg-teal-950/60 dark:text-teal-300 dark:border-teal-800/70",
    "CLT/PJ":
      "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/70",
    "Residência/Estágio":
      "bg-purple-50 text-purple-700 border-purple-200 dark:bg-purple-950/60 dark:text-purple-300 dark:border-purple-800/70",
  };

  // Estado da aplicação
  const state = {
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
  };

  // Referências DOM
  const dom = {
    themeToggle: document.getElementById("theme-toggle"),
    btnToggleSaved: document.getElementById("btn-toggle-saved"),
    savedCountBadge: document.getElementById("saved-count-badge"),
    statTotalFiltered: document.getElementById("stat-total-filtered"),
    statTotalAll: document.getElementById("stat-total-all"),
    statNew48h: document.getElementById("stat-new-48h"),
    statNewBtn: document.getElementById("stat-new-btn"),
    statLastUpdated: document.getElementById("stat-last-updated"),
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
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? null : d;
  }

  function isJobNew(job, nowMs) {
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
    if (!date) return "Não disponível";
    const datePart = new Intl.DateTimeFormat("pt-BR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    }).format(date);
    const timePart = new Intl.DateTimeFormat("pt-BR", {
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
    return `${datePart} às ${timePart}`;
  }

  function formatDateShort(iso) {
    const date = parseDateSafe(iso);
    if (!date) return "Data não informada";
    return new Intl.DateTimeFormat("pt-BR", {
      day: "2-digit",
      month: "short",
      year: "numeric",
    }).format(date);
  }

  function formatRelativeTime(iso) {
    const date = parseDateSafe(iso);
    if (!date) return "";
    const diffMs = Date.now() - date.getTime();
    if (diffMs < 0) return "Agora";
    const minutes = Math.floor(diffMs / 60000);
    if (minutes < 60) return minutes <= 1 ? "agora há pouco" : `há ${minutes} min`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return hours === 1 ? "há 1 hora" : `há ${hours} horas`;
    const days = Math.floor(hours / 24);
    if (days === 1) return "ontem";
    if (days < 30) return `há ${days} dias`;
    const months = Math.floor(days / 30);
    return months === 1 ? "há 1 mês" : `há ${months} meses`;
  }

  function formatLocationLabel(job) {
    const cidade = (job.cidade || "").trim();
    const uf = (job.uf || "").trim();
    const estado = (job.estado || "").trim();

    if (cidade && uf && uf !== "NACIONAL") {
      return `${cidade} - ${uf}`;
    }
    if (uf === "NACIONAL") {
      return cidade ? `${cidade} (Nacional)` : "Nacional / Todo o Brasil";
    }
    if (uf && estado && estado !== "Não informado") {
      return `${estado} (${uf})`;
    }
    if (uf) {
      return uf;
    }
    if (cidade) {
      return cidade;
    }
    return "Brasil / Local não especificado";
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
    }, 2400);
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
  /* Sincronização com parâmetros de URL                                        */
  /* -------------------------------------------------------------------------- */

  function readFiltersFromUrl() {
    try {
      const params = new URLSearchParams(window.location.search);
      if (params.get("uf")) state.uf = params.get("uf");
      if (params.get("cidade")) state.cidade = params.get("cidade");
      if (params.get("tipo")) state.tipo = params.get("tipo");
      if (params.get("q")) state.query = params.get("q");
      if (params.get("ordem")) state.sort = params.get("ordem");
      if (params.get("novas") === "1") state.onlyNew = true;
    } catch (_) {}
  }

  function syncFiltersToUrl() {
    if (window.location.protocol === "file:") return;
    try {
      const params = new URLSearchParams();
      if (state.uf !== "TODOS") params.set("uf", state.uf);
      if (state.cidade !== "TODAS") params.set("cidade", state.cidade);
      if (state.tipo !== "TODOS") params.set("tipo", state.tipo);
      if (state.query.trim()) params.set("q", state.query.trim());
      if (state.sort !== "recentes") params.set("ordem", state.sort);
      if (state.onlyNew) params.set("novas", "1");

      const qs = params.toString();
      const target = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
      window.history.replaceState(null, "", target);
    } catch (_) {}
  }

  /* -------------------------------------------------------------------------- */
  /* População dinâmica dos selects (UF e Cidade)                               */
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
        `<option value="NACIONAL">Nacional / Todo o Brasil (${nacionalCount})</option>`
      );
    }

    for (const [sigla, nome] of ESTADOS_BR) {
      const count = countsByUf.get(sigla) || 0;
      const suffix = count > 0 ? ` (${count})` : "";
      options.push(`<option value="${sigla}">${sigla} — ${nome}${suffix}</option>`);
    }

    if (unknownCount > 0) {
      options.push(
        `<option value="NAO_INFORMADO">Local não especificado (${unknownCount})</option>`
      );
    }

    dom.filterUf.innerHTML = options.join("");

    // Mantém seleção se válida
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
        ? "Todas as cidades"
        : state.uf === "NACIONAL"
        ? "Todas as cidades (Nacional)"
        : state.uf === "NAO_INFORMADO"
        ? "Todas (sem cidade)"
        : `Todas as cidades (${state.uf})`;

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
    dom.filterCidade.disabled = sortedCities.length === 0 && state.uf !== "TODOS";
  }

  /* -------------------------------------------------------------------------- */
  /* Filtragem e Ordenação                                                      */
  /* -------------------------------------------------------------------------- */

  function matchesBaseFilters(job, nowMs, { ignoreType = false } = {}) {
    // Filtro Salvas
    if (state.onlySaved && !state.savedIds.has(job.id)) {
      return false;
    }

    // Filtro Novas 48h
    if (state.onlyNew && !isJobNew(job, nowMs)) {
      return false;
    }

    // Filtro UF
    if (state.uf !== "TODOS") {
      const jobUf = (job.uf || "").trim().toUpperCase() || "NAO_INFORMADO";
      if (jobUf !== state.uf) return false;
    }

    // Filtro Cidade
    if (state.cidade !== "TODAS") {
      if ((job.cidade || "").trim() !== state.cidade) return false;
    }

    // Filtro Tipo
    if (!ignoreType && state.tipo !== "TODOS") {
      if ((job.tipo || "") !== state.tipo) return false;
    }

    // Busca por palavra-chave (suporta múltiplas palavras combinadas)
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
      el.textContent = String(counts[key] ?? 0);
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

    // Ordenação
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
      // padrão: mais recentes
      return b._pubMs - a._pubMs;
    });

    state.filteredJobs = matched;
    syncControlsToState();
    syncFiltersToUrl();
    renderStats(nowMs);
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

    dom.typeChips.querySelectorAll(".type-chip").forEach((btn) => {
      const isSelected = btn.getAttribute("data-type") === state.tipo;
      btn.classList.toggle("active", isSelected);
      btn.setAttribute("aria-pressed", String(isSelected));
    });

    // Botão Salvas no cabeçalho
    dom.savedCountBadge.textContent = String(state.savedIds.size);
    dom.btnToggleSaved.setAttribute("aria-pressed", String(state.onlySaved));
    dom.btnToggleSaved.classList.toggle("border-rose-400", state.onlySaved);
    dom.btnToggleSaved.classList.toggle("bg-rose-50", state.onlySaved);
    dom.btnToggleSaved.classList.toggle("dark:bg-rose-950/40", state.onlySaved);

    const hasActiveFilter =
      state.uf !== "TODOS" ||
      state.cidade !== "TODAS" ||
      state.tipo !== "TODOS" ||
      Boolean(state.query.trim()) ||
      state.onlyNew ||
      state.onlySaved;

    dom.btnResetFilters.classList.toggle("hidden", !hasActiveFilter);
  }

  /* -------------------------------------------------------------------------- */
  /* Renderização                                                               */
  /* -------------------------------------------------------------------------- */

  function renderStats(nowMs) {
    const totalAll = state.allJobs.length;
    const totalFiltered = state.filteredJobs.length;
    const newCount = state.allJobs.filter((job) => isJobNew(job, nowMs)).length;

    dom.statTotalFiltered.textContent = String(totalFiltered);
    dom.statTotalAll.textContent =
      totalFiltered !== totalAll ? ` de ${totalAll}` : "";
    dom.statNew48h.textContent = String(newCount);
    dom.statLastUpdated.textContent = formatDateTimePtBR(state.lastUpdated);

    if (totalFiltered === 0) {
      dom.resultsSummary.textContent = "0 vagas encontradas";
    } else if (totalFiltered === totalAll) {
      dom.resultsSummary.textContent =
        totalFiltered === 1
          ? "1 vaga encontrada no Brasil"
          : `${totalFiltered} vagas encontradas no Brasil`;
    } else {
      dom.resultsSummary.textContent = `Exibindo ${totalFiltered} de ${totalAll} vagas`;
    }
  }

  function renderActiveFilterPills() {
    const pills = [];

    if (state.uf !== "TODOS") {
      const label =
        state.uf === "NACIONAL"
          ? "Nacional"
          : state.uf === "NAO_INFORMADO"
          ? "Sem UF"
          : `UF: ${state.uf}`;
      pills.push({ key: "uf", label });
    }
    if (state.cidade !== "TODAS") {
      pills.push({ key: "cidade", label: `Cidade: ${state.cidade}` });
    }
    if (state.tipo !== "TODOS") {
      pills.push({ key: "tipo", label: state.tipo });
    }
    if (state.query.trim()) {
      pills.push({ key: "query", label: `"${state.query.trim()}"` });
    }
    if (state.onlyNew) {
      pills.push({ key: "onlyNew", label: "Novas (48h)" });
    }
    if (state.onlySaved) {
      pills.push({ key: "onlySaved", label: "Apenas salvas" });
    }

    dom.activeFilterPills.innerHTML = pills
      .map(
        (pill) => `
        <button
          type="button"
          data-remove-filter="${pill.key}"
          class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold bg-brand-50 dark:bg-brand-900/40 text-brand-800 dark:text-brand-200 border border-brand-200 dark:border-brand-800 hover:bg-brand-100 dark:hover:bg-brand-900/70 transition-colors"
          title="Remover filtro"
        >
          <span>${escapeHtml(pill.label)}</span>
          <span aria-hidden="true" class="text-brand-600 dark:text-brand-400">×</span>
        </button>
      `
      )
      .join("");
  }

  function buildJobCardHtml(job, nowMs) {
    const isNew = isJobNew(job, nowMs);
    const isSaved = state.savedIds.has(job.id);
    const tipo = job.tipo || "CLT/PJ";
    const typeClass =
      TYPE_STYLES[tipo] ||
      "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700";

    const locationLabel = formatLocationLabel(job);
    const orgao = (job.orgao || "").trim() || (job.fonte || "Fonte externa");
    const fonte = (job.fonte || "").trim();
    const showSeparateFonte =
      fonte && normalizeText(fonte) !== normalizeText(orgao);

    const dateFormatted = formatDateShort(job.data_publicacao);
    const relativeLabel = formatRelativeTime(job.data_publicacao);
    const url = safeUrl(job.link);

    const summaryHtml = job.resumo
      ? `<p class="mt-2.5 text-sm text-slate-600 dark:text-slate-400 line-clamp-2 leading-relaxed">${escapeHtml(
          job.resumo
        )}</p>`
      : "";

    return `
      <article class="job-card ${isNew ? "is-new-card" : ""}">
        <div>
          <!-- Linha superior: badges e ações -->
          <div class="flex items-start justify-between gap-2 mb-3">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-bold border ${typeClass}">
                ${escapeHtml(tipo)}
              </span>
              ${
                isNew
                  ? `<span class="badge-nova" title="Publicada ou adicionada nas últimas 48 horas">
                       <span class="badge-nova-dot"></span>Nova
                     </span>`
                  : ""
              }
            </div>

            <div class="flex items-center gap-1 shrink-0">
              <button
                type="button"
                data-action="save"
                data-id="${escapeHtml(job.id)}"
                class="w-8 h-8 rounded-lg flex items-center justify-center border ${
                  isSaved
                    ? "border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/50 text-rose-600 dark:text-rose-400"
                    : "border-transparent text-slate-400 hover:text-rose-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                } transition-colors"
                aria-label="${isSaved ? "Remover dos favoritos" : "Salvar vaga"}"
                title="${isSaved ? "Remover dos favoritos" : "Salvar vaga"}"
              >
                <svg class="w-4 h-4" fill="${isSaved ? "currentColor" : "none"}" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z" />
                </svg>
              </button>

              <button
                type="button"
                data-action="share"
                data-id="${escapeHtml(job.id)}"
                class="w-8 h-8 rounded-lg flex items-center justify-center text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                aria-label="Compartilhar vaga"
                title="Compartilhar vaga"
              >
                <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M8.684 13.342C8.886 12.938 9 12.482 9 12c0-.482-.114-.938-.316-1.342m0 2.684a3 3 0 110-2.684m0 2.684l6.632 3.316m-6.632-6l6.632-3.316m0 0a3 3 0 105.367-2.684 3 3 0 00-5.367 2.684zm0 9.316a3 3 0 105.368 2.684 3 3 0 00-5.368-2.684z" />
                </svg>
              </button>
            </div>
          </div>

          <!-- Título / Cargo -->
          <h2 class="text-base sm:text-[17px] font-bold text-slate-900 dark:text-white leading-snug">
            <a
              href="${escapeHtml(url)}"
              target="_blank"
              rel="noopener noreferrer"
              class="hover:text-brand-700 dark:hover:text-brand-400 transition-colors"
            >
              ${escapeHtml(job.titulo)}
            </a>
          </h2>

          <!-- Metadados: Órgão/Fonte e Localização -->
          <div class="mt-3 space-y-1.5 text-xs sm:text-sm text-slate-600 dark:text-slate-300">
            <div class="flex items-start gap-2">
              <svg class="w-4 h-4 mt-0.5 text-slate-400 dark:text-slate-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4" />
              </svg>
              <span>
                <strong class="font-semibold text-slate-800 dark:text-slate-200">${escapeHtml(orgao)}</strong>${
                  showSeparateFonte
                    ? ` <span class="text-slate-400 dark:text-slate-500">• via ${escapeHtml(fonte)}</span>`
                    : ""
                }
              </span>
            </div>

            <div class="flex items-center gap-2">
              <svg class="w-4 h-4 text-slate-400 dark:text-slate-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
                <path stroke-linecap="round" stroke-linejoin="round" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
              <span>${escapeHtml(locationLabel)}</span>
            </div>
          </div>

          ${summaryHtml}
        </div>

        <!-- Rodapé do card: data + botão de ação -->
        <div class="mt-4 pt-3.5 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
            <svg class="w-4 h-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
            </svg>
            <time datetime="${escapeHtml(job.data_publicacao || "")}">
              ${escapeHtml(dateFormatted)}${
                relativeLabel ? ` · ${escapeHtml(relativeLabel)}` : ""
              }
            </time>
          </div>

          <a
            href="${escapeHtml(url)}"
            target="_blank"
            rel="noopener noreferrer"
            class="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-700 active:scale-[0.99] text-white text-xs sm:text-sm font-bold shadow-sm shadow-brand-600/20 transition-all"
          >
            <span>Ver Edital / Inscrição</span>
            <svg class="w-4 h-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
            </svg>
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
  /* Carregamento de dados (data/vagas.json)                                    */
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
      dom.statLastUpdated.textContent = "Indisponível";
      dom.resultsSummary.textContent = "Erro ao carregar vagas";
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

  function handleSaveJob(jobId) {
    if (state.savedIds.has(jobId)) {
      state.savedIds.delete(jobId);
      showToast("Vaga removida das salvas");
    } else {
      state.savedIds.add(jobId);
      showToast("Vaga salva nos favoritos");
    }
    persistSavedIds();
    applyFilters({ resetPagination: false });
  }

  async function handleShareJob(jobId) {
    const job = state.allJobs.find((item) => item.id === jobId);
    if (!job) return;

    const shareData = {
      title: `PsicoVagas BR — ${job.titulo}`,
      text: `${job.titulo} (${formatLocationLabel(job)})`,
      url: job.link,
    };

    if (navigator.share) {
      try {
        await navigator.share(shareData);
        return;
      } catch (_) {}
    }

    try {
      await navigator.clipboard.writeText(`${job.titulo}\n${job.link}`);
      showToast("Link da vaga copiado!");
    } catch (_) {
      showToast("Abra a vaga para copiar o endereço.");
    }
  }

  function bindEvents() {
    dom.themeToggle.addEventListener("click", toggleTheme);

    dom.btnToggleSaved.addEventListener("click", () => {
      state.onlySaved = !state.onlySaved;
      applyFilters();
    });

    dom.statNewBtn.addEventListener("click", () => {
      state.onlyNew = !state.onlyNew;
      applyFilters();
    });

    // Busca com debounce suave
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

    // Termos rápidos sugeridos
    document.querySelectorAll("[data-quick-term]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const term = btn.getAttribute("data-quick-term") || "";
        state.query =
          normalizeText(state.query) === normalizeText(term) ? "" : term;
        applyFilters();
      });
    });

    // Chips de tipo
    dom.typeChips.addEventListener("click", (event) => {
      const btn = event.target.closest(".type-chip");
      if (!btn) return;
      state.tipo = btn.getAttribute("data-type") || "TODOS";
      applyFilters();
    });

    // Filtro UF (atualiza cidades dinamicamente)
    dom.filterUf.addEventListener("change", (event) => {
      state.uf = event.target.value;
      state.cidade = "TODAS";
      populateCitySelect();
      applyFilters();
    });

    // Filtro Cidade
    dom.filterCidade.addEventListener("change", (event) => {
      state.cidade = event.target.value;
      applyFilters();
    });

    // Ordenação
    dom.filterSort.addEventListener("change", (event) => {
      state.sort = event.target.value;
      applyFilters();
    });

    // Somente novas (48h)
    dom.filterOnlyNew.addEventListener("change", (event) => {
      state.onlyNew = event.target.checked;
      applyFilters();
    });

    // Limpar filtros
    dom.btnResetFilters.addEventListener("click", resetAllFilters);
    dom.btnEmptyReset.addEventListener("click", resetAllFilters);
    dom.btnRetryLoad.addEventListener("click", loadJobsData);

    // Remover filtro individual via pill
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

    // Ações nos cards (salvar e compartilhar)
    dom.jobsGrid.addEventListener("click", (event) => {
      const btn = event.target.closest("button[data-action]");
      if (!btn) return;
      const action = btn.getAttribute("data-action");
      const id = btn.getAttribute("data-id");
      if (!id) return;
      if (action === "save") handleSaveJob(id);
      if (action === "share") handleShareJob(id);
    });

    // Carregar mais
    dom.btnLoadMore.addEventListener("click", () => {
      state.visibleCount += PAGE_SIZE;
      renderJobsList(Date.now());
    });

    // Botão voltar ao topo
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
    loadJobsData();
  });
})();
