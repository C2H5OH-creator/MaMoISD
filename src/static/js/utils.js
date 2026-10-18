import { els, state } from "./state.js";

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

export function getSpecValue(spec) {
  if (spec.value !== null && spec.value !== undefined) {
    const customUnit = spec.custom_unit_short_name ? ` ${spec.custom_unit_short_name}` : "";
    return `${spec.value}${customUnit}`;
  }

  if (spec.enum_value_id !== null && spec.enum_value_id !== undefined) {
    return state.enumValues[String(spec.enum_value_id)] ?? `enum #${spec.enum_value_id}`;
  }

  return "не задано";
}

function getFinalEnumValues() {
  return state.enumerationDetails.flatMap((enumeration) =>
    (enumeration.values ?? [])
      .filter((item) => item.item_type === "value" && item.value !== null)
      .map((item) => ({
        id: item.id,
        value: item.value,
        enumId: enumeration.id,
        enumName: enumeration.name,
      })),
  );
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

export function fillEnumValueSelect(select, selectedValue = "") {
  select.innerHTML = '<option value="">Выберите значение</option>';
  for (const item of getFinalEnumValues()) {
    const option = document.createElement("option");
    option.value = String(item.id);
    option.textContent = `${item.enumName}: ${item.value}`;
    select.append(option);
  }
  select.value = selectedValue ? String(selectedValue) : "";
}

export function fillCategorySelect(select, placeholder, includeRoot = false) {
  select.innerHTML = "";
  const defaultOption = document.createElement("option");
  defaultOption.value = "";
  defaultOption.textContent = placeholder;
  select.append(defaultOption);

  if (includeRoot) {
    defaultOption.textContent = "Корневой раздел";
  }

  for (const category of state.categories) {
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
