import { fetchJson } from "./api.js";
import { els, isAdmin, state } from "./state.js";
import {
  escapeHtml,
  fillCategorySelect,
  fillEnumerationSelect,
  fillEnumValueSelect,
  formatPrice,
  getCartQuantity,
  getCategoryName,
  getParameterValueText,
  isCategoryHidden,
} from "./utils.js";

const operatorsByType = {
  string: [["contains", "Содержит"], ["eq", "Равно"]],
  integer: [["eq", "Равно"], ["gte", "Не меньше"], ["lte", "Не больше"]],
  real: [["eq", "Равно"], ["gte", "Не меньше"], ["lte", "Не больше"]],
  datetime: [["eq", "Равно"], ["gte", "Не раньше"], ["lte", "Не позже"]],
  enum: [["eq", "Равно"]],
};

export function getSelectedParameter(parameterId) {
  return state.parameters.find((parameter) => parameter.id === Number(parameterId));
}

export function renderFilterParameterControls() {
  const parameter = getSelectedParameter(state.draftFilters.parameterId);
  els.specOperatorSelect.innerHTML = "";
  els.specOperatorSelect.disabled = !parameter;
  els.specValueInput.hidden = parameter?.parameter_type === "enum";
  els.specEnumValueInput.hidden = parameter?.parameter_type !== "enum";
  els.specValueInput.disabled = !parameter || parameter.parameter_type === "enum";
  els.specEnumValueInput.disabled = parameter?.parameter_type !== "enum";

  if (!parameter) {
    els.specOperatorSelect.innerHTML = '<option value="contains">Содержит</option>';
    els.specValueInput.type = "search";
    els.specValueInput.value = "";
    els.specValueInput.placeholder = "Сначала выберите характеристику";
    els.specEnumValueInput.innerHTML = '<option value="">Выберите значение</option>';
    return;
  }

  for (const [value, label] of operatorsByType[parameter.parameter_type]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    els.specOperatorSelect.append(option);
  }
  if (!operatorsByType[parameter.parameter_type].some(([value]) => value === state.draftFilters.specOperator)) {
    state.draftFilters.specOperator = operatorsByType[parameter.parameter_type][0][0];
  }
  els.specOperatorSelect.value = state.draftFilters.specOperator;

  if (parameter.parameter_type === "enum") {
    fillEnumValueSelect(els.specEnumValueInput, state.draftFilters.specValue, parameter.enum_id);
    els.specEnumValueInput.firstElementChild.textContent = "Выберите значение";
    return;
  }

  els.specValueInput.type = parameter.parameter_type === "datetime"
    ? "datetime-local"
    : ["integer", "real"].includes(parameter.parameter_type) ? "number" : "search";
  els.specValueInput.step = parameter.parameter_type === "integer" ? "1" : "any";
  els.specValueInput.value = state.draftFilters.specValue;
  els.specValueInput.placeholder = "Введите значение";
}

export function handleFilterParameterChange() {
  state.draftFilters.parameterId = els.specFilterSelect.value;
  state.draftFilters.specOperator = "contains";
  state.draftFilters.specValue = "";
  renderFilterParameterControls();
}

export function renderStats() {
  els.statsTitle.textContent = "Каталог подключен";
  els.categoriesCount.textContent = state.databaseInfo.categories_count;
  els.productsCount.textContent = state.databaseInfo.products_count;
  els.specsCount.textContent = state.databaseInfo.parameter_values_count;
}

export function renderFilters() {
  els.minPriceInput.placeholder = "Минимальная";
  els.maxPriceInput.placeholder = "Максимальная";
  els.searchInput.value = state.draftFilters.query;
  els.categorySelect.value = state.draftFilters.categoryId;
  els.minPriceInput.value = state.draftFilters.minPrice;
  els.maxPriceInput.value = state.draftFilters.maxPrice;
  els.inStockInput.checked = state.draftFilters.inStockOnly;
  els.sortSelect.value = state.draftFilters.sortBy;
  els.pageSizeSelect.value = String(state.productPage.limit);

  els.specFilterSelect.innerHTML = '<option value="">Не выбрана</option>';
  const parameters = [...state.parameters].sort((left, right) => left.name.localeCompare(right.name, "ru"));
  for (const parameter of parameters) {
    const option = document.createElement("option");
    option.value = String(parameter.id);
    option.textContent = parameter.name;
    els.specFilterSelect.append(option);
  }
  els.specFilterSelect.value = state.draftFilters.parameterId;
  renderFilterParameterControls();
}

function renderFilterSummary() {
  const activeFilters = [];
  if (state.appliedFilters.query) {
    activeFilters.push(`поиск: ${state.appliedFilters.query}`);
  }
  if (state.appliedFilters.categoryId) {
    activeFilters.push(`категория: ${getCategoryName(Number(state.appliedFilters.categoryId))}`);
  }
  if (state.appliedFilters.minPrice !== "") {
    activeFilters.push(`цена от ${state.appliedFilters.minPrice}`);
  }
  if (state.appliedFilters.maxPrice !== "") {
    activeFilters.push(`цена до ${state.appliedFilters.maxPrice}`);
  }
  if (state.appliedFilters.inStockOnly) {
    activeFilters.push("только в наличии");
  }
  const parameter = getSelectedParameter(state.appliedFilters.parameterId);
  if (parameter && state.appliedFilters.specValue) {
    const operator = operatorsByType[parameter.parameter_type]
      .find(([value]) => value === state.appliedFilters.specOperator)?.[1];
    activeFilters.push(`${parameter.name}: ${operator} ${state.appliedFilters.specValue}`);
  }

  const prefix = `Найдено товаров: ${state.productPage.total}.`;
  els.filterSummary.textContent = activeFilters.length
    ? `${prefix} Активные фильтры: ${activeFilters.join(", ")}.`
    : `${prefix} Фильтры не применены.`;
}

export function renderEnumerationControls() {
  const currentEnumValueEnumId = els.enumValueEnumSelect.value;
  const currentChildEnumId = els.enumChildSelect.value;
  const currentParameterEnumId = els.parameterEnumSelect.value;
  const currentParameterUnitId = els.parameterUnitSelect.value;
  fillEnumerationSelect(els.enumValueEnumSelect, "Выберите перечисление");
  els.enumValueEnumSelect.value = currentEnumValueEnumId;
  fillEnumerationSelect(els.parameterEnumSelect, "Выберите перечисление");
  els.parameterEnumSelect.value = currentParameterEnumId;
  els.parameterUnitSelect.innerHTML = '<option value="">Без единицы измерения</option>';
  for (const unit of state.measurementUnits) {
    const option = document.createElement("option");
    option.value = String(unit.id);
    option.textContent = `${unit.full_name} (${unit.short_name})`;
    els.parameterUnitSelect.append(option);
  }
  els.parameterUnitSelect.value = currentParameterUnitId;

  const selectedEnumId = Number(els.enumValueEnumSelect.value);
  fillEnumerationSelect(
    els.enumChildSelect,
    "Выберите перечисление",
    Number.isFinite(selectedEnumId) ? selectedEnumId : null,
  );
  els.enumChildSelect.value = currentChildEnumId;
  renderEnumValuesList();

  for (const enumSelect of els.specRows.querySelectorAll('[name="parameter_value"][data-enum-id]')) {
    const currentValue = enumSelect.value;
    fillEnumValueSelect(enumSelect, currentValue, Number(enumSelect.dataset.enumId));
  }
}

function renderEnumValuesList() {
  const enumId = Number(els.enumValueEnumSelect.value);
  const enumeration = state.enumerationDetails.find((item) => item.id === enumId);
  if (!enumeration) {
    els.enumValuesList.innerHTML = '<p>Выберите перечисление, чтобы увидеть значения.</p>';
    return;
  }
  const values = enumeration.values ?? [];
  if (values.length === 0) {
    els.enumValuesList.innerHTML = '<p>Значения пока не добавлены.</p>';
    return;
  }
  els.enumValuesList.innerHTML = values
    .map((item) => {
      const label = item.item_type === "enum" ? `enum: ${escapeHtml(item.child_name ?? "")}` : escapeHtml(item.value ?? "");
      return `<p><strong>${label}</strong><span>приоритет ${item.priority}</span></p>`;
    })
    .join("");
}

export async function renderCategoryParametersList() {
  const categoryId = Number(els.parameterCategorySelect.value);
  if (!categoryId) {
    els.categoryParametersList.innerHTML = '<p>Выберите категорию, чтобы увидеть параметры.</p>';
    return;
  }
  try {
    const parameters = await fetchJson(`/database/categories/${categoryId}/parameters`);
    if (parameters.length === 0) {
      els.categoryParametersList.innerHTML = '<p>Параметры пока не назначены.</p>';
      return;
    }
    els.categoryParametersList.innerHTML = parameters
      .map((item) => {
        const parameter = item.parameter;
        const bounds = item.min_value !== null || item.max_value !== null
          ? `, диапазон ${item.min_value ?? "-∞"}...${item.max_value ?? "+∞"}`
          : "";
        return `<p><strong>${escapeHtml(parameter?.name ?? `#${item.parameter_id}`)}</strong><span>${escapeHtml(parameter?.parameter_type ?? "")}, приоритет ${item.priority}${bounds}</span></p>`;
      })
      .join("");
  } catch (error) {
    els.categoryParametersList.innerHTML = `<p>Ошибка загрузки параметров: ${escapeHtml(error.message)}</p>`;
  }
}

export function renderCategories() {
  const currentUnitId = els.categoryQuantityUnitSelect.value;
  els.categoryQuantityUnitSelect.innerHTML = '<option value="">Не задана</option>';
  for (const unit of state.measurementUnits) {
    const option = document.createElement("option");
    option.value = String(unit.id);
    option.textContent = `${unit.full_name} (${unit.short_name})`;
    els.categoryQuantityUnitSelect.append(option);
  }
  els.categoryQuantityUnitSelect.value = currentUnitId;
  const currentParentCategoryId = els.parentCategorySelect.value;
  const currentProductCategoryId = els.productCategorySelect.value;
  const currentParameterCategoryId = els.parameterCategorySelect.value;
  fillCategorySelect(els.categorySelect, "Все категории", false, true);
  fillCategorySelect(els.parentCategorySelect, "Корневой раздел", true);
  fillCategorySelect(els.productCategorySelect, "Выберите категорию");
  fillCategorySelect(els.parameterCategorySelect, "Выберите категорию");
  els.parentCategorySelect.value = currentParentCategoryId;
  els.productCategorySelect.value = currentProductCategoryId;
  els.parameterCategorySelect.value = currentParameterCategoryId;
  els.categorySelect.value = state.draftFilters.categoryId;

  els.categoryGrid.innerHTML = "";
  const visibleCategories = state.categories.filter((category) => !isCategoryHidden(category));
  if (visibleCategories.length === 0) {
    els.categoryGrid.innerHTML = '<p class="empty">Категории пока не созданы.</p>';
    return;
  }

  for (const category of visibleCategories) {
    const adminActions = isAdmin()
      ? `
      <div class="card-actions">
        <button type="button" data-action="edit-category" data-id="${category.id}">Изменить</button>
        <button type="button" data-action="delete-category" data-id="${category.id}">Удалить</button>
      </div>
    `
      : "";
    const card = document.createElement("article");
    card.className = "category-card";
    card.innerHTML = `
      <strong>${escapeHtml(category.name)}</strong>
      <small>${escapeHtml(category.code)}, порядок ${category.sort_order}${category.parent_id ? `, родитель ${category.parent_id}` : ", корень"}</small>
      <small>Единица количества: ${escapeHtml(state.measurementUnits.find((unit) => unit.id === category.quantity_unit_id)?.short_name ?? "не задана")}</small>
      ${adminActions}
    `;
    card.addEventListener("click", (event) => {
      if (event.target.closest("[data-action]")) {
        return;
      }
      state.draftFilters.categoryId = String(category.id);
      els.categorySelect.value = state.draftFilters.categoryId;
      document.querySelector("#products").scrollIntoView({ behavior: "smooth" });
    });
    els.categoryGrid.append(card);
  }
}

function renderPagination() {
  const { total, limit, offset } = state.productPage;
  const pagesCount = Math.max(1, Math.ceil(total / limit));
  const currentPage = Math.floor(offset / limit) + 1;
  els.pageStatus.textContent = `Страница ${currentPage} из ${pagesCount}`;
  els.previousPageButton.disabled = offset === 0;
  els.nextPageButton.disabled = offset + limit >= total;
  els.productPagination.hidden = total === 0;
  els.pageSizeSelect.value = String(limit);
}

export function renderProducts() {
  const visibleProducts = state.products.filter(
    (product) => !isCategoryHidden(state.categories.find((category) => category.id === product.category_id)),
  );
  els.productGrid.innerHTML = "";
  els.emptyProducts.hidden = visibleProducts.length !== 0;
  renderFilterSummary();
  renderPagination();

  for (const product of visibleProducts) {
    const specs = (product.parameter_values ?? []).slice(0, 4);
    const specItems = specs
      .map((value) => `<li>${escapeHtml(value.parameter?.name ?? `Параметр #${value.parameter_id}`)}: <strong>${escapeHtml(getParameterValueText(value))}</strong></li>`)
      .join("");
    const description = escapeHtml(product.description ?? "Описание товара не заполнено.");
    const categoryName = escapeHtml(getCategoryName(product.category_id));
    const productName = escapeHtml(product.name);
    const productLetter = escapeHtml(product.name.slice(0, 1).toUpperCase());
    const cartQuantity = getCartQuantity(product.id);
    const addToCartText = cartQuantity > 0 ? `В корзине: ${cartQuantity}` : "В корзину";
    const adminActions = isAdmin()
      ? `
          <button type="button" data-action="edit-product" data-id="${product.id}">Изменить</button>
          <button type="button" data-action="change-product-status" data-id="${product.id}" data-status="${product.status === "active" ? "draft" : "active"}">${product.status === "active" ? "В черновик" : "Проверить и активировать"}</button>
          <button type="button" data-action="delete-product" data-id="${product.id}">Удалить</button>
        `
      : "";

    const card = document.createElement("article");
    card.className = "product-card";
    card.innerHTML = `
      <div class="product-media"><span>${productLetter}</span></div>
      <div class="product-body">
        <h3><button class="product-open" type="button" data-action="view-bom" data-id="${product.id}">${productName}</button></h3>
        <p>${description}</p>
        <ul class="specs-list">${specItems}</ul>
        <div class="price">${formatPrice(product.price)}</div>
        <div class="meta">
          <span>${categoryName}</span>
          <span>Остаток: ${product.quantity}</span>
          <span>${product.status === "active" ? "Активное изделие" : "Черновик"}</span>
        </div>
        <div class="card-actions">
          <button type="button" data-action="view-bom" data-id="${product.id}">Состав и расчёт</button>
          <button type="button" data-action="view-technology" data-id="${product.id}">Маршрут</button>
          <button type="button" data-action="add-to-cart" data-id="${product.id}">${addToCartText}</button>
          ${adminActions}
        </div>
      </div>
    `;
    els.productGrid.append(card);
  }
}
