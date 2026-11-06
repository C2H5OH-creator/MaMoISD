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
  showToast,
} from "./utils.js";

function getAvailableSpecs() {
  const names = new Set();
  for (const product of state.products) {
    for (const value of product.parameter_values ?? []) {
      if (value.parameter) {
        names.add(value.parameter.name);
      }
    }
  }
  return [...names].sort((left, right) => left.localeCompare(right, "ru"));
}

function getPriceBounds() {
  if (state.products.length === 0) {
    return { min: 0, max: 0 };
  }

  const prices = state.products.map((product) => Number(product.price));
  return {
    min: Math.min(...prices),
    max: Math.max(...prices),
  };
}

function productMatchesText(product) {
  const query = state.appliedFilters.query.trim().toLowerCase();
  if (!query) {
    return true;
  }

  const specText = (product.parameter_values ?? [])
    .map((value) => `${value.parameter?.name ?? ""} ${getParameterValueText(value)}`)
    .join(" ")
    .toLowerCase();

  const text = [
    product.name,
    product.description ?? "",
    getCategoryName(product.category_id),
    specText,
  ]
    .join(" ")
    .toLowerCase();

  return text.includes(query);
}

function productMatchesSpec(product) {
  if (!state.appliedFilters.specName && !state.appliedFilters.specValue.trim()) {
    return true;
  }

  const expectedValue = state.appliedFilters.specValue.trim().toLowerCase();
  return (product.parameter_values ?? []).some((value) => {
    const matchesName = !state.appliedFilters.specName || value.parameter?.name === state.appliedFilters.specName;
    const matchesValue = !expectedValue || getParameterValueText(value).toLowerCase().includes(expectedValue);
    return matchesName && matchesValue;
  });
}

function productMatches(product) {
  const price = Number(product.price);
  const minPrice = state.appliedFilters.minPrice === "" ? null : Number(state.appliedFilters.minPrice);
  const maxPrice = state.appliedFilters.maxPrice === "" ? null : Number(state.appliedFilters.maxPrice);

  return (
    (!state.appliedFilters.categoryId || String(product.category_id) === state.appliedFilters.categoryId)
    && productMatchesText(product)
    && (minPrice === null || price >= minPrice)
    && (maxPrice === null || price <= maxPrice)
    && (!state.appliedFilters.inStockOnly || Number(product.quantity) > 0)
    && productMatchesSpec(product)
  );
}

function sortProducts(products) {
  const sorted = [...products];
  if (state.appliedFilters.sortBy === "price-asc") {
    sorted.sort((left, right) => Number(left.price) - Number(right.price));
  } else if (state.appliedFilters.sortBy === "price-desc") {
    sorted.sort((left, right) => Number(right.price) - Number(left.price));
  } else if (state.appliedFilters.sortBy === "name-asc") {
    sorted.sort((left, right) => left.name.localeCompare(right.name, "ru"));
  } else if (state.appliedFilters.sortBy === "quantity-desc") {
    sorted.sort((left, right) => Number(right.quantity) - Number(left.quantity));
  }
  return sorted;
}

function getFilteredProducts() {
  return sortProducts(state.products.filter(productMatches));
}

export function renderStats() {
  const specsCount = state.products.reduce(
    (count, product) => count + (product.parameter_values?.length ?? 0),
    0,
  );

  els.statsTitle.textContent = "Каталог подключен";
  els.categoriesCount.textContent = state.categories.length;
  els.productsCount.textContent = state.products.length;
  els.specsCount.textContent = specsCount;
}

export function renderFilters() {
  const currentSpecName = state.draftFilters.specName;
  const priceBounds = getPriceBounds();

  els.minPriceInput.placeholder = state.products.length ? String(priceBounds.min) : "Минимальная";
  els.maxPriceInput.placeholder = state.products.length ? String(priceBounds.max) : "Максимальная";
  els.searchInput.value = state.draftFilters.query;
  els.categorySelect.value = state.draftFilters.categoryId;
  els.minPriceInput.value = state.draftFilters.minPrice;
  els.maxPriceInput.value = state.draftFilters.maxPrice;
  els.inStockInput.checked = state.draftFilters.inStockOnly;
  els.specValueInput.value = state.draftFilters.specValue;
  els.sortSelect.value = state.draftFilters.sortBy;

  els.specFilterSelect.innerHTML = '<option value="">Любая характеристика</option>';
  for (const specName of getAvailableSpecs()) {
    const option = document.createElement("option");
    option.value = specName;
    option.textContent = specName;
    els.specFilterSelect.append(option);
  }
  els.specFilterSelect.value = currentSpecName;
}

function renderFilterSummary(productsCount) {
  const activeFilters = [];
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
  if (state.appliedFilters.specName) {
    activeFilters.push(`характеристика: ${state.appliedFilters.specName}`);
  }
  if (state.appliedFilters.specValue.trim()) {
    activeFilters.push(`значение: ${state.appliedFilters.specValue.trim()}`);
  }

  const prefix = `Найдено товаров: ${productsCount}.`;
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
  fillCategorySelect(els.categorySelect, "Все категории");
  fillCategorySelect(els.parentCategorySelect, "Корневой раздел", true);
  fillCategorySelect(els.productCategorySelect, "Выберите категорию");
  fillCategorySelect(els.parameterCategorySelect, "Выберите категорию");
  els.parentCategorySelect.value = currentParentCategoryId;
  els.productCategorySelect.value = currentProductCategoryId;
  els.parameterCategorySelect.value = currentParameterCategoryId;
  els.categorySelect.value = state.draftFilters.categoryId;

  if (state.categories.length === 0) {
    els.categoryGrid.innerHTML = '<p class="empty">Категории пока не созданы.</p>';
    return;
  }

  els.categoryGrid.innerHTML = "";
  for (const category of state.categories) {
    const productsCount = state.products.filter((product) => product.category_id === category.id).length;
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
      <div class="meta"><span>${productsCount} товаров</span></div>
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

export function renderProducts() {
  const products = getFilteredProducts();
  els.productGrid.innerHTML = "";
  els.emptyProducts.hidden = products.length !== 0;
  renderFilterSummary(products.length);

  for (const product of products) {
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
        <h3>${productName}</h3>
        <p>${description}</p>
        <ul class="specs-list">${specItems}</ul>
        <div class="price">${formatPrice(product.price)}</div>
        <div class="meta">
          <span>${categoryName}</span>
          <span>Остаток: ${product.quantity}</span>
          <span>${product.status === "active" ? "Активное изделие" : "Черновик"}</span>
        </div>
        <div class="card-actions">
          <button type="button" data-action="add-to-cart" data-id="${product.id}">${addToCartText}</button>
          ${adminActions}
        </div>
      </div>
    `;
    els.productGrid.append(card);
  }
}

function readDraftFilters() {
  return {
    query: els.searchInput.value.trim(),
    categoryId: els.categorySelect.value,
    minPrice: els.minPriceInput.value,
    maxPrice: els.maxPriceInput.value,
    inStockOnly: els.inStockInput.checked,
    specName: els.specFilterSelect.value,
    specValue: els.specValueInput.value.trim(),
    sortBy: els.sortSelect.value,
  };
}

function validateFilters(filters) {
  const errors = [];
  const minPrice = filters.minPrice === "" ? null : Number(filters.minPrice);
  const maxPrice = filters.maxPrice === "" ? null : Number(filters.maxPrice);

  if (filters.minPrice !== "" && !Number.isFinite(minPrice)) {
    errors.push("минимальная цена должна быть числом");
  }
  if (filters.maxPrice !== "" && !Number.isFinite(maxPrice)) {
    errors.push("максимальная цена должна быть числом");
  }
  if (minPrice !== null && minPrice < 0) {
    errors.push("минимальная цена не может быть отрицательной");
  }
  if (maxPrice !== null && maxPrice < 0) {
    errors.push("максимальная цена не может быть отрицательной");
  }
  if (minPrice !== null && maxPrice !== null && minPrice > maxPrice) {
    errors.push("нижняя граница цены не может быть больше верхней");
  }
  return errors.length ? `Нельзя применить фильтры: ${errors.join(", ")}.` : null;
}

export function applyFilters() {
  const filters = readDraftFilters();
  const validationError = validateFilters(filters);
  if (validationError) {
    showToast(validationError);
    return;
  }

  state.draftFilters = { ...filters };
  state.appliedFilters = { ...filters };
  renderProducts();
}

export function resetFilters() {
  const emptyFilters = {
    query: "",
    categoryId: "",
    minPrice: "",
    maxPrice: "",
    inStockOnly: false,
    specName: "",
    specValue: "",
    sortBy: "default",
  };

  state.draftFilters = { ...emptyFilters };
  state.appliedFilters = { ...emptyFilters };

  els.searchInput.value = "";
  els.categorySelect.value = "";
  els.minPriceInput.value = "";
  els.maxPriceInput.value = "";
  els.inStockInput.checked = false;
  els.specFilterSelect.value = "";
  els.specValueInput.value = "";
  els.sortSelect.value = "default";
  renderProducts();
}
