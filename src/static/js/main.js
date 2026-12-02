import { initOrders } from "./orders.js";
import { initConfiguration } from "./configuration.js";
import { initBom } from "./bom.js";
import { initTechnology } from "./technology.js";
import { initProductPage } from "./product-page.js";
import {
  handleCardAction,
  handleCategorySubmit,
  handleEnumerationSubmit,
  handleEnumValueSubmit,
  handleParameterSubmit,
  handleParameterCopy,
  handleProductSubmit,
  loadProductParameterValues,
  resetCategoryForm,
  resetProductForm,
  toggleEnumValueMode,
  toggleParameterEnumMode,
} from "./admin.js";
import {
  handleLoginSubmit,
  handleLogout,
  renderAuthState,
} from "./auth.js";
import { clearCart, handleCartInput } from "./cart.js";
import {
  handleFilterParameterChange,
  renderCategoryParametersList,
  renderEnumerationControls,
} from "./catalog.js";
import {
  applyFilters,
  changePage,
  changePageSize,
  loadData,
  resetFilters,
} from "./data.js";
import { els } from "./state.js";
import { renderError, showToast } from "./utils.js";

async function init() {
  renderAuthState();
  try {
    await loadData();
    renderAuthState();
    resetProductForm();
    toggleParameterEnumMode();
  } catch (error) {
    renderError(error);
  }
}

els.applyFiltersButton.addEventListener("click", applyFilters);
els.resetFiltersButton.addEventListener("click", resetFilters);
els.specFilterSelect.addEventListener("change", handleFilterParameterChange);
els.previousPageButton.addEventListener("click", () => changePage(-1));
els.nextPageButton.addEventListener("click", () => changePage(1));
els.pageSizeSelect.addEventListener("change", changePageSize);
els.loginForm.addEventListener("submit", handleLoginSubmit);
els.logoutButton.addEventListener("click", handleLogout);
els.categoryForm.addEventListener("submit", handleCategorySubmit);
els.productForm.addEventListener("submit", handleProductSubmit);
els.enumerationForm.addEventListener("submit", handleEnumerationSubmit);
els.enumValueForm.addEventListener("submit", handleEnumValueSubmit);
els.parameterForm.addEventListener("submit", handleParameterSubmit);
els.copyFromParentButton.addEventListener("click", handleParameterCopy);
els.copyToDescendantsButton.addEventListener("click", handleParameterCopy);
els.categoryCancelButton.addEventListener("click", resetCategoryForm);
els.productCancelButton.addEventListener("click", resetProductForm);
els.productCategorySelect.addEventListener("change", () => loadProductParameterValues());
els.enumValueEnumSelect.addEventListener("change", renderEnumerationControls);
els.enumItemTypeSelect.addEventListener("change", toggleEnumValueMode);
els.parameterCategorySelect.addEventListener("change", renderCategoryParametersList);
els.parameterTypeSelect.addEventListener("change", toggleParameterEnumMode);
els.clearCartButton.addEventListener("click", clearCart);
els.checkoutButton.addEventListener("click", () => {
  showToast("Для заказа варианта откройте карточку изделия, выберите сохранённый вариант и количество выпуска.");
});
els.cartItems.addEventListener("change", handleCartInput);
document.addEventListener("click", handleCardAction);

initBom();
initConfiguration();
initOrders();
initTechnology();
initProductPage();
init();
