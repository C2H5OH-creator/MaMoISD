import { els, HIDDEN_CATEGORY_CODES, state } from "./state.js";

export function formatPrice(value) {
  return new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency: "RUB",
    maximumFractionDigits: 0,
  }).format(value);
}

export function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

export function getCategoryName(categoryId) {
  return state.categories.find((category) => category.id === categoryId)?.name ?? "Без категории";
}

export function getParameterValueText(value) {
  if (value.enum_value_id !== null && value.enum_value_id !== undefined) {
    return state.enumValues[String(value.enum_value_id)] ?? `enum #${value.enum_value_id}`;
  }

  for (const field of ["val_int", "val_real", "val_str", "val_datetime"]) {
    if (value[field] !== null && value[field] !== undefined) {
      const unit = state.measurementUnits.find((item) => item.id === value.parameter?.unit_id);
      const unitText = unit && ["val_int", "val_real"].includes(field) ? ` ${unit.short_name}` : "";
      return `${value[field]}${unitText}`;
    }
  }
  return "не задано";
}

function getFinalEnumValues(enumId = null) {
  const detailsById = new Map(state.enumerationDetails.map((item) => [item.id, item]));
  const result = [];

  function collect(currentId, rootName, path) {
    if (path.has(currentId)) {
      return;
    }
    const enumeration = detailsById.get(currentId);
    if (!enumeration) {
      return;
    }
    const nextPath = new Set(path).add(currentId);
    for (const item of enumeration.values ?? []) {
      if (item.item_type === "value" && item.value !== null) {
        result.push({ id: item.id, value: item.value, enumName: rootName });
      } else if (item.item_type === "enum" && item.child_enum_id !== null) {
        collect(item.child_enum_id, rootName, nextPath);
      }
    }
  }

  const rootIds = enumId === null ? state.enumerations.map((item) => item.id) : [enumId];
  for (const rootId of rootIds) {
    collect(rootId, detailsById.get(rootId)?.name ?? `enum #${rootId}`, new Set());
  }
  return result;
}

export function fillEnumerationSelect(select, placeholder, excludeEnumId = null) {
  select.innerHTML = "";
  const defaultOption = document.createElement("option");
  defaultOption.value = "";
  defaultOption.textContent = placeholder;
  select.append(defaultOption);

  for (const enumeration of state.enumerations) {
    if (excludeEnumId !== null && enumeration.id === excludeEnumId) {
      continue;
    }
    const option = document.createElement("option");
    option.value = String(enumeration.id);
    option.textContent = enumeration.name;
    select.append(option);
  }
}

export function fillEnumValueSelect(select, selectedValue = "", enumId = null) {
  select.innerHTML = '<option value="">Не задано</option>';
  for (const item of getFinalEnumValues(enumId)) {
    const option = document.createElement("option");
    option.value = String(item.id);
    option.textContent = `${item.enumName}: ${item.value}`;
    select.append(option);
  }
  select.value = selectedValue ? String(selectedValue) : "";
}

export function isCategoryHidden(category) {
  return HIDDEN_CATEGORY_CODES.includes(category?.code);
}

export function fillCategorySelect(select, placeholder, includeRoot = false, excludeHidden = false) {
  select.innerHTML = "";
  const defaultOption = document.createElement("option");
  defaultOption.value = "";
  defaultOption.textContent = placeholder;
  select.append(defaultOption);

  if (includeRoot) {
    defaultOption.textContent = "Корневой раздел";
  }

  for (const category of state.categories) {
    if (excludeHidden && isCategoryHidden(category)) {
      continue;
    }
    const option = document.createElement("option");
    option.value = String(category.id);
    option.textContent = category.name;
    select.append(option);
  }
}

export function getCartQuantity(productId) {
  return state.cart[String(productId)] ?? 0;
}

export function setAdminMessage(message, isError = false) {
  els.adminMessage.textContent = message;
  els.adminMessage.classList.toggle("is-error", isError);
}

export function showToast(message) {
  els.toast.textContent = message;
  els.toast.hidden = false;
  window.clearTimeout(showToast.timeoutId);
  showToast.timeoutId = window.setTimeout(() => {
    els.toast.hidden = true;
  }, 4200);
}

export function renderError(error) {
  els.statsTitle.textContent = "API недоступен";
  els.categoriesCount.textContent = "0";
  els.productsCount.textContent = "0";
  els.specsCount.textContent = "0";
  els.categoryGrid.innerHTML = '<p class="empty">Не удалось загрузить категории.</p>';
  els.productGrid.innerHTML = "";
  els.emptyProducts.hidden = false;
  els.emptyProducts.textContent = `Не удалось загрузить товары: ${error.message}`;
}
