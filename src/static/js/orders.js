import { fetchJson, requestJson } from "./api.js";
import { bomResultsMarkup } from "./bom-view.js";
import { formatDecimal, positiveDecimal } from "./decimal.js";
import { els, isAdmin, state } from "./state.js";
import { escapeHtml, showToast } from "./utils.js";

function setStatus(element, message, error = false) {
  element.textContent = message;
  element.classList.toggle("is-error", error);
}

function formatOrderDate(value) {
  const parts = String(value).match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})/);
  return parts ? `${parts[3]}.${parts[2]}.${parts[1]} ${parts[4]}` : String(value);
}

function renderCreateControl() {
  const selection = state.bom.configurationSelection;
  const visible = Boolean(selection?.variant_id && isAdmin());
  els.orderCreatePanel.hidden = !visible;
  els.orderCreateStatus.hidden = !visible;
  els.orderCreateButton.disabled = state.orders.creating || state.bom.loading || !state.bom.calculation || els.bomResults.hidden;
  const variant = state.configuration.variants.find((item) => item.id === selection?.variant_id);
  els.orderCreateHint.textContent = visible ? `Сохранённый вариант «${variant?.name ?? selection.variant_id}». Количество — из поля «Количество выпуска».` : "";
}

function quantityMatchesCalculation() {
  try {
    return positiveDecimal(els.bomQuantity.value) === state.bom.productionQuantity;
  } catch {
    return false;
  }
}

async function loadOrders(reset = false) {
  if (reset) state.orders.offset = 0;
  const requestId = ++state.orders.requestId;
  els.ordersPrevious.disabled = true;
  els.ordersNext.disabled = true;
  els.ordersList.replaceChildren();
  setStatus(els.ordersStatus, "Загрузка заказов…");
  try {
    const result = await fetchJson(`/database/orders?limit=${state.orders.limit}&offset=${state.orders.offset}`);
    if (requestId !== state.orders.requestId) return;
    state.orders.total = result.total;
    els.ordersList.innerHTML = result.items.map((order) => `<article class="bom-direct-row">
      <div><strong>Заказ №${order.id} · ${escapeHtml(order.product_name)}</strong>
      <p>${escapeHtml(order.variant_name)} · ${escapeHtml(formatDecimal(order.quantity))} ед. · ${escapeHtml(formatOrderDate(order.created_at))}</p></div>
      <button class="button ghost" type="button" data-order-id="${order.id}">Спецификация</button>
    </article>`).join("");
    els.ordersPage.textContent = result.total ? `${result.offset + 1}–${result.offset + result.items.length} из ${result.total}` : "Заказов нет";
    els.ordersPrevious.disabled = result.offset === 0;
    els.ordersNext.disabled = result.offset + result.items.length >= result.total;
    setStatus(els.ordersStatus, result.total ? "Выберите заказ для просмотра состава и сводных норм." : "Сохранённых заказов пока нет.");
  } catch (error) {
    if (requestId === state.orders.requestId) setStatus(els.ordersStatus, error.message, true);
  }
}

async function openOrder(orderId) {
  const requestId = ++state.orders.specificationId;
  els.orderTitle.textContent = `Заказ №${orderId}`;
  els.orderDetails.textContent = "";
  els.orderResults.hidden = true;
  setStatus(els.orderStatus, "Загрузка спецификации…");
  if (!els.orderDialog.open) els.orderDialog.showModal();
  try {
    const view = await fetchJson(`/database/orders/${orderId}/specification`);
    if (!els.orderDialog.open || requestId !== state.orders.specificationId) return;
    const order = view.order;
    els.orderDetails.textContent = `${order.product_name} · ${order.variant_name} · ${formatDecimal(order.quantity)} ед. · ${formatOrderDate(order.created_at)}`;
    els.orderResults.innerHTML = bomResultsMarkup(view.tree, view.calculation, order.quantity, "order");
    els.orderResults.hidden = false;
    setStatus(els.orderStatus, "Состав заказа зафиксирован выбранным вариантом. Количества рассчитаны на весь заказ.");
  } catch (error) {
    if (els.orderDialog.open && requestId === state.orders.specificationId) setStatus(els.orderStatus, error.message, true);
  }
}

async function createOrder() {
  const selection = state.bom.configurationSelection;
  if (!isAdmin() || !selection?.variant_id || state.orders.creating || state.bom.loading || !state.bom.calculation || els.bomResults.hidden || !quantityMatchesCalculation()) return;
  const session = state.bom.sessionId;
  const variantId = selection.variant_id;
  const current = () => els.bomDialog.open && session === state.bom.sessionId && state.bom.configurationSelection?.variant_id === variantId;
  let order;
  try {
    const quantity = positiveDecimal(els.bomQuantity.value);
    state.orders.creating = true;
    renderCreateControl();
    setStatus(els.orderCreateStatus, "Создание заказа…");
    order = await requestJson("/database/orders", "POST", { product_id: state.bom.product.id, variant_id: variantId, quantity });
    if (current()) setStatus(els.orderCreateStatus, `Создан заказ №${order.id}.`);
    showToast(`Создан заказ №${order.id}.`);
    await loadOrders(true);
    if (current()) await openOrder(order.id);
  } catch (error) {
    const message = order ? `Заказ №${order.id} создан. Не удалось обновить просмотр: ${error.message}` : `Заказ не создан: ${error.message}`;
    if (current()) setStatus(els.orderCreateStatus, message, true);
    else showToast(message);
  } finally {
    state.orders.creating = false;
    renderCreateControl();
  }
}

export function initOrders() {
  document.addEventListener("bom-context-ready", () => {
    setStatus(els.orderCreateStatus, "");
    renderCreateControl();
  });
  document.addEventListener("auth-state-changed", renderCreateControl);
  els.orderCreateButton.addEventListener("click", createOrder);
  els.ordersRefresh.addEventListener("click", () => loadOrders(true));
  els.ordersPrevious.addEventListener("click", () => { state.orders.offset = Math.max(0, state.orders.offset - state.orders.limit); loadOrders(); });
  els.ordersNext.addEventListener("click", () => { state.orders.offset += state.orders.limit; loadOrders(); });
  els.ordersList.addEventListener("click", (event) => {
    const button = event.target.closest("[data-order-id]");
    if (button) openOrder(Number(button.dataset.orderId));
  });
  els.orderClose.addEventListener("click", () => els.orderDialog.close());
  els.orderDialog.addEventListener("close", () => { ++state.orders.specificationId; });
  loadOrders();
}
