import { fetchJson, requestJson, submitJson } from "./api.js";
import {
  addToCart,
  removeFromCart,
  setCartQuantity,
} from "./cart.js";
import {
  renderCategoryParametersList,
  renderEnumerationControls,
} from "./catalog.js";
import { loadData } from "./data.js";
import { els, isAdmin, state } from "./state.js";
import {
  escapeHtml,
  fillCategorySelect,
  fillEnumValueSelect,
  getCartQuantity,
  setAdminMessage,
  showToast,
} from "./utils.js";

const parameterValueFields = {
  integer: "val_int",
  real: "val_real",
  string: "val_str",
  datetime: "val_datetime",
  enum: "enum_value_id",
};

function renderProductParameterRows(assignments, parameterValues) {
  els.specRows.innerHTML = "";
  if (assignments.length === 0) {
    els.specRows.innerHTML = "<p>Сначала назначьте параметры выбранной категории.</p>";
    return;
  }

  const valuesByParameter = new Map(
    parameterValues.map((value) => [value.parameter_id, value]),
  );
  for (const assignment of assignments) {
    const parameter = assignment.parameter;
    if (!parameter) {
      continue;
    }
    const savedValue = valuesByParameter.get(parameter.id);
    const valueField = parameterValueFields[parameter.parameter_type];
    const currentValue = savedValue?.[valueField];
    const row = document.createElement("div");
    row.className = "spec-row";
    row.dataset.parameterId = String(parameter.id);
    row.dataset.parameterType = parameter.parameter_type;

    const requiredText = assignment.is_required ? ", обязательный" : "";
    const unit = state.measurementUnits.find((item) => item.id === parameter.unit_id);
    const unitText = unit ? `, ${unit.short_name}` : "";
    const boundsText = assignment.min_value !== null || assignment.max_value !== null
      ? `, диапазон ${assignment.min_value ?? "−∞"}…${assignment.max_value ?? "+∞"}`
      : "";
    row.innerHTML = `
      <label>
        <span>${escapeHtml(parameter.name)} (${escapeHtml(parameter.code)})${requiredText}</span>
        ${parameter.parameter_type === "enum"
          ? '<select name="parameter_value"><option value="">Не задано</option></select>'
          : `<input name="parameter_value" type="${parameter.parameter_type === "datetime" ? "datetime-local" : parameter.parameter_type === "string" ? "text" : "number"}" ${parameter.parameter_type === "integer" ? 'step="1"' : ["real", "datetime"].includes(parameter.parameter_type) ? 'step="any"' : ""} ${parameter.parameter_type === "string" ? 'maxlength="1000"' : ""} />`}
      </label>
      <small>${escapeHtml(`${parameter.parameter_type}${unitText}${boundsText}`)}</small>
    `;
    const control = row.querySelector('[name="parameter_value"]');
    if (parameter.parameter_type === "enum") {
      control.dataset.enumId = String(parameter.enum_id);
      fillEnumValueSelect(control, currentValue ?? "", parameter.enum_id);
    } else if (currentValue !== null && currentValue !== undefined) {
      control.value = parameter.parameter_type === "datetime"
        ? String(currentValue).slice(0, 23)
        : String(currentValue);
      if (parameter.parameter_type === "datetime") {
        // Поле браузера показывает миллисекунды, PostgreSQL хранит микросекунды.
        // При редактировании остальных полей сохраняем исходную точность даты.
        control.dataset.originalDatetime = String(currentValue);
        control.dataset.displayedDatetime = control.value;
      }
    }
    els.specRows.append(row);
  }
}

export async function loadProductParameterValues(parameterValues = []) {
  const categoryId = Number(els.productCategorySelect.value);
  if (!categoryId) {
    els.specRows.innerHTML = "<p>Выберите категорию, чтобы увидеть её параметры.</p>";
    return;
  }
  try {
    const assignments = await fetchJson(`/database/categories/${categoryId}/parameters`);
    if (Number(els.productCategorySelect.value) === categoryId) {
      renderProductParameterRows(assignments, parameterValues);
    }
  } catch (error) {
    els.specRows.innerHTML = `<p>Ошибка загрузки параметров: ${escapeHtml(error.message)}</p>`;
  }
}

function readProductParameterValues() {
  const values = [];
  for (const row of els.specRows.querySelectorAll(".spec-row[data-parameter-id]")) {
    const control = row.querySelector('[name="parameter_value"]');
    let rawValue = control.value.trim();
    if (!rawValue) {
      continue;
    }
    const parameterType = row.dataset.parameterType;
    if (parameterType === "datetime" && rawValue === control.dataset.displayedDatetime) {
      rawValue = control.dataset.originalDatetime;
    }
    const valueField = parameterValueFields[parameterType];
    values.push({
      parameter_id: Number(row.dataset.parameterId),
      [valueField]: parameterType === "integer" || parameterType === "enum"
        ? Number(rawValue)
        : rawValue,
    });
  }
  return values;
}

async function deleteCategory(categoryId) {
  if (!isAdmin()) {
    showToast("Для удаления категории нужно войти как администратор.");
    return;
  }

  const category = state.categories.find((item) => item.id === categoryId);
  if (!category || !confirm(`Удалить категорию "${category.name}"?`)) {
    return;
  }

  try {
    await requestJson(`/database/categories/${categoryId}`, "DELETE");
    if (state.draftFilters.categoryId === String(categoryId)) {
      state.draftFilters.categoryId = "";
    }
    if (state.appliedFilters.categoryId === String(categoryId)) {
      state.appliedFilters.categoryId = "";
    }
    if (state.editingCategoryId === categoryId) {
      resetCategoryForm();
    }
    setAdminMessage("Категория удалена");
    await loadData();
  } catch (error) {
    setAdminMessage(`Ошибка удаления категории: ${error.message}`, true);
  }
}

async function deleteProduct(productId) {
  if (!isAdmin()) {
    showToast("Для удаления товара нужно войти как администратор.");
    return;
  }

  const product = state.productCache[String(productId)];
  if (!product || !confirm(`Удалить товар "${product.name}"?`)) {
    return;
  }

  try {
    await requestJson(`/database/products/${productId}`, "DELETE");
    if (state.editingProductId === productId) {
      resetProductForm();
    }
    removeFromCart(productId);
    delete state.productCache[String(productId)];
    setAdminMessage("Товар удален");
    await loadData();
  } catch (error) {
    setAdminMessage(`Ошибка удаления товара: ${error.message}`, true);
  }
}

export function resetCategoryForm() {
  state.editingCategoryId = null;
  els.categoryForm.reset();
  els.categoryForm.elements.name.readOnly = false;
  els.categoryForm.elements.code.readOnly = false;
  els.parentCategorySelect.disabled = false;
  els.categoryFormTitle.textContent = "Новая категория";
  els.categorySubmitButton.textContent = "Создать категорию";
  els.categoryCancelButton.hidden = true;
  fillCategorySelect(els.parentCategorySelect, "Корневой раздел", true);
}

export function resetProductForm() {
  state.editingProductId = null;
  els.productForm.reset();
  els.productFormTitle.textContent = "Новый товар";
  els.productSubmitButton.textContent = "Создать товар";
  els.productCancelButton.hidden = true;
  fillCategorySelect(els.productCategorySelect, "Выберите категорию");
  loadProductParameterValues();
}

function editCategory(categoryId) {
  const category = state.categories.find((item) => item.id === categoryId);
  if (!category) {
    return;
  }

  state.editingCategoryId = category.id;
  els.categoryForm.elements.name.value = category.name;
  els.categoryForm.elements.code.value = category.code;
  els.categoryForm.elements.sort_order.value = category.sort_order;
  els.categoryQuantityUnitSelect.value = category.quantity_unit_id ?? "";
  els.categoryForm.elements.name.readOnly = category.parent_id === null;
  els.categoryForm.elements.code.readOnly = category.parent_id === null;
  els.parentCategorySelect.disabled = category.parent_id === null;
  els.parentCategorySelect.value = category.parent_id ? String(category.parent_id) : "";
  els.categoryFormTitle.textContent = `Редактирование категории #${category.id}`;
  els.categorySubmitButton.textContent = "Сохранить категорию";
  els.categoryCancelButton.hidden = false;
  document.querySelector("#admin").scrollIntoView({ behavior: "smooth" });
}

async function editProduct(productId) {
  const product = state.productCache[String(productId)];
  if (!product) {
    return;
  }

  state.editingProductId = product.id;
  els.productForm.elements.name.value = product.name;
  els.productCategorySelect.value = String(product.category_id);
  els.productForm.elements.product_kind.value = product.product_kind;
  els.productForm.elements.price.value = product.price;
  els.productForm.elements.quantity.value = product.quantity;
  els.productForm.elements.description.value = product.description ?? "";
  await loadProductParameterValues(product.parameter_values ?? []);
  els.productFormTitle.textContent = `Редактирование товара #${product.id}`;
  els.productSubmitButton.textContent = "Сохранить товар";
  els.productCancelButton.hidden = false;
  document.querySelector("#admin").scrollIntoView({ behavior: "smooth" });
}

export async function handleCategorySubmit(event) {
  event.preventDefault();
  if (!isAdmin()) {
    setAdminMessage("Для сохранения категории нужно войти как администратор.", true);
    return;
  }

  const formData = new FormData(els.categoryForm);
  const parentId = formData.get("parent_id");
  const currentCategory = state.categories.find((item) => item.id === state.editingCategoryId);
  const payload = {
    name: String(formData.get("name")).trim(),
    code: String(formData.get("code")).trim(),
    sort_order: Number(formData.get("sort_order")),
    quantity_unit_id: formData.get("quantity_unit_id") ? Number(formData.get("quantity_unit_id")) : null,
    parent_id: parentId ? Number(parentId) : null,
  };

  try {
    if (currentCategory) {
      if (payload.parent_id === currentCategory.id) {
        throw new Error("Категория не может быть родителем самой себе");
      }
      const root = state.categories.find((item) => item.parent_id === null);
      const targetParentId = payload.parent_id ?? root?.id;
      await requestJson(`/database/categories/${currentCategory.id}`, "PATCH", {
        name: payload.name,
        code: payload.code,
        sort_order: payload.sort_order,
        quantity_unit_id: payload.quantity_unit_id,
      });
      if (currentCategory.parent_id !== null && targetParentId !== currentCategory.parent_id) {
        await requestJson(`/database/categories/${currentCategory.id}/move`, "PATCH", {
          new_parent_id: targetParentId,
        });
      }
      resetCategoryForm();
      setAdminMessage("Категория обновлена");
    } else {
      await submitJson("/database/categories", payload);
      resetCategoryForm();
      setAdminMessage("Категория создана");
    }
    await loadData();
  } catch (error) {
    setAdminMessage(`Ошибка сохранения категории: ${error.message}`, true);
  }
}

export async function handleProductSubmit(event) {
  event.preventDefault();
  if (!isAdmin()) {
    setAdminMessage("Для сохранения товара нужно войти как администратор.", true);
    return;
  }

  const formData = new FormData(els.productForm);
  const description = String(formData.get("description")).trim();
  const currentProduct = state.productCache[String(state.editingProductId)];
  const payload = {
    name: String(formData.get("name")).trim(),
    product_kind: String(formData.get("product_kind")),
    category_id: Number(formData.get("category_id")),
    price: String(formData.get("price")).trim(),
    quantity: Number(formData.get("quantity")),
    description: description || null,
    parameter_values: readProductParameterValues(),
  };

  try {
    if (currentProduct) {
      await requestJson(`/database/products/${currentProduct.id}`, "PATCH", {
        name: payload.name,
        product_kind: payload.product_kind,
        price: payload.price,
        quantity: payload.quantity,
        description: payload.description,
        parameter_values: payload.parameter_values,
      });
      if (payload.category_id !== currentProduct.category_id) {
        await requestJson(`/database/products/${currentProduct.id}/move`, "PATCH", {
          new_category_id: payload.category_id,
        });
      }
      resetProductForm();
      setAdminMessage("Товар обновлен");
    } else {
      await submitJson("/database/products", payload);
      resetProductForm();
      setAdminMessage("Товар создан");
    }
    await loadData();
  } catch (error) {
    setAdminMessage(`Ошибка сохранения товара: ${error.message}`, true);
  }
}

export async function handleEnumerationSubmit(event) {
  event.preventDefault();
  if (!isAdmin()) {
    setAdminMessage("Для создания перечисления нужно войти как администратор.", true);
    return;
  }
  const formData = new FormData(els.enumerationForm);
  const description = String(formData.get("description")).trim();
  try {
    await submitJson("/database/enumerations", {
      name: String(formData.get("name")).trim(),
      description: description || null,
    });
    els.enumerationForm.reset();
    setAdminMessage("Перечисление создано");
    await loadData();
  } catch (error) {
    setAdminMessage(`Ошибка создания перечисления: ${error.message}`, true);
  }
}

export async function handleEnumValueSubmit(event) {
  event.preventDefault();
  if (!isAdmin()) {
    setAdminMessage("Для добавления значения нужно войти как администратор.", true);
    return;
  }
  const formData = new FormData(els.enumValueForm);
  const enumId = Number(formData.get("enum_id"));
  const itemType = String(formData.get("item_type"));
  const description = String(formData.get("description")).trim();
  const payload = {
    item_type: itemType,
    value: null,
    child_enum_id: null,
    priority: Number(formData.get("priority") || 0),
    description: description || null,
  };

  if (itemType === "enum") {
    payload.child_enum_id = Number(formData.get("child_enum_id"));
  } else {
    payload.value = String(formData.get("value")).trim();
  }

  try {
    await submitJson(`/database/enumerations/${enumId}/values`, payload);
    const selectedEnumId = els.enumValueEnumSelect.value;
    els.enumValueForm.reset();
    els.enumValueEnumSelect.value = selectedEnumId;
    toggleEnumValueMode();
    setAdminMessage("Значение перечисления добавлено");
    await loadData();
    els.enumValueEnumSelect.value = selectedEnumId;
    renderEnumerationControls();
  } catch (error) {
    setAdminMessage(`Ошибка добавления значения: ${error.message}`, true);
  }
}

export async function handleParameterSubmit(event) {
  event.preventDefault();
  if (!isAdmin()) {
    setAdminMessage("Для назначения параметра нужно войти как администратор.", true);
    return;
  }
  const formData = new FormData(els.parameterForm);
  const parameterType = String(formData.get("parameter_type"));
  const categoryId = Number(formData.get("category_id"));
  const code = String(formData.get("code")).trim();
  const description = null;
  const enumId = formData.get("enum_id");
  const unitId = formData.get("unit_id");
  const minValue = formData.get("min_value");
  const maxValue = formData.get("max_value");

  try {
    const parameter = await submitJson("/database/parameters", {
      code,
      name: String(formData.get("name")).trim(),
      description,
      parameter_type: parameterType,
      unit_id: ["integer", "real"].includes(parameterType) && unitId ? Number(unitId) : null,
      enum_id: parameterType === "enum" ? Number(enumId) : null,
    });
    await submitJson(`/database/categories/${categoryId}/parameters`, {
      parameter_id: parameter.id,
      priority: Number(formData.get("priority") || 0),
      is_required: formData.get("is_required") === "on",
      min_value: minValue === "" ? null : String(minValue),
      max_value: maxValue === "" ? null : String(maxValue),
    });
    const selectedCategoryId = els.parameterCategorySelect.value;
    els.parameterForm.reset();
    els.parameterCategorySelect.value = selectedCategoryId;
    toggleParameterEnumMode();
    setAdminMessage("Параметр создан и назначен выбранной категории.");
    await renderCategoryParametersList();
  } catch (error) {
    setAdminMessage(`Ошибка назначения параметра: ${error.message}`, true);
  }
}

export async function handleParameterCopy(event) {
  if (!isAdmin()) {
    setAdminMessage("Для копирования параметров нужны права администратора.", true);
    return;
  }
  const categoryId = Number(els.parameterCategorySelect.value);
  if (!categoryId) {
    setAdminMessage("Выберите категорию для копирования параметров.", true);
    return;
  }
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const result = await requestJson(
      `/database/categories/${categoryId}/parameters/copy-${button.dataset.direction}`, "POST",
    );
    setAdminMessage(button.dataset.direction === "to-descendants"
      ? `Потомкам добавлено назначений: ${result.copied_count}.`
      : "Отсутствующие параметры скопированы от родителя.");
    await renderCategoryParametersList();
  } catch (error) {
    setAdminMessage(`Ошибка копирования параметров: ${error.message}`, true);
  } finally {
    button.disabled = false;
  }
}

export function toggleEnumValueMode() {
  const enumMode = els.enumItemTypeSelect.value === "enum";
  els.enumValueTextWrap.hidden = enumMode;
  els.enumChildWrap.hidden = !enumMode;
}

export function toggleParameterEnumMode() {
  const parameterType = els.parameterTypeSelect.value;
  els.parameterEnumWrap.hidden = parameterType !== "enum";
  els.parameterUnitWrap.hidden = !["integer", "real"].includes(parameterType);
}

export async function handleCardAction(event) {
  const button = event.target.closest("[data-action]");
  if (!button) {
    return;
  }

  event.stopPropagation();
  const id = Number(button.dataset.id);
  if (
    ["edit-category", "delete-category", "edit-product", "delete-product", "change-product-status"].includes(button.dataset.action)
    && !isAdmin()
  ) {
    showToast("Для редактирования данных нужно войти как администратор.");
    return;
  }

  if (button.dataset.action === "edit-category") {
    editCategory(id);
  } else if (button.dataset.action === "delete-category") {
    await deleteCategory(id);
  } else if (button.dataset.action === "add-to-cart") {
    addToCart(id);
  } else if (button.dataset.action === "edit-product") {
    await editProduct(id);
  } else if (button.dataset.action === "delete-product") {
    await deleteProduct(id);
  } else if (button.dataset.action === "change-product-status") {
    button.disabled = true;
    try {
      await requestJson(`/database/products/${id}/status`, "PATCH", {status: button.dataset.status});
      setAdminMessage(button.dataset.status === "active" ? "Изделие активировано: обязательные параметры заполнены." : "Изделие переведено в черновик.");
      await loadData();
    } catch (error) {
      setAdminMessage(`Ошибка изменения состояния: ${error.message}`, true);
    } finally {
      button.disabled = false;
    }
  } else if (button.dataset.action === "increase-cart") {
    setCartQuantity(id, getCartQuantity(id) + 1);
  } else if (button.dataset.action === "decrease-cart") {
    const nextQuantity = getCartQuantity(id) - 1;
    if (nextQuantity <= 0) {
      removeFromCart(id);
    } else {
      setCartQuantity(id, nextQuantity);
    }
  } else if (button.dataset.action === "remove-from-cart") {
    removeFromCart(id);
  }
}
