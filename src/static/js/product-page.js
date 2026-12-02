import { openBom } from "./bom.js";
import { openTechnology } from "./technology.js";
import { els, isAdmin, state } from "./state.js";
import { escapeHtml, getCategoryName, getParameterValueText } from "./utils.js";
import { formatBomMoney } from "./decimal.js";

const page = document.querySelector("#productPage");
const tabs = document.querySelector("#productTabs");
const panels = {
  overview: document.querySelector("#productOverviewPanel"),
  characteristics: document.querySelector("#productCharacteristics"),
  configuration: document.querySelector("#productConfiguration"),
  bom: document.querySelector("#productBom"),
  technology: document.querySelector("#productTechnology"),
  management: document.querySelector("#productManagement"),
};
let activeTab = "overview";
let technologyProductId = null;

function arrangePanels() {
  panels.bom.append(els.bomDialog);
  els.bomDialog.querySelector(".bom-heading").hidden = true;
  els.bomDescription.hidden = true;
  els.bomOpenTechnology.hidden = true;
  panels.configuration.append(els.configurationPanel, els.orderCreatePanel, els.orderCreateStatus);
  const configurationEmpty = document.createElement("p");
  configurationEmpty.id = "productConfigurationEmpty";
  configurationEmpty.textContent = "Для этой версии шаблоны конфигурации не заданы.";
  panels.configuration.prepend(configurationEmpty);
  panels.management.append(els.bomAdmin);
  panels.technology.append(els.technologyDialog);
  els.technologyDialog.querySelector(".bom-heading").hidden = true;
  const note = document.createElement("p");
  note.className = "bom-help";
  note.textContent = "Маршрут привязан к изделию, а не к версии или выбранному варианту исполнения.";
  els.technologyDialog.prepend(note);
  panels.management.append(els.technologyAdmin);
}

function renderProduct(product) {
  const name = escapeHtml(product.name);
  document.title = `${product.name} — Mispris Market`;
  document.querySelector("#productOverview").innerHTML = `
    <p class="eyebrow">${escapeHtml(getCategoryName(product.category_id))}</p>
    <h1>${name}</h1>
    <p class="product-price">Цена каталога: ${formatBomMoney(product.price)}</p>`;
  panels.overview.innerHTML = `
    <h2>Об изделии</h2>
    <p>${escapeHtml(product.description || "Описание изделия не заполнено.")}</p>
    <p>Остаток: ${escapeHtml(String(product.quantity))} · ${product.status === "active" ? "Активное изделие" : "Черновик"}</p>
    <p class="bom-help">Каталожная цена и расчётная стоимость состава могут отличаться.</p>`;
  const values = product.parameter_values ?? [];
  panels.characteristics.innerHTML = `<h2>Характеристики</h2>` + (values.length
    ? `<dl class="product-characteristics">${values.map((value) => `<div><dt>${escapeHtml(value.parameter?.name ?? `Параметр #${value.parameter_id}`)}</dt><dd>${escapeHtml(getParameterValueText(value))}</dd></div>`).join("")}</dl>`
    : "<p>Характеристики не заданы.</p>");
}

function selectTab(name) {
  if (!panels[name] || (name === "management" && !isAdmin())) name = "overview";
  activeTab = name;
  for (const [key, panel] of Object.entries(panels)) panel.hidden = key !== name;
  for (const button of tabs.querySelectorAll("button")) {
    if (button.dataset.tab === name) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  if ((name === "technology" || name === "management") && state.bom.product && technologyProductId !== state.bom.product.id) {
    technologyProductId = state.bom.product.id;
    openTechnology(technologyProductId);
  }
}

function openPage(id, tab = "overview", push = true) {
  if (!Number.isSafeInteger(id) || id <= 0) return;
  if (push && location.pathname !== `/products/${id}`) history.pushState({}, "", `/products/${id}`);
  document.body.classList.add("product-page-active");
  page.hidden = false;
  technologyProductId = null;
  ++state.technology.sessionId;
  ++state.technology.requestId;
  els.technologyDialog.removeAttribute("open");
  state.bom.product = null;
  document.querySelector("#productOverview").innerHTML = "<h1>Загрузка изделия…</h1>";
  panels.overview.innerHTML = "";
  panels.characteristics.innerHTML = "";
  selectTab(tab);
  openBom(id).then(() => {
    if ((activeTab === "technology" || activeTab === "management") && state.bom.product?.id === id && technologyProductId !== id) {
      technologyProductId = id;
      openTechnology(id);
    }
  });
  window.scrollTo(0, 0);
}

function showLocation() {
  const match = location.pathname.match(/^\/products\/(\d+)\/?$/);
  if (match) openPage(Number(match[1]), "overview", false);
  else {
    ++state.bom.sessionId;
    ++state.technology.sessionId;
    els.bomDialog.removeAttribute("open");
    els.technologyDialog.removeAttribute("open");
    document.body.classList.remove("product-page-active");
    page.hidden = true;
    document.title = "Mispris Market";
  }
}

export function initProductPage() {
  arrangePanels();
  tabs.addEventListener("click", (event) => {
    const button = event.target.closest("[data-tab]");
    if (button) selectTab(button.dataset.tab);
  });
  document.addEventListener("product-page-tab", (event) => selectTab(event.detail));
  document.addEventListener("product-page-navigate", (event) => openPage(event.detail.id, event.detail.tab));
  document.addEventListener("product-page-loaded", (event) => {
    const product = event.detail;
    if (location.pathname !== `/products/${product.id}`) {
      history.pushState({}, "", `/products/${product.id}`);
      technologyProductId = null;
      ++state.technology.sessionId;
      els.technologyDialog.removeAttribute("open");
    }
    renderProduct(product);
  });
  document.addEventListener("product-page-error", (event) => {
    document.querySelector("#productOverview").textContent = `Не удалось загрузить изделие: ${event.detail}`;
  });
  document.addEventListener("product-configuration-status", (event) => {
    const empty = document.querySelector("#productConfigurationEmpty");
    empty.hidden = !event.detail;
    empty.textContent = event.detail;
  });
  document.addEventListener("data-loaded", () => { if (!page.hidden && state.bom.product) renderProduct(state.bom.product); });
  document.addEventListener("auth-state-changed", () => {
    tabs.querySelector('[data-tab="management"]').hidden = !isAdmin();
    if (activeTab === "management" && !isAdmin()) selectTab("overview");
  });
  window.addEventListener("popstate", showLocation);
  for (const link of document.querySelectorAll(".topbar a[href^='#'], .mobile-nav a[href^='#']")) {
    link.setAttribute("href", `/${link.getAttribute("href")}`);
  }
  showLocation();
}
