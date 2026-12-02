import { fetchJson, requestJson, submitJson } from "./api.js";
import { formatBomMoney, formatDecimal, positiveDecimal } from "./decimal.js";
import { els, isAdmin, state } from "./state.js";
import { escapeHtml, fillEnumValueSelect, setAdminMessage } from "./utils.js";

function status(message, error = false) {
  els.technologyStatus.textContent = message;
  els.technologyStatus.classList.toggle("is-error", error);
}

function routeStatus(message, error = false) {
  els.technologyRouteStatus.textContent = message;
  els.technologyRouteStatus.classList.toggle("is-error", error);
}

function current(session) {
  return els.technologyDialog.open && state.technology.sessionId === session;
}

function dictionaries() {
  return state.technology.dictionaries ?? { departments: [], grcs: [], professions: [], rates: [], operationClasses: [] };
}

function selectedOperation() {
  return state.technology.operations.find((operation) => operation.id === state.technology.selectedOperationId) ?? null;
}

function kindBadge(kind) {
  return kind === "purchase"
    ? '<span class="tech-badge is-purchase">Закупка</span>'
    : '<span class="tech-badge">Производство</span>';
}

function optionList(items, placeholder, labelFn) {
  return [`<option value="">${escapeHtml(placeholder)}</option>`]
    .concat(items.map((item) => `<option value="${item.id}">${escapeHtml(labelFn(item))}</option>`))
    .join("");
}

function fillQualificationSelect(select, selectedValue = "") {
  const qualificationEnum = state.enumerations.find((item) => item.name === "Квалификации");
  if (!qualificationEnum) {
    select.innerHTML = '<option value="">Перечисление «Квалификации» не найдено</option>';
    return;
  }
  fillEnumValueSelect(select, selectedValue, qualificationEnum.id);
}

function fillDictionaries() {
  const dict = dictionaries();
  els.technologyOperationForm.elements.operation_class_id.innerHTML = optionList(dict.operationClasses, "Выберите класс", (item) => item.name);
  els.technologyOperationForm.elements.grc_id.innerHTML = optionList(dict.grcs, "Выберите ГРЦ", (item) => item.name);
  els.technologyOperationForm.elements.profession_id.innerHTML = optionList(dict.professions, "Выберите профессию", (item) => item.name);
  fillQualificationSelect(els.technologyOperationForm.elements.qualification_id);
  els.grcDepartmentSelect.innerHTML = optionList(dict.departments, "Не привязан", (item) => item.name);
  els.rateProfessionSelect.innerHTML = optionList(dict.professions, "Выберите профессию", (item) => item.name);
  fillQualificationSelect(els.rateQualificationSelect);
  els.classParentSelect.innerHTML = optionList(dict.operationClasses, "Без родителя", (item) => item.name);
  els.tpClassSelect.innerHTML = optionList(dict.operationClasses, "Выберите класс", (item) => item.name);
  els.tpGrcSelect.innerHTML = optionList(dict.grcs, "Выберите ГРЦ", (item) => item.name);
  els.tpProfessionSelect.innerHTML = optionList(dict.professions, "Выберите профессию", (item) => item.name);
  fillQualificationSelect(els.tpQualificationSelect);
  const numericParameters = state.parameters.filter((parameter) => ["integer", "real"].includes(parameter.parameter_type));
  els.tpParameterSelect.innerHTML = optionList(numericParameters, "Без параметра", (item) => `${item.name} (${item.code})`);
  els.tpResourceParameterSelect.innerHTML = optionList(numericParameters, "Без параметра", (item) => `${item.name} (${item.code})`);
  els.tpResourceUnitSelect.innerHTML = optionList(state.measurementUnits, "Выберите единицу", (item) => `${item.full_name} (${item.short_name})`);
}

// --- Карточка изделия: открытие и отрисовка маршрута ---

function renderRouteSection() {
  const tech = state.technology;
  els.technologyAdmin.hidden = !isAdmin();
  els.technologyOperationDetails.hidden = true;
  const adminNote = tech.typicalProcess
    ? `Изделие использует типовой техпроцесс «${tech.typicalProcess.name}». Собственный маршрут недоступен.`
    : "Добавьте операции или назначьте типовой техпроцесс.";
  routeStatus(tech.operations.length || tech.typicalProcess ? adminNote : "Маршрут не задан.");

  if (tech.typicalProcess) {
    renderTypicalRoute(tech.typicalProcessOperations ?? []);
    return;
  }
  const admin = isAdmin();
  if (!tech.operations.length) {
    els.technologyOperations.innerHTML = '<p class="empty">Операции маршрута пока не добавлены.</p>';
    return;
  }
  const production = tech.operations.filter((operation) => operation.kind !== "purchase");
  const purchases = tech.operations.filter((operation) => operation.kind === "purchase");
  const rows = production.map((operation) => `
    <tr data-tech-action="select-operation" data-id="${operation.id}" class="${operation.id === tech.selectedOperationId ? "is-selected" : ""}" style="cursor: pointer">
      <td>${operation.position}</td>
      <td>${escapeHtml(operation.name ?? "—")}</td>
      <td>${escapeHtml(operation.operation_class_name ?? "—")}</td>
      <td>${escapeHtml(operation.grc_name ?? "—")}</td>
      <td>${escapeHtml(operation.profession_name ?? "—")}${operation.qualification ? ` · ${escapeHtml(operation.qualification)}` : ""}</td>
      <td>${operation.setup_time !== null ? formatDecimal(operation.setup_time) : "—"}</td>
      <td>${operation.piece_time !== null ? formatDecimal(operation.piece_time) : "—"}</td>
      <td>${escapeHtml(operation.service_product_name ?? "—")}</td>
      ${admin ? `<td><div class="form-actions">
        <button type="button" class="button ghost" data-tech-action="edit-operation" data-id="${operation.id}">Изменить</button>
        <button type="button" class="button ghost" data-tech-action="delete-operation" data-id="${operation.id}">Удалить</button>
      </div></td>` : ""}
    </tr>`).join("");
  const purchaseRows = purchases.map((operation) => `
    <tr data-tech-action="select-operation" data-id="${operation.id}" class="${operation.id === tech.selectedOperationId ? "is-selected" : ""}" style="cursor: pointer">
      <td>${operation.position}</td>
      <td>${escapeHtml(operation.resource_product_name ?? "—")}</td>
      <td>${operation.lead_time !== null ? formatDecimal(operation.lead_time) : "—"}</td>
      ${admin ? `<td><div class="form-actions">
        <button type="button" class="button ghost" data-tech-action="edit-operation" data-id="${operation.id}">Изменить</button>
        <button type="button" class="button ghost" data-tech-action="delete-operation" data-id="${operation.id}">Удалить</button>
      </div></td>` : ""}
    </tr>`).join("");
  const productionTable = production.length
    ? `<div class="bom-table-wrap"><table><caption>Операции маршрута</caption>
      <thead><tr><th>Поз.</th><th>Название</th><th>Класс</th><th>ГРЦ</th><th>Профессия</th><th>Тпз, мин</th><th>Тшт, мин</th><th>Услуга</th>${admin ? "<th>Действия</th>" : ""}</tr></thead>
      <tbody>${rows}</tbody></table></div>`
    : '<p class="empty">Производственные операции не добавлены.</p>';
  const purchaseBlock = purchases.length
    ? `<details class="tech-purchases">
      <summary>Закупные позиции (${purchases.length})</summary>
      <div class="bom-table-wrap"><table>
        <thead><tr><th>Поз.</th><th>Ресурс</th><th>Топер, дней</th>${admin ? "<th>Действия</th>" : ""}</tr></thead>
        <tbody>${purchaseRows}</tbody></table></div>
    </details>`
    : "";
  els.technologyOperations.innerHTML = `${productionTable}${purchaseBlock}`;
}

function renderTypicalRoute(operations) {
  if (!operations.length) {
    els.technologyOperations.innerHTML = '<p class="empty">В типовом техпроцессе пока нет операций.</p>';
    return;
  }
  const rows = operations.map((operation) => `
    <tr>
      <td>${operation.position}</td>
      <td>${escapeHtml(operation.operation_class_name ?? "—")}</td>
      <td>${escapeHtml(operation.grc_name ?? "—")}</td>
      <td>${escapeHtml(operation.profession_name ?? "—")}${operation.qualification ? ` · ${escapeHtml(operation.qualification)}` : ""}</td>
      <td>${formatDecimal(operation.setup_time)}</td>
      <td>${formatDecimal(operation.piece_time_base)}</td>
      <td>${formatDecimal(operation.piece_time_coef)}</td>
      <td>${escapeHtml(operation.piece_time_parameter_code ?? "—")}</td>
    </tr>`).join("");
  els.technologyOperations.innerHTML = `
    <p class="bom-help">Операции типового техпроцесса. Фактические Тшт и нормы расхода раскрываются в расчёте по параметрам изделия.</p>
    <div class="bom-table-wrap"><table><caption>Операции типового техпроцесса</caption>
      <thead><tr><th>Поз.</th><th>Класс</th><th>ГРЦ</th><th>Профессия</th><th>Тпз, мин</th><th>Тшт базовое</th><th>Тшт коэф.</th><th>Параметр Тшт</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;
}

async function refreshOperationDetails() {
  const operation = selectedOperation();
  const container = els.technologyOperationDetails;
  if (!operation) {
    container.hidden = true;
    return;
  }
  container.hidden = false;
  container.innerHTML = "<p>Загрузка входных ресурсов и оснастки…</p>";
  let inputs = [];
  let resources = [];
  try {
    [inputs, resources] = await Promise.all([
      fetchJson(`/database/route-operations/${operation.id}/inputs`),
      fetchJson(`/database/route-operations/${operation.id}/resources`),
    ]);
  } catch (error) {
    container.innerHTML = `<p class="is-error">Не удалось загрузить данные операции: ${escapeHtml(error.message)}</p>`;
    return;
  }
  const admin = isAdmin();
  const otherOperations = state.technology.operations.filter((item) => item.id !== operation.id);
  const inputRows = inputs.map((input) => `
    <tr>
      <td>${input.in_position}</td>
      <td>${escapeHtml(input.in_name ?? input.in_resource_product_name ?? "—")}</td>
      <td>${formatDecimal(input.quantity)}</td>
      <td>${formatDecimal(input.for_quantity)}</td>
      <td>${escapeHtml(input.unit_short_name)}</td>
      ${admin ? `<td><button type="button" class="button ghost" data-tech-action="delete-input" data-id="${input.id}">Удалить</button></td>` : ""}
    </tr>`).join("");
  const resourceRows = resources.map((resource) => `
    <tr>
      <td>${escapeHtml(resource.product_name)}</td>
      <td>${formatDecimal(resource.quantity)}</td>
      <td>${escapeHtml(resource.note ?? "—")}</td>
      ${admin ? `<td><button type="button" class="button ghost" data-tech-action="delete-resource" data-id="${resource.id}">Удалить</button></td>` : ""}
    </tr>`).join("");
  container.innerHTML = `
    <h4>Операция ${operation.position}: ${escapeHtml(operation.name ?? operation.resource_product_name ?? operation.kind)}</h4>
    <div class="bom-table-wrap"><table><caption>Входные ресурсы (нормы расхода)</caption>
      <thead><tr><th>Поз. операции</th><th>Ресурс</th><th>Норма</th><th>Для количества</th><th>Единица</th>${admin ? "<th></th>" : ""}</tr></thead>
      <tbody>${inputRows || `<tr><td colspan="${admin ? 6 : 5}">Входные ресурсы не заданы.</td></tr>`}</tbody></table></div>
    ${admin ? `
      <form id="technologyInputForm" class="bom-item-form">
        <div class="form-row">
          <label>Поставляющая операция<select name="in_operation_id" required>
            ${otherOperations.map((item) => `<option value="${item.id}">${item.position} · ${escapeHtml(item.name ?? item.resource_product_name ?? item.kind)}</option>`).join("")}
          </select></label>
          <label>Единица нормы<select name="unit_id" required>
            ${state.technology.units.map((unit) => `<option value="${unit.id}">${escapeHtml(unit.full_name)} (${escapeHtml(unit.short_name)})</option>`).join("")}
          </select></label>
        </div>
        <div class="form-row">
          <label>Норма расхода<input name="quantity" type="text" inputmode="decimal" value="1" required /></label>
          <label>Для количества<input name="for_quantity" type="text" inputmode="decimal" value="1" required /></label>
        </div>
        <button class="button secondary" type="submit">Добавить входной ресурс</button>
      </form>` : ""}
    <div class="bom-table-wrap"><table><caption>Инструмент и оснастка</caption>
      <thead><tr><th>Изделие</th><th>Количество</th><th>Примечание</th>${admin ? "<th></th>" : ""}</tr></thead>
      <tbody>${resourceRows || `<tr><td colspan="${admin ? 4 : 3}">Инструмент и оснастка не заданы.</td></tr>`}</tbody></table></div>
    ${admin ? `
      <form id="technologyResourceForm" class="bom-item-form">
        <div class="bom-search">
          <label>Поиск инструмента<input name="search" type="search" placeholder="Название изделия" /></label>
          <button type="button" class="button ghost" data-tech-action="find-tool">Найти</button>
        </div>
        <label>Изделие-инструмент<select name="product_id" required><option value="">Найдите и выберите изделие</option></select></label>
        <div class="form-row">
          <label>Количество<input name="quantity" type="text" inputmode="decimal" value="1" required /></label>
          <label>Примечание<input name="note" maxlength="1000" placeholder="Опционально" /></label>
        </div>
        <button class="button secondary" type="submit">Добавить инструмент/оснастку</button>
      </form>` : ""}`;
}

async function reloadOperations() {
  const tech = state.technology;
  if (!tech.product) return;
  tech.operations = await fetchJson(`/database/products/${tech.product.id}/operations`);
  const selected = tech.selectedOperationId;
  tech.selectedOperationId = tech.operations.some((operation) => operation.id === selected) ? selected : null;
  renderRouteSection();
  await refreshOperationDetails();
}

export async function openTechnology(productId) {
  const session = ++state.technology.sessionId;
  ++state.technology.requestId;
  Object.assign(state.technology, {
    product: null, operations: [], typicalProcess: null, typicalProcessOperations: [],
    results: null, selectedOperationId: null, editingOperationId: null, busy: false, loading: true,
    serviceProducts: [],
  });
  els.technologyResults.hidden = true;
  els.technologyOperationDetails.hidden = true;
  els.technologyAdmin.hidden = true;
  els.technologyOperations.innerHTML = "";
  els.technologyTitle.textContent = "Загрузка изделия…";
  els.technologyDescription.textContent = "";
  els.technologyStatus.textContent = "";
  els.technologyRouteStatus.textContent = "Загрузка маршрута…";
  els.technologyQuantity.value = "1";
  resetOperationForm();
  if (!els.technologyDialog.open) els.technologyDialog.setAttribute("open", "");
  try {
    const requests = [
      fetchJson(`/database/products/${productId}`),
      fetchJson(`/database/products/${productId}/operations`),
      fetchJson("/database/measurement-units"),
      fetchJson("/database/operation-classes"),
      fetchJson("/database/grcs"),
      fetchJson("/database/professions"),
    ];
    if (isAdmin()) {
      requests.push(fetchJson("/database/typical-processes"));
    }
    const [product, operations, units, classes, grcs, professions, typicalProcesses] = await Promise.all(requests);
    if (!current(session)) return;
    state.technology.product = product;
    state.technology.operations = operations;
    state.technology.units = units;
    state.technology.dictionaries = {
      ...(state.technology.dictionaries ?? {}),
      operationClasses: classes, grcs, professions,
    };
    state.technology.typicalProcesses = typicalProcesses ?? [];
    if (isAdmin()) {
      try {
        const tree = await fetchJson("/database/tree");
        if (!current(session)) return;
        state.technology.serviceProducts = collectServiceProducts(tree);
        renderServiceOptions(els.technologyServiceSearch.value);
      } catch {
        if (!current(session)) return;
        status("Список услуг прайса не загружен — поиск услуги недоступен.", true);
      }
    }
    if (product.typical_process_id) {
      try {
        const [typicalProcess, typicalProcessOperations] = await Promise.all([
          fetchJson(`/database/typical-processes/${product.typical_process_id}`),
          fetchJson(`/database/typical-processes/${product.typical_process_id}/operations`),
        ]);
        if (!current(session)) return;
        state.technology.typicalProcess = typicalProcess;
        state.technology.typicalProcessOperations = typicalProcessOperations;
      } catch {
        if (!current(session)) return;
        routeStatus("Типовой техпроцесс изделия недоступен.", true);
      }
    }
    els.technologyTitle.textContent = product.name;
    els.technologyDescription.textContent = `${product.description ?? ""} Цена каталога: ${formatBomMoney(product.price)}.`;
    fillTypicalSelect();
    renderRouteSection();
    routeStatus(state.technology.operations.length || state.technology.typicalProcess
      ? (isAdmin() ? "Выберите операцию, чтобы увидеть входные ресурсы и оснастку." : "")
      : "Маршрут не задан.");
    status("Укажите количество выпуска и выполните расчёт.");
  } catch (error) {
    if (current(session)) {
      routeStatus(error.message, true);
      status(error.message, true);
    }
  } finally {
    if (current(session)) state.technology.loading = false;
  }
}

function fillTypicalSelect() {
  const tech = state.technology;
  els.technologyTypicalSelect.innerHTML = optionList(tech.typicalProcesses, "Не выбран", (item) => `${item.name} (${item.code})`);
  els.technologyTypicalSelect.value = tech.typicalProcess ? String(tech.typicalProcess.id) : "";
  els.technologyTypicalNote.textContent = tech.typicalProcess
    ? `Назначен типовой техпроцесс «${tech.typicalProcess.name}» (${tech.typicalProcess.code}).`
    : "У изделия либо собственный маршрут, либо типовой техпроцесс.";
}

// --- Расчёты ---

function nodeMarkup(node) {
  const routeNote = node.has_route
    ? (node.typical_process_id ? " · типовой техпроцесс" : "")
    : ' · <span class="tech-node-missing">маршрут не задан</span>';
  const operations = node.operations.map((operation) => {
    const inputs = (operation.inputs ?? []).map((input) =>
      `<li>← поз. ${input.in_position} ${escapeHtml(input.in_name ?? input.in_resource_product_name ?? "—")}: ${formatDecimal(input.quantity)} на ${formatDecimal(input.for_quantity)} ${escapeHtml(input.unit_short_name)}</li>`).join("");
    const resources = (operation.resources ?? []).map((resource) =>
      `<li>оснастка: ${escapeHtml(resource.product_name)} × ${formatDecimal(resource.quantity)}</li>`).join("");
    return `<tr>
      <td>${operation.position}</td>
      <td>${kindBadge(operation.kind)}<br /><small>${escapeHtml(operation.name ?? operation.resource_product_name ?? "—")}</small></td>
      <td>${escapeHtml(operation.operation_class_name ?? "—")}</td>
      <td>${escapeHtml(operation.grc_name ?? "—")}</td>
      <td>${escapeHtml(operation.profession_name ?? "—")}</td>
      <td>${operation.setup_time !== null ? formatDecimal(operation.setup_time) : "—"}</td>
      <td>${operation.piece_time !== null ? formatDecimal(operation.piece_time) : "—"}</td>
      <td>${escapeHtml(operation.resource_product_name ?? "—")}</td>
      <td><ul class="specs-list">${inputs}${resources}</ul></td>
    </tr>`;
  }).join("");
  const table = node.has_route && node.operations.length ? `
    <div class="bom-table-wrap"><table>
      <thead><tr><th>Поз.</th><th>Операция</th><th>Класс</th><th>ГРЦ</th><th>Профессия</th><th>Тпз</th><th>Тшт</th><th>Ресурс</th><th>Входные ресурсы и оснастка</th></tr></thead>
      <tbody>${operations}</tbody></table></div>` : "";
  return `<div class="tech-node">
    <p class="tech-node-head"><strong>${escapeHtml(node.product.name)}</strong> · уровень ${node.level} · выпуск ${formatDecimal(node.quantity)}${routeNote}</p>
    ${table}
  </div>`;
}

function materialsMarkup(materials) {
  if (!materials) return '<p class="is-error">Сводные нормы материалов недоступны.</p>';
  const rows = materials.items.map((item) => `<tr>
    <td>${escapeHtml(item.product.name)}</td>
    <td>${formatDecimal(item.quantity)}</td>
    <td>${item.unit ? escapeHtml(item.unit.short_name) : "—"}</td>
    <td>${formatBomMoney(item.unit_price)}</td>
    <td>${formatBomMoney(item.line_cost)}</td></tr>`).join("");
  return `
    <h3>Сводные нормы материалов (SUM_MR)</h3>
    <div class="bom-table-wrap"><table><caption>Потребность на ${escapeHtml(formatDecimal(materials.production_quantity))} ед. выпуска</caption>
      <thead><tr><th>Материал</th><th>Количество</th><th>Единица</th><th>Цена</th><th>Стоимость</th></tr></thead>
      <tbody>${rows || '<tr><td colspan="5">Нормы не заданы.</td></tr>'}</tbody></table></div>
    <p><strong>Итого материалы: ${formatBomMoney(materials.total_cost)}</strong></p>`;
}

function laborMarkup(labor) {
  if (!labor) return '<p class="is-error">Расчёт трудоёмкости недоступен.</p>';
  const rows = labor.items.map((item) => `<tr>
    <td>${escapeHtml(item.profession.name)}</td>
    <td>${escapeHtml(item.qualification.value)}</td>
    <td>${escapeHtml(item.grc.name)}</td>
    <td>${formatDecimal(item.minutes)}</td>
    <td>${formatDecimal(item.hours, 2)}</td>
    <td>${formatBomMoney(item.hourly_rate)}</td></tr>`).join("");
  return `
    <h3>Потребность в трудовых ресурсах (TR_TO)</h3>
    <div class="bom-table-wrap"><table>
      <thead><tr><th>Профессия</th><th>Квалификация</th><th>ГРЦ</th><th>Минуты</th><th>Часы</th><th>Ставка, ₽/час</th></tr></thead>
      <tbody>${rows || '<tr><td colspan="6">Производственные операции не заданы.</td></tr>'}</tbody></table></div>
    <p><strong>Всего: ${formatDecimal(labor.total_minutes)} мин (${formatDecimal(labor.total_hours, 2)} ч)</strong></p>`;
}

function costingMarkup(costing, materials, labor) {
  if (!costing) return '<p class="is-error">Калькуляция себестоимости недоступна.</p>';
  const materialRows = costing.materials.items.map((item) => `<tr>
    <td>${escapeHtml(item.product.name)}</td><td>${formatDecimal(item.quantity)}</td>
    <td>${item.unit ? escapeHtml(item.unit.short_name) : "—"}</td><td>${formatBomMoney(item.line_cost)}</td></tr>`).join("");
  const laborRows = costing.labor.items.map((item) => `<tr>
    <td>${escapeHtml(item.profession.name)} · ${escapeHtml(item.qualification.value)} · ${escapeHtml(item.grc.name)}</td>
    <td>${formatDecimal(item.hours, 2)}</td><td>${formatBomMoney(item.hourly_rate)}</td><td>${formatBomMoney(item.line_cost)}</td></tr>`).join("");
  return `
    <h3>Калькуляция себестоимости</h3>
    <div class="bom-totals">
      <div><span>Материалы</span><strong>${formatBomMoney(costing.materials.total_cost)}</strong></div>
      <div><span>Труд</span><strong>${formatBomMoney(costing.labor.total_cost)}</strong></div>
      <div><span>Итого себестоимость</span><strong>${formatBomMoney(costing.total_cost)}</strong></div>
    </div>
    <div class="bom-table-wrap"><table><caption>Материальные ресурсы</caption>
      <thead><tr><th>Материал</th><th>Количество</th><th>Единица</th><th>Стоимость</th></tr></thead>
      <tbody>${materialRows || '<tr><td colspan="4">Нет.</td></tr>'}</tbody></table></div>
    <div class="bom-table-wrap"><table><caption>Трудовые ресурсы</caption>
      <thead><tr><th>Профессия · квалификация · ГРЦ</th><th>Часы</th><th>Ставка</th><th>Стоимость</th></tr></thead>
      <tbody>${laborRows || '<tr><td colspan="4">Нет.</td></tr>'}</tbody></table></div>`;
}

function renderResults(route, materials, labor, costing) {
  const failed = [materials, labor, costing].find((result) => result.status === "rejected");
  els.technologyResults.innerHTML = `
    <h3>Маршрут на всю глубину вложенности (FIND_TM)</h3>
    <p class="bom-help">Состав изделия раскрыт по версии${route.value.version_id ? ` ${route.value.version_id}` : ""}; для каждого узла показан его маршрут.</p>
    ${route.value.nodes.map(nodeMarkup).join("")}
    ${materialsMarkup(materials.status === "fulfilled" ? materials.value : null)}
    ${laborMarkup(labor.status === "fulfilled" ? labor.value : null)}
    ${costingMarkup(costing.status === "fulfilled" ? costing.value : null)}
    ${failed ? `<p class="is-error">Не для всех расчётов удалось получить результат: ${escapeHtml(failed.reason.message)}</p>` : ""}`;
  els.technologyResults.hidden = false;
}

async function runCalculations() {
  const session = state.technology.sessionId;
  const requestId = ++state.technology.requestId;
  const tech = state.technology;
  if (!tech.product) return false;
  let quantity;
  try {
    quantity = positiveDecimal(els.technologyQuantity.value);
  } catch (error) {
    status(error.message, true);
    return false;
  }
  els.technologyResults.hidden = true;
  status("Расчёт маршрута, норм и себестоимости…");
  const productId = tech.product.id;
  const results = await Promise.allSettled([
    fetchJson(`/database/products/${productId}/technology/route?production_quantity=${quantity}`),
    submitJson(`/database/products/${productId}/technology/materials`, { production_quantity: quantity }),
    submitJson(`/database/products/${productId}/technology/labor`, { production_quantity: quantity }),
    submitJson(`/database/products/${productId}/technology/costing`, { production_quantity: quantity }),
  ]);
  if (!current(session) || requestId !== state.technology.requestId) return false;
  const [route, materials, labor, costing] = results;
  if (route.status === "rejected") {
    status(route.reason.message, true);
    return false;
  }
  tech.results = { route: route.value, productionQuantity: quantity };
  renderResults(route, materials, labor, costing);
  const failed = [materials, labor, costing].find((result) => result.status === "rejected");
  status(failed ? `Расчёт частично выполнен: ${failed.reason.message}` : "Расчёт выполнен.");
  return !failed;
}

// --- Управление маршрутом (admin) ---

function toggleKindFields() {
  const form = els.technologyOperationForm;
  const kind = form.elements.kind.value;
  els.technologyProductionFields.hidden = kind !== "production";
  els.technologyPurchaseFields.hidden = kind !== "purchase";
}

function resetOperationForm() {
  const form = els.technologyOperationForm;
  form.reset();
  form.elements.kind.value = "production";
  const positions = state.technology.operations.map((operation) => operation.position);
  form.elements.position.value = positions.length ? Math.max(...positions) + 10 : 10;
  els.technologyOperationFormTitle.textContent = "Добавить операцию";
  els.technologyOperationSave.textContent = "Добавить операцию";
  els.technologyOperationCancel.hidden = true;
  state.technology.editingOperationId = null;
  els.technologyResourceProduct.innerHTML = '<option value="">Выберите изделие</option>';
  els.technologyServiceSearch.value = "";
  renderServiceOptions("");
  toggleKindFields();
}

function fillOperationForm(operation) {
  const form = els.technologyOperationForm;
  form.elements.kind.value = operation.kind;
  form.elements.position.value = operation.position;
  form.elements.name.value = operation.name ?? "";
  form.elements.operation_class_id.value = operation.operation_class_id ? String(operation.operation_class_id) : "";
  form.elements.grc_id.value = operation.grc_id ? String(operation.grc_id) : "";
  form.elements.profession_id.value = operation.profession_id ? String(operation.profession_id) : "";
  form.elements.qualification_id.value = operation.qualification_id ? String(operation.qualification_id) : "";
  form.elements.setup_time.value = operation.setup_time ?? "";
  form.elements.piece_time.value = operation.piece_time ?? "";
  if (operation.resource_product_id) {
    els.technologyResourceProduct.innerHTML = `<option value="${operation.resource_product_id}">${escapeHtml(operation.resource_product_name ?? "Изделие")}</option>`;
  }
  els.technologyServiceSearch.value = "";
  renderServiceOptions("", operation.service_product_id ?? "");
  els.technologyOperationFormTitle.textContent = `Изменить операцию ${operation.position}`;
  els.technologyOperationSave.textContent = "Сохранить операцию";
  els.technologyOperationCancel.hidden = false;
  state.technology.editingOperationId = operation.id;
  toggleKindFields();
}

function operationPayload() {
  const form = els.technologyOperationForm;
  const kind = form.elements.kind.value;
  const payload = {
    kind,
    position: Number(form.elements.position.value),
    name: form.elements.name.value.trim() || null,
    operation_class_id: null,
    grc_id: null,
    profession_id: null,
    qualification_id: null,
    setup_time: null,
    piece_time: null,
    lead_time: null,
    resource_product_id: null,
    service_product_id: null,
  };
  if (kind === "production") {
    payload.operation_class_id = Number(form.elements.operation_class_id.value) || null;
    payload.grc_id = Number(form.elements.grc_id.value) || null;
    payload.profession_id = Number(form.elements.profession_id.value) || null;
    payload.qualification_id = Number(form.elements.qualification_id.value) || null;
    payload.setup_time = form.elements.setup_time.value.trim() || null;
    payload.piece_time = form.elements.piece_time.value.trim() || null;
    payload.service_product_id = Number(els.technologyServiceProduct.value) || null;
    const missing = [
      ["класс операции", payload.operation_class_id],
      ["ГРЦ", payload.grc_id],
      ["профессия", payload.profession_id],
      ["квалификация", payload.qualification_id],
      ["Тпз", payload.setup_time],
      ["Тшт", payload.piece_time],
    ].filter(([, value]) => value === null).map(([label]) => label);
    if (missing.length) throw new Error(`Для производственной операции укажите: ${missing.join(", ")}.`);
  } else {
    payload.resource_product_id = Number(els.technologyResourceProduct.value) || null;
    if (!payload.resource_product_id) throw new Error("Для закупной позиции найдите и выберите ресурсное изделие.");
  }
  return payload;
}

async function saveOperation(event) {
  event.preventDefault();
  const tech = state.technology;
  if (!isAdmin() || !tech.product || tech.busy) return;
  const session = tech.sessionId;
  let payload;
  try {
    payload = operationPayload();
  } catch (error) {
    status(error.message, true);
    return;
  }
  tech.busy = true;
  status("Сохранение операции…");
  try {
    if (tech.editingOperationId === null) {
      await requestJson(`/database/products/${tech.product.id}/operations`, "POST", payload);
    } else {
      await requestJson(`/database/route-operations/${tech.editingOperationId}`, "PATCH", payload);
    }
    if (!current(session)) return;
    resetOperationForm();
    await reloadOperations();
    status("Операция сохранена.");
  } catch (error) {
    if (current(session)) status(`Операция не сохранена: ${error.message}`, true);
  } finally {
    if (current(session)) tech.busy = false;
  }
}

async function deleteOperation(id) {
  const tech = state.technology;
  if (!isAdmin() || tech.busy) return;
  const session = tech.sessionId;
  tech.busy = true;
  status("Удаление операции…");
  try {
    await requestJson(`/database/route-operations/${id}`, "DELETE");
    if (!current(session)) return;
    if (tech.selectedOperationId === id) tech.selectedOperationId = null;
    if (tech.editingOperationId === id) resetOperationForm();
    await reloadOperations();
    status("Операция удалена.");
  } catch (error) {
    if (current(session)) status(`Операция не удалена: ${error.message}`, true);
  } finally {
    if (current(session)) tech.busy = false;
  }
}

async function mutateTypical(request, successMessage) {
  const tech = state.technology;
  if (!isAdmin() || !tech.product || tech.busy) return;
  const session = tech.sessionId;
  tech.busy = true;
  status("Сохранение…");
  try {
    await request();
    if (!current(session)) return;
    const product = await fetchJson(`/database/products/${tech.product.id}`);
    if (!current(session)) return;
    tech.product = product;
    tech.typicalProcess = null;
    tech.typicalProcessOperations = [];
    if (product.typical_process_id) {
      const [typicalProcess, typicalProcessOperations] = await Promise.all([
        fetchJson(`/database/typical-processes/${product.typical_process_id}`),
        fetchJson(`/database/typical-processes/${product.typical_process_id}/operations`),
      ]);
      if (!current(session)) return;
      tech.typicalProcess = typicalProcess;
      tech.typicalProcessOperations = typicalProcessOperations;
    }
    tech.operations = await fetchJson(`/database/products/${product.id}/operations`);
    if (!current(session)) return;
    fillTypicalSelect();
    renderRouteSection();
    status(successMessage);
  } catch (error) {
    if (current(session)) status(error.message, true);
  } finally {
    if (current(session)) tech.busy = false;
  }
}

async function searchProductsInto(select, query, excludeId = null) {
  const page = await submitJson("/database/products/search", { query: query.trim() || null, limit: 24, offset: 0 });
  const items = page.items.filter((product) => product.id !== excludeId);
  select.innerHTML = '<option value="">Выберите изделие</option>' +
    items.map((product) => `<option value="${product.id}">${escapeHtml(product.name)}</option>`).join("");
}

function collectServiceProducts(root) {
  const services = [];
  const walk = (node) => {
    for (const product of node?.products ?? []) {
      if (product.product_kind === "service") services.push({ id: product.id, name: product.name });
    }
    for (const child of node?.children ?? []) walk(child);
  };
  walk(root);
  services.sort((a, b) => a.name.localeCompare(b.name, "ru"));
  return services;
}

function renderServiceOptions(filterText = "", selectedId = "") {
  const select = els.technologyServiceProduct;
  const services = state.technology.serviceProducts ?? [];
  const needle = filterText.trim().toLocaleLowerCase("ru");
  const visible = services.filter((product) => !needle || product.name.toLocaleLowerCase("ru").includes(needle));
  const options = ['<option value="">Без услуги</option>']
    .concat(visible.map((product) => `<option value="${product.id}">${escapeHtml(product.name)}</option>`));
  const selected = services.find((product) => String(product.id) === String(selectedId));
  if (selectedId && !visible.some((product) => String(product.id) === String(selectedId))) {
    options.push(`<option value="${selectedId}">${escapeHtml(selected?.name ?? "Услуга № " + selectedId)}</option>`);
  }
  select.innerHTML = options.join("");
  select.value = selectedId ? String(selectedId) : "";
}

// --- Администрирование: справочники ---

async function loadDictionaries() {
  const [departments, grcs, professions, rates, operationClasses, typicalProcesses] = await Promise.all([
    fetchJson("/database/departments"),
    fetchJson("/database/grcs"),
    fetchJson("/database/professions"),
    fetchJson("/database/profession-rates"),
    fetchJson("/database/operation-classes"),
    fetchJson("/database/typical-processes"),
  ]);
  state.technology.dictionaries = { departments, grcs, professions, rates, operationClasses };
  state.technology.typicalProcesses = typicalProcesses;
  state.technology.dictionariesLoaded = true;
  fillDictionaries();
  renderDictionaryLists();
}

function compactRow(title, subtitle, action, id) {
  return `<p class="compact-row"><span><strong>${escapeHtml(title)}</strong><span>${escapeHtml(subtitle)}</span></span>
    <button type="button" class="button ghost" data-tech-action="${action}" data-id="${id}">Удалить</button></p>`;
}

function renderDictionaryLists() {
  const dict = dictionaries();
  els.departmentList.innerHTML = dict.departments.length
    ? dict.departments.map((item) => compactRow(item.name, `${item.code}${item.description ? ` · ${item.description}` : ""}`, "delete-department", item.id)).join("")
    : "<p>Нет записей.</p>";
  els.grcList.innerHTML = dict.grcs.length
    ? dict.grcs.map((item) => {
        const department = dict.departments.find((entry) => entry.id === item.department_id);
        return compactRow(item.name, `${item.code}${department ? ` · ${department.name}` : ""}`, "delete-grc", item.id);
      }).join("")
    : "<p>Нет записей.</p>";
  els.professionList.innerHTML = dict.professions.length
    ? dict.professions.map((item) => compactRow(item.name, item.code, "delete-profession", item.id)).join("")
    : "<p>Нет записей.</p>";
  els.rateList.innerHTML = dict.rates.length
    ? dict.rates.map((item) => compactRow(
        `${item.profession_name} — ${item.qualification}`,
        `${formatBomMoney(item.hourly_rate)}/час`, "delete-rate", `${item.profession_id}:${item.qualification_id}`,
      )).join("")
    : "<p>Ставки не заданы.</p>";
  els.operationClassList.innerHTML = dict.operationClasses.length
    ? dict.operationClasses.map((item) => {
        const parent = dict.operationClasses.find((entry) => entry.id === item.parent_id);
        return compactRow(item.name, `${item.code}${parent ? ` · родитель: ${parent.name}` : ""}`, "delete-operation-class", item.id);
      }).join("")
    : "<p>Нет записей.</p>";
  els.typicalProcessList.innerHTML = state.technology.typicalProcesses.length
    ? state.technology.typicalProcesses.map((item) => `
      <p class="compact-row"><span><strong>${escapeHtml(item.name)}</strong><span>${escapeHtml(item.code)}</span></span>
      <span class="form-actions">
        <button type="button" class="button ghost" data-tech-action="select-typical" data-id="${item.id}">Операции</button>
        <button type="button" class="button ghost" data-tech-action="delete-typical" data-id="${item.id}">Удалить</button>
      </span></p>`).join("")
    : "<p>Нет типовых техпроцессов.</p>";
  if (state.technology.selectedTypicalId
    && !state.technology.typicalProcesses.some((item) => item.id === state.technology.selectedTypicalId)) {
    state.technology.selectedTypicalId = null;
    els.typicalProcessEditor.hidden = true;
  }
}

async function handleDictionaryForm(event, url, successMessage) {
  event.preventDefault();
  if (!isAdmin()) return;
  const form = event.target;
  const payload = Object.fromEntries(new FormData(form).entries());
  for (const key of Object.keys(payload)) {
    if (payload[key] === "") payload[key] = null;
  }
  try {
    await requestJson(url, "POST", payload);
    form.reset();
    await loadDictionaries();
    setAdminMessage(successMessage);
  } catch (error) {
    setAdminMessage(error.message, true);
  }
}

async function deleteDictionaryItem(url, successMessage) {
  if (!isAdmin()) return;
  try {
    await requestJson(url, "DELETE");
    await loadDictionaries();
    setAdminMessage(successMessage);
  } catch (error) {
    setAdminMessage(error.message, true);
  }
}

// --- Администрирование: типовые техпроцессы ---

async function selectTypicalProcess(id) {
  state.technology.selectedTypicalId = id;
  state.technology.selectedTpOperationId = null;
  els.tpResourceEditor.hidden = true;
  els.typicalProcessEditor.hidden = false;
  const typical = state.technology.typicalProcesses.find((item) => item.id === id);
  els.typicalProcessEditorTitle.textContent = `Операции типового техпроцесса «${typical?.name ?? id}»`;
  els.tpOperationList.innerHTML = "<p>Загрузка операций…</p>";
  try {
    state.technology.tpOperations = await fetchJson(`/database/typical-processes/${id}/operations`);
  } catch (error) {
    els.tpOperationList.innerHTML = `<p>Ошибка загрузки: ${escapeHtml(error.message)}</p>`;
    return;
  }
  renderTpOperations();
}

function renderTpOperations() {
  const operations = state.technology.tpOperations;
  els.tpOperationList.innerHTML = operations.length ? operations.map((operation) => `
    <p class="compact-row"><span><strong>Поз. ${operation.position} · ${escapeHtml(operation.operation_class_name)}</strong>
      <span>${escapeHtml(operation.grc_name)} · ${escapeHtml(operation.profession_name)} · ${escapeHtml(operation.qualification)} ·
      Тпз ${formatDecimal(operation.setup_time)}, Тшт ${formatDecimal(operation.piece_time_base)} + ${formatDecimal(operation.piece_time_coef)} × ${escapeHtml(operation.piece_time_parameter_code ?? "—")}</span></span>
    <span class="form-actions">
      <button type="button" class="button ghost" data-tech-action="select-tp-operation" data-id="${operation.id}">Ресурсы</button>
      <button type="button" class="button ghost" data-tech-action="delete-tp-operation" data-id="${operation.id}">Удалить</button>
    </span></p>`).join("") : "<p>Операции пока не добавлены.</p>";
}

async function selectTpOperation(id) {
  state.technology.selectedTpOperationId = id;
  els.tpResourceEditor.hidden = false;
  els.tpResourceList.innerHTML = "<p>Загрузка ресурсов…</p>";
  try {
    const resources = await fetchJson(`/database/typical-process-operations/${id}/resources`);
    els.tpResourceList.innerHTML = resources.length ? resources.map((resource) => `
      <p class="compact-row"><span><strong>${escapeHtml(resource.product_name)}</strong>
        <span>${formatDecimal(resource.quantity_base)} + ${formatDecimal(resource.quantity_coef)} × ${escapeHtml(resource.parameter_code ?? "—")} ${escapeHtml(resource.unit_short_name)}</span></span>
      <button type="button" class="button ghost" data-tech-action="delete-tp-resource" data-id="${resource.id}">Удалить</button></p>`).join("") : "<p>Ресурсы не заданы.</p>";
  } catch (error) {
    els.tpResourceList.innerHTML = `<p>Ошибка загрузки: ${escapeHtml(error.message)}</p>`;
  }
}

// --- Инициализация ---

export function initTechnology() {
  document.addEventListener("click", (event) => {
    const openTarget = event.target.closest('[data-action="view-technology"]');
    if (openTarget) {
      document.dispatchEvent(new CustomEvent("product-page-navigate", { detail: { id: Number(openTarget.dataset.id), tab: "technology" } }));
      return;
    }
    const actionTarget = event.target.closest("[data-tech-action]");
    if (!actionTarget) return;
    const { techAction, id } = actionTarget.dataset;
    if (techAction === "select-operation") {
      state.technology.selectedOperationId = state.technology.selectedOperationId === Number(id) ? null : Number(id);
      renderRouteSection();
      refreshOperationDetails();
    } else if (techAction === "edit-operation") {
      const operation = state.technology.operations.find((item) => item.id === Number(id));
      if (operation) fillOperationForm(operation);
    } else if (techAction === "delete-operation") {
      deleteOperation(Number(id));
    } else if (techAction === "delete-input") {
      requestJson(`/database/operation-inputs/${id}`, "DELETE")
        .then(refreshOperationDetails)
        .then(() => status("Входной ресурс удалён."))
        .catch((error) => status(error.message, true));
    } else if (techAction === "delete-resource") {
      requestJson(`/database/operation-resources/${id}`, "DELETE")
        .then(refreshOperationDetails)
        .then(() => status("Ресурс операции удалён."))
        .catch((error) => status(error.message, true));
    } else if (techAction === "find-tool") {
      const form = actionTarget.closest("form");
      const select = form.elements.product_id;
      searchProductsInto(select, form.elements.search.value, state.technology.product?.id)
        .then(() => status("Выберите изделие из результатов поиска."))
        .catch((error) => status(error.message, true));
    } else if (techAction === "delete-department") {
      deleteDictionaryItem(`/database/departments/${id}`, "Подразделение удалено.");
    } else if (techAction === "delete-grc") {
      deleteDictionaryItem(`/database/grcs/${id}`, "ГРЦ удалён.");
    } else if (techAction === "delete-profession") {
      deleteDictionaryItem(`/database/professions/${id}`, "Профессия удалена.");
    } else if (techAction === "delete-rate") {
      const [professionId, qualificationId] = id.split(":");
      deleteDictionaryItem(`/database/professions/${professionId}/rates/${qualificationId}`, "Ставка удалена.");
    } else if (techAction === "delete-operation-class") {
      deleteDictionaryItem(`/database/operation-classes/${id}`, "Класс операции удалён.");
    } else if (techAction === "select-typical") {
      selectTypicalProcess(Number(id));
    } else if (techAction === "delete-typical") {
      deleteDictionaryItem(`/database/typical-processes/${id}`, "Типовой техпроцесс удалён.");
    } else if (techAction === "select-tp-operation") {
      selectTpOperation(Number(id));
    } else if (techAction === "delete-tp-operation") {
      deleteDictionaryItem(`/database/typical-process-operations/${id}`, "Операция типового техпроцесса удалена.")
        .then(() => state.technology.selectedTypicalId && selectTypicalProcess(state.technology.selectedTypicalId));
    } else if (techAction === "delete-tp-resource") {
      deleteDictionaryItem(`/database/typical-process-resources/${id}`, "Ресурс типового техпроцесса удалён.")
        .then(() => state.technology.selectedTpOperationId && selectTpOperation(state.technology.selectedTpOperationId));
    }
  });

  els.technologyClose.addEventListener("click", () => document.dispatchEvent(new CustomEvent("product-page-tab", { detail: "overview" })));
  els.technologyDialog.addEventListener("close", () => { ++state.technology.sessionId; ++state.technology.requestId; });
  document.addEventListener("auth-state-changed", () => {
    if (els.technologyDialog.open && state.technology.product) openTechnology(state.technology.product.id);
    if (isAdmin() && !state.technology.dictionariesLoaded) {
      loadDictionaries().catch((error) => setAdminMessage(`Не удалось загрузить справочники технологии: ${error.message}`, true));
    }
  });
  document.addEventListener("data-loaded", () => {
    if (state.technology.dictionariesLoaded) fillDictionaries();
  });
  els.technologyControls.addEventListener("submit", (event) => { event.preventDefault(); runCalculations(); });
  els.technologyQuantity.addEventListener("input", () => { els.technologyResults.hidden = true; });
  els.technologyOperationForm.addEventListener("submit", saveOperation);
  els.technologyOperationForm.elements.kind.addEventListener("change", toggleKindFields);
  els.technologyOperationCancel.addEventListener("click", resetOperationForm);
  els.technologyFindResource.addEventListener("click", () => {
    searchProductsInto(els.technologyResourceProduct, els.technologyResourceSearch.value, state.technology.product?.id)
      .then(() => status("Выберите ресурсное изделие."))
      .catch((error) => status(error.message, true));
  });
  els.technologyFindService.addEventListener("click", () => {
    renderServiceOptions(els.technologyServiceSearch.value, els.technologyServiceProduct.value);
    status("Выберите услугу прайса.");
  });
  els.technologyServiceSearch.addEventListener("input", () => {
    renderServiceOptions(els.technologyServiceSearch.value, els.technologyServiceProduct.value);
  });
  els.technologyAssignTypical.addEventListener("click", () => {
    const typicalProcessId = Number(els.technologyTypicalSelect.value);
    if (!typicalProcessId) { status("Выберите типовой техпроцесс из списка.", true); return; }
    mutateTypical(
      () => requestJson(`/database/products/${state.technology.product.id}/typical-process`, "POST", { typical_process_id: typicalProcessId }),
      "Типовой техпроцесс назначен.",
    );
  });
  els.technologyRemoveTypical.addEventListener("click", () => {
    mutateTypical(
      () => requestJson(`/database/products/${state.technology.product.id}/typical-process`, "DELETE"),
      "Типовой техпроцесс убран.",
    );
  });

  els.technologyOperationDetails.addEventListener("submit", (event) => {
    event.preventDefault();
    const operation = selectedOperation();
    if (!operation || !isAdmin()) return;
    const form = event.target;
    let payload;
    let url;
    let successMessage;
    try {
      if (form.id === "technologyInputForm") {
        payload = {
          in_operation_id: Number(form.elements.in_operation_id.value),
          quantity: positiveDecimal(form.elements.quantity.value),
          for_quantity: positiveDecimal(form.elements.for_quantity.value),
          unit_id: Number(form.elements.unit_id.value),
        };
        url = `/database/route-operations/${operation.id}/inputs`;
        successMessage = "Входной ресурс добавлен.";
      } else if (form.id === "technologyResourceForm") {
        payload = {
          product_id: Number(form.elements.product_id.value),
          quantity: positiveDecimal(form.elements.quantity.value),
          note: form.elements.note.value.trim() || null,
        };
        url = `/database/route-operations/${operation.id}/resources`;
        successMessage = "Инструмент/оснастка добавлены.";
      } else {
        return;
      }
    } catch (error) {
      status(error.message, true);
      return;
    }
    requestJson(url, "POST", payload)
      .then(refreshOperationDetails)
      .then(() => status(successMessage))
      .catch((error) => status(error.message, true));
  });

  // Администрирование справочников и типовых техпроцессов.
  els.departmentForm.addEventListener("submit", (event) => handleDictionaryForm(event, "/database/departments", "Подразделение создано."));
  els.grcForm.addEventListener("submit", (event) => handleDictionaryForm(event, "/database/grcs", "ГРЦ создано."));
  els.professionForm.addEventListener("submit", (event) => handleDictionaryForm(event, "/database/professions", "Профессия создана."));
  els.operationClassForm.addEventListener("submit", (event) => handleDictionaryForm(event, "/database/operation-classes", "Класс операции создан."));
  els.typicalProcessForm.addEventListener("submit", (event) => handleDictionaryForm(event, "/database/typical-processes", "Типовой техпроцесс создан."));
  els.rateForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!isAdmin()) return;
    const form = event.target;
    const professionId = Number(form.elements.profession_id.value);
    const qualificationId = Number(form.elements.qualification_id.value);
    if (!professionId || !qualificationId) { setAdminMessage("Выберите профессию и квалификацию.", true); return; }
    try {
      await requestJson(`/database/professions/${professionId}/rates/${qualificationId}`, "PUT", { hourly_rate: form.elements.hourly_rate.value });
      await loadDictionaries();
      setAdminMessage("Ставка задана.");
    } catch (error) {
      setAdminMessage(`Ставка не задана: ${error.message}`, true);
    }
  });
  els.tpOperationForm.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!isAdmin()) return;
    const form = event.target;
    const typicalId = state.technology.selectedTypicalId;
    if (!typicalId) return;
    const payload = {
      position: Number(form.elements.position.value),
      operation_class_id: Number(form.elements.operation_class_id.value) || null,
      grc_id: Number(form.elements.grc_id.value) || null,
      profession_id: Number(form.elements.profession_id.value) || null,
      qualification_id: Number(form.elements.qualification_id.value) || null,
      setup_time: form.elements.setup_time.value.trim() || "0",
      piece_time_base: form.elements.piece_time_base.value.trim() || "0",
      piece_time_coef: form.elements.piece_time_coef.value.trim() || "0",
      piece_time_parameter_id: Number(form.elements.piece_time_parameter_id.value) || null,
    };
    requestJson(`/database/typical-processes/${typicalId}/operations`, "POST", payload)
      .then(() => selectTypicalProcess(typicalId))
      .then(() => setAdminMessage("Операция типового техпроцесса добавлена."))
      .catch((error) => setAdminMessage(`Операция не добавлена: ${error.message}`, true));
  });
  els.tpResourceForm.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!isAdmin()) return;
    const form = event.target;
    const operationId = state.technology.selectedTpOperationId;
    if (!operationId) return;
    let quantityBase;
    try {
      quantityBase = positiveDecimal(form.elements.quantity_base.value);
    } catch (error) {
      setAdminMessage(error.message, true);
      return;
    }
    const payload = {
      product_id: Number(form.elements.product_id.value) || null,
      unit_id: Number(form.elements.unit_id.value) || null,
      quantity_base: quantityBase,
      quantity_coef: form.elements.quantity_coef.value.trim() || "0",
      parameter_id: Number(form.elements.parameter_id.value) || null,
    };
    requestJson(`/database/typical-process-operations/${operationId}/resources`, "POST", payload)
      .then(() => selectTpOperation(operationId))
      .then(() => setAdminMessage("Ресурс типового техпроцесса добавлен."))
      .catch((error) => setAdminMessage(`Ресурс не добавлен: ${error.message}`, true));
  });
  els.tpFindResource.addEventListener("click", () => {
    searchProductsInto(els.tpResourceProduct, els.tpResourceSearch.value)
      .then(() => setAdminMessage("Выберите ресурсное изделие."))
      .catch((error) => setAdminMessage(error.message, true));
  });
}
