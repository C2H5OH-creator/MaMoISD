import { fetchJson, requestJson } from "./api.js";
import { invalidateBomResult, selectBomConfiguration } from "./bom.js";
import { els, isAdmin, state } from "./state.js";
import { escapeHtml } from "./utils.js";

function message(text, error = false) {
  els.configurationMessage.textContent = text;
  els.configurationMessage.classList.toggle("is-error", error);
}

function selectedTemplate() {
  return state.configuration.templates.find((item) => item.id === Number(els.configurationTemplate.value));
}

function context() {
  return `${state.bom.sessionId}:${state.bom.product?.id}:${state.bom.versionId}`;
}

function current(key, requestId) {
  return els.bomDialog.open && context() === key && requestId === state.configuration.requestId;
}

function configurationValues() {
  return Object.fromEntries((selectedTemplate()?.parameters ?? []).map((parameter) => {
    const value = els.configurationForm.elements.namedItem(parameter.code).value.trim();
    return [parameter.code, ["integer", "real"].includes(parameter.type) ? value.replace(",", ".") : value];
  }));
}

function renderParameters() {
  const template = selectedTemplate();
  els.configurationForm.hidden = !template;
  els.configurationSave.hidden = !template || !isAdmin();
  els.configurationApiLink.hidden = !isAdmin();
  els.configurationFields.innerHTML = (template?.parameters ?? []).map((parameter) => {
    const values = parameter.values ?? [];
    const control = values.length ? `<select name="${parameter.code}" required>${values.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`).join("")}</select>` :
      `<input name="${parameter.code}" type="text" maxlength="255" required ${["integer", "real"].includes(parameter.type) ? 'inputmode="decimal"' : ""} />`;
    const range = parameter.minimum !== null || parameter.maximum !== null ? ` (${parameter.minimum ?? "…"} — ${parameter.maximum ?? "…"})` : "";
    return `<label>${escapeHtml(parameter.name + range)}${control}</label>`;
  }).join("");
  els.configurationName.value = "";
}

async function loadVariants(key, requestId) {
  const template = selectedTemplate();
  if (!template) return;
  const variants = await fetchJson(`/database/configuration-templates/${template.id}/variants`);
  if (!current(key, requestId) || selectedTemplate()?.id !== template.id) return;
  state.configuration.variants = variants;
  els.configurationVariants.innerHTML = '<option value="">Вариант не выбран</option>' + variants.map((variant) => `<option value="${variant.id}">${escapeHtml(variant.name)}</option>`).join("");
}

async function loadTemplates() {
  if (!state.bom.product || !els.bomDialog.open || state.configuration.context === context()) return;
  state.configuration.context = context();
  state.configuration.busy = false;
  els.configurationSaveButton.disabled = false;
  const key = context();
  const requestId = ++state.configuration.requestId;
  document.dispatchEvent(new CustomEvent("product-configuration-status", { detail: "Загрузка параметров конфигурации…" }));
  try {
    const query = state.bom.versionId === null ? "" : `?version_id=${state.bom.versionId}`;
    const templates = await fetchJson(`/database/products/${state.bom.product.id}/configuration-templates${query}`);
    if (!current(key, requestId)) return;
    state.configuration.templates = templates;
    els.configurationPanel.hidden = !templates.length;
    document.dispatchEvent(new CustomEvent("product-configuration-status", { detail: templates.length ? "" : "Для этой версии шаблоны конфигурации не заданы." }));
    els.configurationTemplate.innerHTML = templates.map((template) => `<option value="${template.id}">${escapeHtml(template.name)}</option>`).join("");
    renderParameters();
    message("Выберите параметры и рассчитайте вариант. Сохранённые варианты неизменяемы.");
    await loadVariants(key, requestId);
  } catch (error) {
    if (current(key, requestId)) {
      message(error.message, true);
      document.dispatchEvent(new CustomEvent("product-configuration-status", { detail: `Не удалось загрузить конфигурации: ${error.message}` }));
    }
  }
}

async function saveVariant() {
  const template = selectedTemplate();
  if (!isAdmin() || !template || state.configuration.busy) return;
  const name = els.configurationName.value.trim();
  if (!name) { message("Укажите название сохраняемого варианта.", true); return; }
  if (!els.configurationForm.reportValidity()) return;
  const key = context();
  const requestId = state.configuration.requestId;
  const configuration = configurationValues();
  state.configuration.busy = true;
  els.configurationSaveButton.disabled = true;
  try {
    const variant = await requestJson(`/database/configuration-templates/${template.id}/variants`, "POST", { name, configuration });
    if (!current(key, requestId)) return;
    await loadVariants(key, requestId);
    if (!current(key, requestId)) return;
    els.configurationVariants.value = String(variant.id);
    await selectBomConfiguration({ template_id: template.id, variant_id: variant.id, configuration });
    if (current(key, requestId)) message("Вариант сохранён. Изменения параметров можно сохранить отдельным новым вариантом.");
  } catch (error) { if (current(key, requestId)) message(error.message, true); }
  finally { if (els.bomDialog.open && context() === key) { state.configuration.busy = false; els.configurationSaveButton.disabled = false; } }
}

export function initConfiguration() {
  document.addEventListener("bom-context-ready", loadTemplates);
  els.configurationFields.addEventListener("input", () => {
    ++state.configuration.requestId;
    els.configurationVariants.value = "";
    invalidateBomResult({ clearConfiguration: true });
    message("Параметры изменены. Рассчитайте или выберите вариант заново.");
  });
  els.configurationTemplate.addEventListener("change", async () => {
    const requestId = ++state.configuration.requestId;
    const key = context();
    state.configuration.busy = false;
    els.configurationSaveButton.disabled = false;
    renderParameters();
    await selectBomConfiguration(null);
    try { await loadVariants(key, requestId); } catch (error) { if (current(key, requestId)) message(error.message, true); }
  });
  els.configurationForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const template = selectedTemplate();
    if (!template) return;
    const key = context();
    const requestId = state.configuration.requestId;
    const ok = await selectBomConfiguration({ template_id: template.id, configuration: configurationValues() });
    if (!current(key, requestId)) return;
    message(ok ? "Предварительный расчёт. Вариант ещё не сохранён." : "Конфигурация не рассчитана. Проверьте сообщение об ограничениях ниже.", !ok);
  });
  els.configurationReset.addEventListener("click", () => selectBomConfiguration(null));
  els.configurationSaveButton.addEventListener("click", saveVariant);
  els.configurationShowVariant.addEventListener("click", async () => {
    const variant = state.configuration.variants.find((item) => item.id === Number(els.configurationVariants.value));
    const template = selectedTemplate();
    if (!variant || !template) { message("Выберите сохранённый вариант.", true); return; }
    for (const [code, value] of Object.entries(variant.configuration)) els.configurationForm.elements.namedItem(code).value = value;
    const key = context();
    const requestId = state.configuration.requestId;
    const ok = await selectBomConfiguration({ template_id: template.id, variant_id: variant.id, configuration: variant.configuration });
    if (current(key, requestId)) message(ok ? `Сохранённый вариант: ${variant.name}` : "Не удалось загрузить сохранённый вариант.", !ok);
  });
}
