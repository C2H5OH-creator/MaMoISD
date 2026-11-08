import { loadData } from "./data.js";
import { fetchJson, requestJson, submitJson } from "./api.js";
import { formatBomMoney, formatDecimal, positiveDecimal } from "./decimal.js";
import { els, isAdmin, state } from "./state.js";
import { escapeHtml } from "./utils.js";

function status(message, error = false) {
  els.bomStatus.textContent = message;
  els.bomStatus.classList.toggle("is-error", error);
}

function current(session) {
  return els.bomDialog.open && state.bom.sessionId === session;
}

function selectedVersion() {
  return state.bom.versions.find((version) => version.id === state.bom.versionId);
}

function defaultVersion(versions) {
  return versions.filter((version) => version.status === "approved").at(-1) ?? versions.at(-1);
}

function versionOptions(versions) {
  return versions.map((version) => `<option value="${version.id}">Версия ${version.version_number} — ${version.status === "approved" ? "утверждена" : "черновик"}</option>`).join("");
}

function renderVersions() {
  els.bomVersion.innerHTML = versionOptions(state.bom.versions) || '<option value="">Версий пока нет</option>';
  els.bomVersion.value = String(state.bom.versionId ?? "");
}

function refreshLocks() {
  const { busy, loading } = state.bom;
  for (const control of els.bomControls.querySelectorAll("input,select,button")) control.disabled = busy;
  els.bomVersion.disabled = busy || !state.bom.versions.length;
  const version = selectedVersion();
  for (const control of els.bomAdmin.querySelectorAll("input,select,button")) control.disabled = busy || loading;
  els.bomCloneVersion.disabled = busy || loading || version?.status !== "approved";
  els.bomApproveVersion.disabled = busy || loading || version?.status !== "draft";
  els.bomNoteForm.hidden = !version;
  els.bomModificationForm.hidden = version?.status !== "approved";
  els.bomBaseLink.disabled = busy || loading;
  els.bomItemFields.disabled = busy || loading || state.bom.editorMode === "delete";
  els.bomCreateComponentVersion.disabled = busy || loading || !els.bomComponentProduct.value;
  els.bomItemSave.disabled = busy || loading || (state.bom.editorMode !== "delete" && (state.bom.componentLoading || !els.bomComponentVersion.value));
}

function resetEditor() {
  ++state.bom.componentRequestId;
  state.bom.editingItemId = null;
  state.bom.editorMode = "add";
  state.bom.componentLoading = false;
  els.bomItemForm.reset();
  els.bomEditorTitle.textContent = "Добавить позицию";
  els.bomItemSave.textContent = "Добавить позицию";
  els.bomComponentProduct.innerHTML = '<option value="">Найдите и выберите компонент</option>';
  els.bomComponentVersion.innerHTML = '<option value="">Сначала выберите изделие</option>';
  const positions = state.bom.tree.filter((row) => row.level === 1).map((row) => row.position);
  els.bomItemForm.elements.position.value = positions.length ? Math.min(2147483647, Math.max(...positions) + 10) : 0;
  refreshLocks();
}

function renderAdmin() {
  els.bomAdmin.hidden = !isAdmin() || Boolean(state.bom.configurationSelection);
  els.bomHistory.hidden = Boolean(state.bom.configurationSelection);
  const version = selectedVersion();
  els.bomBaseInfo.hidden = !version?.base_version_id;
  els.bomBaseLabel.textContent = version?.base_version_id ? `Модификация на основе базовой версии #${version.base_version_id}.` : "";
  els.bomReadOnly.hidden = !version || version.status === "draft";
  els.bomEditor.hidden = !version || version.status !== "draft";
  els.bomDirectItems.innerHTML = state.bom.tree.filter((row) => row.level === 1).map((row) => `
    <div class="bom-direct-row">
      <span>${escapeHtml(row.product.name)} · ${formatDecimal(row.quantity)} / ${formatDecimal(row.for_quantity)} ${escapeHtml(row.unit.short_name)}${row.is_base ? " · из базы" : ""}</span>
      <div class="form-actions"><button type="button" class="button ghost" data-bom-action="edit" data-id="${row.id}">Изменить</button>
      <button type="button" class="button ghost" data-bom-action="delete" data-id="${row.id}">Удалить</button></div>
    </div>`).join("");
  refreshLocks();
}

function renderResults() {
  const { tree, calculation } = state.bom;
  const totals = calculation ? `<div class="bom-totals">
    <div><span>Комплектующие</span><strong id="bomComponentsCost">${formatBomMoney(calculation.components_cost)}</strong></div>
    <div><span>Работы</span><strong id="bomServicesCost">${formatBomMoney(calculation.services_cost)}</strong></div>
    <div><span>Итого по составу</span><strong id="bomTotalCost">${formatBomMoney(calculation.total_cost)}</strong></div>
  </div>` : '<p class="is-error">Сводный расчёт недоступен. Проверьте единицы измерения и состав.</p>';
  const treeRows = tree.map((row) => `<tr>
    <td class="bom-name" style="--bom-level:${Math.min(row.level - 1, 12)}"><strong>${escapeHtml(row.product.name)}</strong>
      <small>${escapeHtml(row.product.designation)} · уровень ${row.level} · норма ${formatDecimal(row.quantity)} на ${formatDecimal(row.for_quantity)}${row.product.product_kind === "service" ? " · услуга" : ""}</small></td>
    <td>${formatDecimal(row.calculated_quantity)}</td><td>${escapeHtml(row.unit.short_name)}</td>
    <td>${formatBomMoney(row.unit_price)}</td><td>${formatBomMoney(row.line_cost)}</td></tr>`).join("");
  const norms = (calculation?.items ?? []).map((row) => `<tr><td>${escapeHtml(row.product.name)}${row.is_stock_item ? "" : " · работа"}</td>
    <td>${formatDecimal(row.quantity)}</td><td>${escapeHtml(row.unit.short_name)}</td><td>${formatBomMoney(row.line_cost)}</td></tr>`).join("");
  els.bomResults.innerHTML = totals + (tree.length ? `
    <h3>Дерево состава</h3><p class="bom-help">Стоимость узла включает его компоненты. Общий итог учитывает только конечные позиции.</p>
    <div class="bom-table-wrap"><table id="bomTreeTable"><caption>Состав на ${escapeHtml(formatDecimal(state.bom.productionQuantity))} ед. выпуска</caption>
      <thead><tr><th>Изделие</th><th>Количество</th><th>Единица</th><th>Цена за единицу</th><th>Стоимость</th></tr></thead><tbody>${treeRows}</tbody></table></div>
    <h3>Сводные нормы</h3><div class="bom-table-wrap"><table id="bomNormsTable"><caption>Потребность по всем путям состава</caption>
      <thead><tr><th>Компонент или работа</th><th>Количество</th><th>Единица</th><th>Стоимость</th></tr></thead><tbody>${norms}</tbody></table></div>` :
    '<p class="empty">Спецификация пока не заполнена. Цена каталога указана отдельно от стоимости состава.</p>');
  els.bomResults.hidden = false;
}

function renderHistory(result) {
  if (result.status === "rejected") { els.bomHistoryEntries.textContent = "Не удалось загрузить историю."; return; }
  const labels = { add: "добавление", remove: "удаление", replace: "замена", change_quantity: "изменение нормы/порядка", approve: "утверждение", clone: "копирование", note: "примечание", modification: "модификация" };
  els.bomHistoryEntries.innerHTML = result.value.length ? result.value.map((change) => `<article class="bom-direct-row"><div>
    <strong>${escapeHtml(change.description)}</strong><p>${escapeHtml(change.reason)}</p>
    <small>${escapeHtml(change.created_at)} · ${change.operations.map((operation) => labels[operation.operation] ?? operation.operation).map(escapeHtml).join(", ")}</small>
  </div></article>`).join("") : "История пока пуста.";
}

async function reloadBom(reset = false) {
  const requestId = ++state.bom.requestId;
  const session = state.bom.sessionId;
  state.bom.loading = true;
  els.bomResults.hidden = true;
  refreshLocks();
  status("Загрузка состава и расчёт…");
  try {
    const quantity = positiveDecimal(els.bomQuantity.value);
    const query = new URLSearchParams({ production_quantity: quantity });
    const payload = { production_quantity: quantity };
    if (state.bom.versionId !== null) {
      query.set("version_id", state.bom.versionId);
      payload.version_id = state.bom.versionId;
    }
    const productId = state.bom.product.id;
    let results;
    const selection = state.bom.configurationSelection;
    if (selection) {
      let view;
      if (selection.variant_id) {
        const variantQuery = new URLSearchParams({ production_quantity: quantity });
        const [tree, calculation] = await Promise.all([
          fetchJson(`/database/configuration-variants/${selection.variant_id}/bom?${variantQuery}`),
          submitJson(`/database/configuration-variants/${selection.variant_id}/calculate`, { production_quantity: quantity }),
        ]);
        view = { tree, calculation };
      } else {
        view = await submitJson(`/database/configuration-templates/${selection.template_id}/preview`, {
          configuration: selection.configuration, production_quantity: quantity,
        });
      }
      results = [view.tree, view.calculation, []].map((value) => ({ status: "fulfilled", value }));
    } else {
      results = await Promise.allSettled([
        fetchJson(`/database/products/${productId}/bom?${query}`),
        submitJson(`/database/products/${productId}/bom/calculate`, payload),
        state.bom.versionId === null ? Promise.resolve([]) : fetchJson(`/database/product-versions/${state.bom.versionId}/changes`),
      ]);
    }
    const [tree, calculation, history] = results;
    if (!current(session) || requestId !== state.bom.requestId) return;
    if (tree.status === "rejected") throw tree.reason;
    state.bom.productionQuantity = quantity;
    state.bom.tree = tree.value;
    state.bom.calculation = calculation.status === "fulfilled" ? calculation.value : null;
    renderResults();
    renderHistory(history);
    renderAdmin();
    if (reset) resetEditor();
    status(calculation.status === "fulfilled" ? "Расчёт выполнен." : `Ошибка сводных норм: ${calculation.reason.message}`, calculation.status === "rejected");
    return calculation.status === "fulfilled";
  } catch (error) {
    if (current(session) && requestId === state.bom.requestId) status(error.message, true);
  } finally {
    if (current(session) && requestId === state.bom.requestId) {
      state.bom.loading = false;
      refreshLocks();
      document.dispatchEvent(new Event("bom-context-ready"));
    }
  }
}

export async function selectBomConfiguration(selection) {
  state.bom.configurationSelection = selection;
  els.bomAdmin.hidden = Boolean(selection) || !isAdmin();
  els.bomHistory.hidden = Boolean(selection);
  return reloadBom();
}

async function openBom(productId, preferredVersionId = null) {
  const session = ++state.bom.sessionId;
  ++state.bom.requestId;
  ++state.bom.componentRequestId;
  Object.assign(state.bom, { configurationSelection: null, product: null, versions: [], versionId: null, tree: [], calculation: null, busy: false, loading: true });
  els.bomResults.hidden = true;
  els.bomAdmin.hidden = true;
  els.bomBaseInfo.hidden = true;
  els.configurationPanel.hidden = true;
  els.bomVersion.innerHTML = '<option value="">Загрузка…</option>';
  els.bomTitle.textContent = "Загрузка изделия…";
  els.bomDescription.textContent = "";
  els.bomQuantity.value = "1";
  els.bomVersionForm.reset();
  els.bomNoteForm.reset();
  els.bomModificationForm.reset();
  els.bomHistoryEntries.textContent = "Загрузка…";
  if (!els.bomDialog.open) els.bomDialog.showModal();
  refreshLocks();
  status("Загрузка изделия…");
  try {
    const [product, versions, units] = await Promise.all([
      fetchJson(`/database/products/${productId}`), fetchJson(`/database/products/${productId}/versions`), fetchJson("/database/measurement-units"),
    ]);
    if (!current(session)) return;
    if (preferredVersionId !== null && !versions.some((version) => version.id === preferredVersionId)) throw new Error("Выбранная версия больше недоступна.");
    Object.assign(state.bom, { product, versions, versionId: preferredVersionId ?? defaultVersion(versions)?.id ?? null });
    els.bomTitle.textContent = product.name;
    els.bomDescription.textContent = `${product.description ?? ""} Цена каталога: ${formatBomMoney(product.price)}.`;
    els.bomUnit.innerHTML = '<option value="">Выберите единицу</option>' + units.map((unit) => `<option value="${unit.id}">${escapeHtml(unit.full_name)} (${escapeHtml(unit.short_name)})</option>`).join("");
    renderVersions();
    await reloadBom(true);
  } catch (error) {
    if (current(session)) { state.bom.loading = false; status(error.message, true); refreshLocks(); }
  }
}

async function mutate(request, selectCreatedVersion = false) {
  if (!isAdmin()) { status("Для изменения состава войдите как администратор.", true); return; }
  if (state.bom.busy || state.bom.loading || !state.bom.product) return;
  const session = state.bom.sessionId;
  state.bom.busy = true;
  refreshLocks();
  status("Сохранение…");
  try {
    const response = await request();
    if (!current(session)) return;
    const versions = await fetchJson(`/database/products/${state.bom.product.id}/versions`);
    if (!current(session)) return;
    state.bom.versions = versions;
    if (selectCreatedVersion) state.bom.versionId = response.id;
    renderVersions();
    await reloadBom(true);
  } catch (error) {
    if (current(session)) status(`Изменение не сохранено: ${error.message}`, true);
  } finally {
    if (current(session)) { state.bom.busy = false; refreshLocks(); }
  }
}

async function loadComponentVersions(productId, chosen = null) {
  const requestId = ++state.bom.componentRequestId;
  const session = state.bom.sessionId;
  state.bom.componentLoading = true;
  els.bomComponentVersion.innerHTML = '<option value="">Загрузка версий…</option>';
  refreshLocks();
  try {
    const versions = await fetchJson(`/database/products/${productId}/versions`);
    if (!current(session) || requestId !== state.bom.componentRequestId || Number(els.bomComponentProduct.value) !== productId) return;
    els.bomComponentVersion.innerHTML = versionOptions(versions) || '<option value="">У компонента нет версий</option>';
    els.bomComponentVersion.value = String(chosen ?? defaultVersion(versions)?.id ?? "");
    refreshLocks();
  } catch (error) {
    if (current(session) && requestId === state.bom.componentRequestId) {
      els.bomComponentVersion.innerHTML = '<option value="">Не удалось загрузить версии</option>';
      status(error.message, true);
    }
  } finally {
    if (current(session) && requestId === state.bom.componentRequestId) {
      state.bom.componentLoading = false;
      refreshLocks();
    }
  }
}

async function findComponents() {
  const requestId = ++state.bom.componentRequestId;
  const session = state.bom.sessionId;
  state.bom.componentLoading = true;
  els.bomComponentProduct.innerHTML = '<option value="">Поиск…</option>';
  els.bomComponentVersion.innerHTML = '<option value="">Сначала выберите изделие</option>';
  refreshLocks();
  try {
    const page = await submitJson("/database/products/search", { query: els.bomComponentSearch.value.trim() || null, limit: 24, offset: 0 });
    if (!current(session) || requestId !== state.bom.componentRequestId) return;
    els.bomComponentProduct.innerHTML = '<option value="">Выберите компонент</option>' + page.items.filter((product) => product.id !== state.bom.product.id)
      .map((product) => `<option value="${product.id}">${escapeHtml(product.name)}</option>`).join("");
    els.bomComponentVersion.innerHTML = '<option value="">Сначала выберите изделие</option>';
    refreshLocks();
    status("Выберите компонент из результатов. Если его нет, уточните название.");
  } catch (error) {
    if (current(session) && requestId === state.bom.componentRequestId) status(error.message, true);
  } finally {
    if (current(session) && requestId === state.bom.componentRequestId) {
      state.bom.componentLoading = false;
      refreshLocks();
    }
  }
}

async function editItem(itemId, mode) {
  const session = state.bom.sessionId;
  const row = state.bom.tree.find((item) => item.id === itemId && item.level === 1);
  if (!row || state.bom.busy || state.bom.loading) return;
  resetEditor();
  state.bom.editingItemId = row.id;
  state.bom.editorMode = mode;
  els.bomEditorTitle.textContent = `${mode === "delete" ? "Удалить" : "Изменить"} позицию: ${row.product.name}`;
  els.bomItemSave.textContent = mode === "delete" ? "Удалить позицию" : "Сохранить позицию";
  els.bomComponentProduct.innerHTML = `<option value="${row.product.id}">${escapeHtml(row.product.name)}</option>`;
  for (const key of ["quantity", "for_quantity", "position", "unit_id"]) els.bomItemForm.elements[key].value = row[key];
  refreshLocks();
  await loadComponentVersions(row.product.id, row.component_version_id);
  if (current(session) && state.bom.editingItemId === row.id) els.bomItemForm.elements.reason.focus();
}

async function saveItem(event) {
  event.preventDefault();
  if (selectedVersion()?.status !== "draft") return;
  const form = els.bomItemForm;
  const reason = form.elements.reason.value.trim();
  if (!reason) { status("Укажите причину изменения.", true); return; }
  const itemId = state.bom.editingItemId;
  if (state.bom.editorMode === "delete") {
    await mutate(() => requestJson(`/database/bom-items/${itemId}`, "DELETE", { reason }));
    return;
  }
  try {
    const payload = { component_version_id: Number(els.bomComponentVersion.value), quantity: positiveDecimal(form.elements.quantity.value),
      for_quantity: positiveDecimal(form.elements.for_quantity.value), unit_id: Number(els.bomUnit.value),
      position: Number(form.elements.position.value), is_base: false, reason };
    await mutate(() => itemId === null ? requestJson("/database/bom-items", "POST", { ...payload, parent_version_id: state.bom.versionId }) :
      requestJson(`/database/bom-items/${itemId}`, "PATCH", payload));
  } catch (error) { status(error.message, true); }
}

async function createComponentVersion() {
  const productId = Number(els.bomComponentProduct.value);
  const reason = els.bomItemForm.elements.reason.value.trim();
  if (!isAdmin() || !productId || state.bom.busy || state.bom.loading) return;
  if (!reason) { status("Сначала укажите причину создания версии компонента.", true); return; }
  const session = state.bom.sessionId;
  state.bom.busy = true;
  refreshLocks();
  try {
    const version = await requestJson("/database/product-versions", "POST", { product_id: productId, reason });
    if (current(session)) { await loadComponentVersions(productId, version.id); status("Версия компонента создана. Теперь можно сохранить позицию."); }
  } catch (error) { if (current(session)) status(error.message, true); }
  finally { if (current(session)) { state.bom.busy = false; refreshLocks(); } }
}

async function createModification(event) {
  event.preventDefault();
  if (!isAdmin() || selectedVersion()?.status !== "approved" || state.bom.busy || state.bom.loading) return;
  const name = els.bomModificationForm.elements.name.value.trim();
  const reason = els.bomModificationForm.elements.reason.value.trim();
  if (!name || !reason) { status("Укажите название модификации и причину создания.", true); return; }
  const session = state.bom.sessionId;
  const baseId = state.bom.versionId;
  state.bom.busy = true;
  refreshLocks();
  let created = null;
  try {
    created = await requestJson(`/database/product-versions/${baseId}/modifications`, "POST", { name, reason });
    if (!current(session)) return;
    await loadData();
    if (current(session)) await openBom(created.product.id, created.version.id);
  } catch (error) {
    if (current(session)) status(`${created ? "Модификация создана, но карточка не обновилась" : "Не удалось создать модификацию"}: ${error.message}`, true);
  } finally {
    if (current(session)) { state.bom.busy = false; refreshLocks(); }
  }
}

function versionAction(action, selectCreatedVersion) {
  if (state.bom.versionId === null) return;
  const reason = els.bomVersionForm.elements.reason.value.trim();
  if (!reason) { status("Укажите причину действия с версией.", true); els.bomVersionForm.elements.reason.focus(); return; }
  mutate(() => requestJson(`/database/product-versions/${state.bom.versionId}/${action}`, "POST", { reason }), selectCreatedVersion);
}

export function initBom() {
  document.addEventListener("click", (event) => {
    const target = event.target.closest('[data-action="view-bom"]');
    if (target) openBom(Number(target.dataset.id));
  });
  els.bomClose.addEventListener("click", () => els.bomDialog.close());
  els.bomDialog.addEventListener("close", () => { ++state.bom.sessionId; ++state.bom.requestId; });
  document.addEventListener("auth-state-changed", () => { if (els.bomDialog.open) els.bomDialog.close(); });
  els.bomControls.addEventListener("submit", (event) => { event.preventDefault(); if (state.bom.product) reloadBom(); });
  els.bomVersion.addEventListener("change", () => {
    state.bom.versionId = Number(els.bomVersion.value) || null;
    state.bom.configurationSelection = null;
    els.configurationPanel.hidden = true;
    state.bom.tree = [];
    state.bom.calculation = null;
    resetEditor();
    renderAdmin();
    reloadBom(true);
  });
  els.bomVersionForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const reason = els.bomVersionForm.elements.reason.value.trim();
    if (!reason) { status("Укажите причину новой версии.", true); return; }
    mutate(() => requestJson("/database/product-versions", "POST", { product_id: state.bom.product.id, reason }), true);
  });
  els.bomModificationForm.addEventListener("submit", createModification);
  els.bomBaseLink.addEventListener("click", async () => {
    const baseId = selectedVersion()?.base_version_id;
    const session = state.bom.sessionId;
    if (!baseId) return;
    try {
      const base = await fetchJson(`/database/product-versions/${baseId}`);
      if (current(session) && selectedVersion()?.base_version_id === baseId) await openBom(base.product_id, base.id);
    } catch (error) { if (current(session)) status(error.message, true); }
  });
  els.bomCloneVersion.addEventListener("click", () => versionAction("draft", true));
  els.bomApproveVersion.addEventListener("click", () => versionAction("approve", false));
  els.bomNoteForm.addEventListener("submit", (event) => {
    event.preventDefault();
    if (state.bom.versionId === null) return;
    const description = els.bomNoteForm.elements.description.value.trim();
    const reason = els.bomNoteForm.elements.reason.value.trim();
    if (!description || !reason) { status("Укажите описание и причину примечания.", true); return; }
    mutate(() => requestJson(`/database/product-versions/${state.bom.versionId}/changes`, "POST", { description, reason }));
  });
  els.bomFindComponent.addEventListener("click", findComponents);
  els.bomComponentSearch.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); findComponents(); } });
  els.bomComponentProduct.addEventListener("change", () => {
    if (els.bomComponentProduct.value) loadComponentVersions(Number(els.bomComponentProduct.value));
    else { ++state.bom.componentRequestId; state.bom.componentLoading = false; els.bomComponentVersion.innerHTML = '<option value="">Сначала выберите изделие</option>'; refreshLocks(); }
  });
  els.bomCreateComponentVersion.addEventListener("click", createComponentVersion);
  els.bomItemForm.addEventListener("submit", saveItem);
  els.bomItemCancel.addEventListener("click", resetEditor);
  els.bomDirectItems.addEventListener("click", (event) => {
    const target = event.target.closest("[data-bom-action]");
    if (target) editItem(Number(target.dataset.id), target.dataset.bomAction);
  });
}
