import { fetchJson, submitJson } from "./api.js";
import { normalizeCart, renderCart } from "./cart.js";
import {
  getSelectedParameter,
  renderCategories,
  renderCategoryParametersList,
  renderEnumerationControls,
  renderFilters,
  renderProducts,
  renderStats,
} from "./catalog.js";
import { createEmptyFilters, els, state } from "./state.js";
import { showToast } from "./utils.js";

let productsRequestId = 0;

async function loadEnumerationData() {
  try {
    const enumerations = await fetchJson("/database/enumerations");
    const enumDetails = await Promise.all(
      enumerations.map((enumeration) => fetchJson(`/database/enumerations/${enumeration.id}`)),
    );
    const values = {};
    for (const enumeration of enumDetails) {
      for (const item of enumeration.values ?? []) {
        if (item.item_type === "value" && item.value !== null) {
          values[String(item.id)] = item.value;
        } else if (item.item_type === "enum" && item.child_name !== null) {
          values[String(item.id)] = item.child_name;
        }
      }
    }
    return {
      enumerations,
      details: enumDetails,
      values,
    };
  } catch {
    return {
      enumerations: [],
      details: [],
      values: {},
    };
  }
}

function readDraftFilters() {
  const parameter = getSelectedParameter(els.specFilterSelect.value);
  const valueControl = parameter?.parameter_type === "enum"
    ? els.specEnumValueInput
    : els.specValueInput;
  return {
    query: els.searchInput.value.trim(),
    categoryId: els.categorySelect.value,
    minPrice: els.minPriceInput.value,
    maxPrice: els.maxPriceInput.value,
    inStockOnly: els.inStockInput.checked,
    parameterId: els.specFilterSelect.value,
    specOperator: els.specOperatorSelect.value,
    specValue: valueControl.value.trim(),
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
  if (filters.specValue && !filters.parameterId) {
    errors.push("для значения нужно выбрать характеристику");
  }
  const parameter = getSelectedParameter(filters.parameterId);
  if (parameter?.parameter_type === "integer" && filters.specValue && !Number.isInteger(Number(filters.specValue))) {
    errors.push("значение целочисленной характеристики должно быть целым числом");
  }
  return errors.length ? `Нельзя применить фильтры: ${errors.join(", ")}.` : null;
}

function buildSearchPayload() {
  const filters = [];
  const parameter = getSelectedParameter(state.appliedFilters.parameterId);
  const value = state.appliedFilters.specValue;
  if (parameter && value) {
    const valueFields = {
      integer: "val_int",
      real: "val_real",
      string: "val_str",
      datetime: "val_datetime",
      enum: "enum_value_id",
    };
    filters.push({
      parameter_id: parameter.id,
      operator: state.appliedFilters.specOperator,
      [valueFields[parameter.parameter_type]]: ["integer", "enum"].includes(parameter.parameter_type)
        ? Number(value)
        : value,
    });
  }
  return {
    category_id: state.appliedFilters.categoryId ? Number(state.appliedFilters.categoryId) : null,
    filters,
    query: state.appliedFilters.query || null,
    min_price: state.appliedFilters.minPrice === "" ? null : state.appliedFilters.minPrice,
    max_price: state.appliedFilters.maxPrice === "" ? null : state.appliedFilters.maxPrice,
    in_stock_only: state.appliedFilters.inStockOnly,
    sort: state.appliedFilters.sortBy,
    limit: state.productPage.limit,
    offset: state.productPage.offset,
  };
}

export async function loadProducts() {
  const requestId = ++productsRequestId;
  const page = await submitJson("/database/products/search", buildSearchPayload());
  if (requestId !== productsRequestId) {
    return;
  }
  if (page.total > 0 && page.offset >= page.total) {
    state.productPage.offset = Math.floor((page.total - 1) / page.limit) * page.limit;
    return loadProducts();
  }

  state.products = page.items;
  state.productPage = {
    total: page.total,
    limit: page.limit,
    offset: page.offset,
  };
  for (const product of page.items) {
    state.productCache[String(product.id)] = product;
  }
  renderProducts();
  renderCart();
}

async function restoreCartProducts() {
  const missingIds = Object.keys(state.cart).filter((productId) => !state.productCache[productId]);
  await Promise.all(missingIds.map(async (productId) => {
    try {
      const product = await fetchJson(`/database/products/${productId}`);
      state.productCache[productId] = product;
    } catch (error) {
      if (error.status === 404) {
        delete state.cart[productId];
        delete state.productCache[productId];
        return;
      }
      throw error;
    }
  }));
}

export async function loadData() {
  const [categories, parameters, databaseInfo, enumData, measurementUnits] = await Promise.all([
    fetchJson("/database/categories"),
    fetchJson("/database/parameters"),
    fetchJson("/database/info"),
    loadEnumerationData(),
    fetchJson("/database/measurement-units"),
  ]);

  state.categories = categories;
  state.parameters = parameters;
  state.databaseInfo = databaseInfo;
  state.measurementUnits = measurementUnits;
  state.enumerations = enumData.enumerations;
  state.enumerationDetails = enumData.details;
  state.enumValues = enumData.values;

  renderStats();
  renderFilters();
  renderCategories();
  renderEnumerationControls();
  await renderCategoryParametersList();
  await loadProducts();
  await restoreCartProducts();
  normalizeCart();
  renderCart();
  document.dispatchEvent(new Event("data-loaded"));
}

export async function applyFilters() {
  const filters = readDraftFilters();
  const validationError = validateFilters(filters);
  if (validationError) {
    showToast(validationError);
    return;
  }

  const previousFilters = state.appliedFilters;
  const previousOffset = state.productPage.offset;
  state.draftFilters = { ...filters };
  state.appliedFilters = { ...filters };
  state.productPage.offset = 0;
  try {
    await loadProducts();
  } catch (error) {
    state.appliedFilters = previousFilters;
    state.productPage.offset = previousOffset;
    showToast(`Не удалось применить фильтры: ${error.message}`);
  }
}

export async function resetFilters() {
  const previousFilters = state.appliedFilters;
  const previousOffset = state.productPage.offset;
  state.draftFilters = createEmptyFilters();
  state.appliedFilters = createEmptyFilters();
  state.productPage.offset = 0;
  renderFilters();
  try {
    await loadProducts();
  } catch (error) {
    state.appliedFilters = previousFilters;
    state.productPage.offset = previousOffset;
    showToast(`Не удалось сбросить фильтры: ${error.message}`);
  }
}

export async function changePage(direction) {
  const previousOffset = state.productPage.offset;
  state.productPage.offset = Math.max(0, previousOffset + direction * state.productPage.limit);
  try {
    await loadProducts();
  } catch (error) {
    state.productPage.offset = previousOffset;
    showToast(`Не удалось загрузить страницу: ${error.message}`);
  }
}

export async function changePageSize() {
  const previousLimit = state.productPage.limit;
  const previousOffset = state.productPage.offset;
  state.productPage.limit = Number(els.pageSizeSelect.value);
  state.productPage.offset = 0;
  try {
    await loadProducts();
  } catch (error) {
    state.productPage.limit = previousLimit;
    state.productPage.offset = previousOffset;
    els.pageSizeSelect.value = String(previousLimit);
    showToast(`Не удалось изменить размер страницы: ${error.message}`);
  }
}
