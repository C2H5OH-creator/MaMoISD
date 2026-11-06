import { requestJson, submitJson } from "./api.js";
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

export function addSpecRow(spec = {}) {
  const row = document.createElement("div");
  row.className = "spec-row";
  row.innerHTML = `
    <input name="spec_name" type="text" maxlength="255" placeholder="Название характеристики" value="${escapeHtml(spec.name ?? "")}" />
    <select name="spec_type">
      <option value="value">Произвольное значение</option>
      <option value="enum">Из перечисления</option>
    </select>
    <input name="spec_value" type="text" maxlength="1000" placeholder="Значение" value="${escapeHtml(spec.value ?? "")}" />
    <select name="spec_enum_value_id"></select>
    <button class="button ghost" type="button" data-action="remove-spec-row">Удалить</button>
  `;

  const typeSelect = row.querySelector('[name="spec_type"]');
  const valueInput = row.querySelector('[name="spec_value"]');
  const enumSelect = row.querySelector('[name="spec_enum_value_id"]');
  fillEnumValueSelect(enumSelect, spec.enum_value_id ?? "");
  typeSelect.value = spec.enum_value_id ? "enum" : "value";

  function syncSpecRow() {
    const enumMode = typeSelect.value === "enum";
    valueInput.hidden = enumMode;
    enumSelect.hidden = !enumMode;
  }

  typeSelect.addEventListener("change", syncSpecRow);
  syncSpecRow();
  els.specRows.append(row);
}

function resetSpecRows(specifications = []) {
  els.specRows.innerHTML = "";
  if (specifications.length === 0) {
    addSpecRow();
    return;
  }
  for (const specification of specifications) {
    addSpecRow(specification);
  }
}

function readProductSpecifications() {
  const specs = [];
  for (const row of els.specRows.querySelectorAll(".spec-row")) {
    const name = row.querySelector('[name="spec_name"]').value.trim();
    const type = row.querySelector('[name="spec_type"]').value;
    if (!name) {
      continue;
    }
    if (type === "enum") {
      const enumValueId = row.querySelector('[name="spec_enum_value_id"]').value;
      if (!enumValueId) {
        throw new Error(`Для характеристики "${name}" нужно выбрать значение перечисления`);
      }
      specs.push({
        name,
        enum_value_id: Number(enumValueId),
      });
    } else {
      const value = row.querySelector('[name="spec_value"]').value.trim();
      if (!value) {
        throw new Error(`Для характеристики "${name}" нужно заполнить значение`);
      }
      specs.push({
        name,
        value,
      });
    }
  }
  return specs;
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

  const product = state.products.find((item) => item.id === productId);
  if (!product || !confirm(`Удалить товар "${product.name}"?`)) {
    return;
  }

  try {
    await requestJson(`/database/products/${productId}`, "DELETE");
    if (state.editingProductId === productId) {
      resetProductForm();
    }
    removeFromCart(productId);
    setAdminMessage("Товар удален");
    await loadData();
  } catch (error) {
    setAdminMessage(`Ошибка удаления товара: ${error.message}`, true);
  }
}

function getProductPayload(product, overrides = {}) {
  return {
    name: product.name,
    price: String(product.price),
    quantity: Number(product.quantity),
    description: product.description ?? null,
    specifications: (product.specifications ?? []).map((specification) => ({
      specification_id: specification.id,
    })),
    ...overrides,
  };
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
  resetSpecRows();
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

function editProduct(productId) {
  const product = state.products.find((item) => item.id === productId);
  if (!product) {
    return;
  }

  state.editingProductId = product.id;
  els.productForm.elements.name.value = product.name;
  els.productCategorySelect.value = String(product.category_id);
  els.productForm.elements.price.value = product.price;
  els.productForm.elements.quantity.value = product.quantity;
  els.productForm.elements.description.value = product.description ?? "";
  resetSpecRows(product.specifications ?? []);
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
  const currentProduct = state.products.find((item) => item.id === state.editingProductId);
  let specifications = [];
  try {
    specifications = readProductSpecifications();
  } catch (error) {
    setAdminMessage(`Ошибка характеристик товара: ${error.message}`, true);
    return;
  }
  const payload = {
    name: String(formData.get("name")).trim(),
    category_id: Number(formData.get("category_id")),
    price: String(formData.get("price")).trim(),
    quantity: Number(formData.get("quantity")),
    description: description || null,
    specifications,
  };

  try {
    if (currentProduct) {
      await requestJson(
        `/database/products/${currentProduct.id}`,
        "PATCH",
        getProductPayload(currentProduct, {
          name: payload.name,
          price: payload.price,
          quantity: payload.quantity,
          description: payload.description,
          specifications: payload.specifications,
        }),
      );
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
  const minValue = formData.get("min_value");
  const maxValue = formData.get("max_value");

  try {
    const parameter = await submitJson("/database/parameters", {
      code,
      name: String(formData.get("name")).trim(),
      description,
      parameter_type: parameterType,
      unit_id: null,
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
  els.parameterEnumWrap.hidden = els.parameterTypeSelect.value !== "enum";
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
    editProduct(id);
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
  } else if (button.dataset.action === "remove-spec-row") {
    button.closest(".spec-row")?.remove();
    if (els.specRows.children.length === 0) {
      addSpecRow();
    }
  }
}
