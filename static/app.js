const form = document.getElementById("search-form");
const qInput = document.getElementById("q-input");
const genreSelect = document.getElementById("genre-select");
const typeSelect = document.getElementById("type-select");
const typeShortcuts = document.getElementById("type-shortcuts");
const typeButtons = [...typeShortcuts.querySelectorAll("[data-type]")];
const sourceOptions = document.getElementById("source-options");
const dubOnlyCheckbox = document.getElementById("dub-only");
const genrePills = document.getElementById("genre-pills");
const searchBtn = document.getElementById("search-btn");
const searchLabel = document.getElementById("search-label");
const resultsGrid = document.getElementById("results-grid");
const resultsTitle = document.getElementById("results-title");
const resultsSummary = document.getElementById("results-summary");
const sourceWarning = document.getElementById("source-warning");
const episodeSuggestions = document.getElementById("episode-suggestions");
const episodeList = document.getElementById("episode-list");
const filterStatus = document.getElementById("filter-status");
const reloadFilters = document.getElementById("reload-filters");
const resultsMore = document.getElementById("results-more");
const resultsProgress = document.getElementById("results-progress");
const showMore = document.getElementById("show-more");
const loadingMarkup = resultsGrid.innerHTML;
const sourceNames = { dramadunyam: "DramaDunyam", dramatab: "DramaTab", narto: "Narto-Drama", dailymotion: "Dailymotion" };
const sourceMarks = { dramadunyam: "DD", dramatab: "DT", narto: "ND", dailymotion: "DM" };
const mediaTypes = { "dorama-curto": "Dorama curto", serie: "Série" };
const batchSize = 30;
const animatedCardCount = 12;
const cardObserver = typeof IntersectionObserver === "undefined" ? null : new IntersectionObserver((entries, observer) => {
  for (const { isIntersecting, target } of entries) {
    if (!isIntersecting) continue;
    target.classList.add("reveal");
    observer.unobserve(target);
  }
}, { threshold: 0.15 });

let activeSearchController = null;
let currentItems = [];
let visibleCount = 0;

function escapeHtml(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function readSearchParams() {
  return new URLSearchParams({
    q: qInput.value.trim(),
    genre: genreSelect.value,
    type: typeSelect.value,
    source: form.elements.source.value,
    dub_only: dubOnlyCheckbox.checked ? "1" : "0",
  });
}

function renderMessage(heading, description, action, buttonLabel) {
  resultsGrid.innerHTML = `
    <div class="empty-state">
      <h3>${escapeHtml(heading)}</h3>
      <p>${escapeHtml(description)}</p>
      <button class="btn-outline" type="button" data-action="${action}">${buttonLabel}</button>
    </div>
  `;
}

function renderResults(data) {
  currentItems = data.results ?? [];
  const dubbed = data.dubbed_count ?? 0;
  const statuses = Object.entries(data.sources ?? {});
  const namesWithStatus = (status) => statuses
    .filter(([, source]) => source.status === status)
    .map(([key]) => sourceNames[key])
    .filter(Boolean);

  const failures = namesWithStatus("error");
  const unsupported = namesWithStatus("unsupported");
  const available = statuses.some(([, source]) => ["ok", "partial"].includes(source.status));

  if (statuses.length === 1 && statuses[0][1].status === "query_required") {
    resultsSummary.textContent = "Busca por título ou tema";
    renderMessage("Qual título você procura?", "Digite um título ou escolha um tema para encontrar vídeos no Dailymotion.", "enter-title", "Digite um título");
    return;
  }

  if (failures.length && !currentItems.length && !available) {
    resultsSummary.textContent = "Catálogo indisponível";
    renderMessage(
      "Falha ao consultar o catálogo",
      `Sem resposta de ${failures.join(", ")}.`,
      "retry",
      "Tentar novamente",
    );
    return;
  }

  if (unsupported.length && unsupported.length === statuses.length) {
    resultsSummary.textContent = "Tipo indisponível na fonte";
    renderMessage(
      "Este filtro não está disponível",
      `${unsupported.join(", ")} não oferece dados para o tipo selecionado.`,
      "clear-type",
      "Limpar filtro de tipo",
    );
    return;
  }

  const warnings = [];
  if (failures.length) warnings.push(`Sem resposta de ${failures.join(", ")}.`);
  for (const [id, source] of statuses) {
    if (source.status !== "partial" || !sourceNames[id]) continue;
    if (source.snapshot_date) {
      const date = source.snapshot_date.split("-").reverse().join("/");
      warnings.push(`Cópia do catálogo de ${sourceNames[id]} atualizada em ${date}.`);
      continue;
    }
    const pages = source.failed_pages;
    const detail = pages === 1 ? "1 página falhou." : `${pages} páginas falharam.`;
    warnings.push(`${sourceNames[id]} carregou parcialmente. ${pages ? detail + " " : ""}Os títulos disponíveis aparecem abaixo.`);
  }
  if (unsupported.length) warnings.push(`Tipo não disponível em ${unsupported.join(", ")}.`);
  if (warnings.length) {
    sourceWarning.textContent = warnings.join(" ");
    sourceWarning.hidden = false;
  }

  const resultCount = currentItems.length === 1 ? "1 título" : `${currentItems.length} títulos`;
  const dubbedCount = dubbed === 1 ? "1 dublado" : `${dubbed} dublados`;
  const episodes = data.suggested_episodes ?? [];
  const suggestionCount = episodes.length === 1 ? "1 sugestão" : `${episodes.length} sugestões`;
  resultsSummary.textContent = [resultCount, dubbedCount, episodes.length && suggestionCount].filter(Boolean).join(" · ");
  episodeList.innerHTML = episodes.map(renderEpisode).join("");
  episodeSuggestions.hidden = episodes.length === 0;

  if (!currentItems.length) {
    renderMessage(
      "Nenhum dorama encontrado",
      "Tente outro título, escolha outro site ou limpe os filtros.",
      "reset",
      "Limpar filtros",
    );
    return;
  }

  resultsGrid.replaceChildren();
  appendResults();
}

function renderEpisode(item) {
  const title = escapeHtml(item.title);
  const source = escapeHtml(sourceNames[item.source] ?? "Catálogo");
  const start = escapeHtml(item.start);
  const end = escapeHtml(item.end);
  const episode = start === end ? `Episódio ${start}` : `Episódios ${start}–${end}`;
  return `
    <li>
      <a class="episode-link" href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">
        <span class="episode-number">${episode} <span aria-hidden="true">↗</span></span>
        <strong class="episode-name" title="${title}">${title}</strong>
        <span class="episode-source">${source}</span>
      </a>
    </li>
  `;
}

function renderCard(item) {
  const source = escapeHtml(sourceNames[item.source] ?? "Catálogo");
  const monogram = sourceMarks[item.source] ?? "DP";
  const title = (item.title || "").trim() || "Título indisponível";
  const displayTitle = item.is_dubbed
    ? title.replace(/^[(\[]\s*(?:dublad[oa]|dobrad[oa])(?:\s+pt(?:[\s-]*br)?)?\s*[)\]]\s*/i, "") || title
    : title;
  const hasAudioMetadata = !["narto", "dailymotion"].includes(item.source);
  const language = item.is_dubbed
    ? (hasAudioMetadata ? "Dublado PT" : "Dublado")
    : (hasAudioMetadata ? "Leg. / outro" : "Áudio não informado");
  const media = item.image
    ? `<img src="${escapeHtml(item.image)}" alt="" width="320" height="480" loading="lazy" decoding="async" referrerpolicy="no-referrer" />`
    : "";
  const details = [mediaTypes[item.media_type], item.episodes && `${item.episodes} eps.`].filter(Boolean).join(" · ");

  return `
    <a class="card" data-source="${escapeHtml(item.source)}"
       href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">
      <div class="card-media">
        <div class="cover-art" aria-hidden="true"><span>${monogram}</span></div>
        ${media}
        <span class="card-language${item.is_dubbed ? " is-dubbed" : ""}">${language}</span>
        <span class="cover-source"><span aria-hidden="true"></span>${source}</span>
      </div>
      <div class="card-body">
        <h3 class="card-title" title="${escapeHtml(title)}">${escapeHtml(displayTitle)}</h3>
        <div class="card-meta"><span>${escapeHtml(details || (item.source === "dailymotion" ? "Ver vídeo" : "Ver na fonte"))}</span><span class="card-arrow" aria-hidden="true">↗</span></div>
      </div>
    </a>
  `;
}

function appendResults(moveFocus = false) {
  const start = visibleCount;
  const next = currentItems.slice(start, start + batchSize);
  resultsGrid.insertAdjacentHTML("beforeend", next.map(renderCard).join(""));
  const animatedCards = Array.from(resultsGrid.children).slice(start, start + animatedCardCount);
  for (const [index, card] of animatedCards.entries()) {
    card.style.setProperty("--reveal-order", index % 6);
    if (cardObserver) cardObserver.observe(card);
    else card.classList.add("reveal");
  }
  visibleCount += next.length;
  resultsProgress.textContent = `${visibleCount} de ${currentItems.length} títulos exibidos`;
  showMore.hidden = visibleCount === currentItems.length;
  resultsMore.hidden = currentItems.length <= batchSize;
  if (moveFocus) resultsGrid.children[start]?.focus();
}

function syncGenrePills() {
  for (const pill of genrePills.querySelectorAll(".pill")) {
    const active = pill.dataset.genre === genreSelect.value;
    pill.classList.toggle("active", active);
    pill.setAttribute("aria-pressed", String(active));
  }
}

function syncTypeShortcuts() {
  for (const button of typeButtons) {
    button.setAttribute("aria-pressed", String(button.dataset.type === typeSelect.value));
  }
}

async function runSearch() {
  activeSearchController?.abort();
  cardObserver?.disconnect();
  const controller = new AbortController();
  activeSearchController = controller;

  const params = readSearchParams();
  const source = sourceNames[params.get("source")];
  resultsGrid.setAttribute("aria-busy", "true");
  resultsGrid.innerHTML = loadingMarkup;
  visibleCount = 0;
  currentItems = [];
  sourceWarning.hidden = true;
  episodeSuggestions.hidden = true;
  episodeList.replaceChildren();
  resultsMore.hidden = true;
  searchBtn.disabled = true;
  searchLabel.textContent = "Buscando…";
  resultsSummary.textContent = source ? `Consultando ${source}…` : "Consultando os catálogos…";

  try {
    const response = await fetch(`/api/search?${params}`, { signal: controller.signal });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    if (controller === activeSearchController) renderResults(data);
  } catch (error) {
    if (error.name === "AbortError" || controller !== activeSearchController) return;
    resultsSummary.textContent = "Falha na busca";
    renderMessage(
      "Não foi possível buscar os doramas",
      "Confira se o servidor local está rodando e tente novamente.",
      "retry",
      "Tentar novamente",
    );
  } finally {
    if (controller === activeSearchController) {
      searchBtn.disabled = false;
      searchLabel.textContent = "Buscar";
      resultsGrid.setAttribute("aria-busy", "false");
    }
  }
}

async function loadFilters() {
  reloadFilters.disabled = true;
  try {
    const response = await fetch("/api/meta");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const { genres = [], types = [], quick_genres: quickGenres } = await response.json();

    const renderOptions = (options) => options
      .map(({ id, label }) => `<option value="${escapeHtml(id)}">${escapeHtml(label)}</option>`)
      .join("");
    const genre = genreSelect.value;
    const type = typeSelect.value;
    const groups = new Map();
    for (const option of genres) {
      const group = option.group || "";
      if (!groups.has(group)) groups.set(group, []);
      groups.get(group).push(option);
    }
    genreSelect.innerHTML = Array.from(groups, ([group, options]) => group
      ? `<optgroup label="${escapeHtml(group)}">${renderOptions(options)}</optgroup>`
      : renderOptions(options)).join("");
    typeSelect.innerHTML = renderOptions(types);
    genreSelect.value = genres.some((option) => option.id === genre) ? genre : "";
    typeSelect.value = types.some((option) => option.id === type) ? type : "";
    genreSelect.disabled = false;
    typeSelect.disabled = false;
    for (const button of typeButtons) {
      button.hidden = !types.some(({ id }) => id === button.dataset.type);
    }
    typeShortcuts.hidden = typeButtons.every((button) => button.hidden);
    syncTypeShortcuts();
    filterStatus.hidden = true;

    const genreById = new Map(genres.map(option => [option.id, option]));
    const shortcuts = quickGenres ? quickGenres.map(id => genreById.get(id)).filter(Boolean) : genres.slice(1, 8);
    genrePills.innerHTML = shortcuts
      .map(({ id, label }) => `<button type="button" class="pill" data-genre="${escapeHtml(id)}">${escapeHtml(label)}</button>`)
      .join("");
    syncGenrePills();
  } catch {
    genreSelect.disabled = true;
    typeSelect.disabled = true;
    typeShortcuts.hidden = true;
    filterStatus.hidden = false;
  } finally {
    reloadFilters.disabled = false;
  }
}

async function init() {
  await loadFilters();
  if (!activeSearchController) await runSearch();
}

reloadFilters.addEventListener("click", async () => {
  await loadFilters();
  if (filterStatus.hidden) genreSelect.focus();
});
showMore.addEventListener("click", () => appendResults(true));

genrePills.addEventListener("click", (event) => {
  const button = event.target.closest(".pill");
  if (!button) return;
  genreSelect.value = genreSelect.value === button.dataset.genre ? "" : button.dataset.genre;
  syncGenrePills();
  runSearch();
});

genreSelect.addEventListener("change", () => {
  syncGenrePills();
  runSearch();
});
typeShortcuts.addEventListener("click", (event) => {
  const button = event.target.closest("[data-type]");
  if (!button) return;
  typeSelect.value = typeSelect.value === button.dataset.type ? "" : button.dataset.type;
  typeSelect.dispatchEvent(new Event("change"));
});

typeSelect.addEventListener("change", () => {
  syncTypeShortcuts();
  runSearch();
});
sourceOptions.addEventListener("change", runSearch);
dubOnlyCheckbox.addEventListener("change", runSearch);

form.addEventListener("submit", (event) => {
  event.preventDefault();
  runSearch();
  resultsTitle.focus({ preventScroll: true });
  resultsTitle.scrollIntoView({
    behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
    block: "start",
  });
});

resultsGrid.addEventListener("click", (event) => {
  const action = event.target.closest("[data-action]")?.dataset.action;
  if (!action) return;
  if (action === "enter-title") {
    qInput.focus();
    return;
  }
  if (action === "reset") {
    form.reset();
    syncGenrePills();
  } else if (action === "clear-type") {
    typeSelect.value = "";
  }
  syncTypeShortcuts();
  qInput.focus();
  runSearch();
});

resultsGrid.addEventListener("error", (event) => {
  if (event.target instanceof HTMLImageElement) event.target.remove();
}, true);

init();
