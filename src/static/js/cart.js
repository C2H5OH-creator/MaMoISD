import { renderProducts } from "./catalog.js";
import { els, saveCart, state } from "./state.js";
import {
  escapeHtml,
  formatPrice,
  getCartQuantity,
  getCategoryName,
  showToast,
} from "./utils.js";

function getCartEntries() {
  return Object.entries(state.cart)
    .map(([productId, quantity]) => ({
      product: state.products.find((item) => item.id === Number(productId)),
      quantity,
    }))
    .filter((entry) => entry.product);
}

export function renderCart() {
  const entries = getCartEntries();
  const itemsCount = entries.reduce((total, entry) => total + entry.quantity, 0);
  const total = entries.reduce(
    (sum, entry) => sum + Number(entry.product.price) * entry.quantity,
    0,
  );

  for (const cartCount of els.cartCounts) {
    cartCount.textContent = itemsCount;
  }
  els.cartTotal.textContent = formatPrice(total);
  els.emptyCart.hidden = entries.length !== 0;
  els.clearCartButton.disabled = entries.length === 0;
  els.checkoutButton.disabled = entries.length === 0;
  els.cartItems.innerHTML = "";

  for (const { product, quantity } of entries) {
    const itemTotal = Number(product.price) * quantity;
    const cartItem = document.createElement("article");
    cartItem.className = "cart-item";
    cartItem.innerHTML = `
      <div>
        <strong>${escapeHtml(product.name)}</strong>
        <small>${escapeHtml(getCategoryName(product.category_id))} · ${formatPrice(product.price)} за шт.</small>
      </div>
      <div class="quantity-control">
        <button type="button" data-action="decrease-cart" data-id="${product.id}">−</button>
        <input type="number" min="1" max="${product.quantity}" value="${quantity}" data-action="set-cart" data-id="${product.id}" />
        <button type="button" data-action="increase-cart" data-id="${product.id}">+</button>
      </div>
      <strong>${formatPrice(itemTotal)}</strong>
      <button class="remove-cart" type="button" data-action="remove-from-cart" data-id="${product.id}">Удалить</button>
    `;
    els.cartItems.append(cartItem);
  }
}

function syncCartUi() {
  saveCart();
  renderProducts();
  renderCart();
}

export function setCartQuantity(productId, quantity) {
  const product = state.products.find((item) => item.id === productId);
  if (!product) {
    return false;
  }

  const maxQuantity = Number(product.quantity);
  if (maxQuantity <= 0) {
    showToast("Товара нет в наличии.");
    return false;
  }

  const normalizedQuantity = Math.max(1, Math.min(Number(quantity), maxQuantity));
  if (!Number.isFinite(normalizedQuantity)) {
    return false;
  }

  state.cart[String(productId)] = Math.trunc(normalizedQuantity);
  syncCartUi();
  return true;
}

export function addToCart(productId) {
  const product = state.products.find((item) => item.id === productId);
  if (!product) {
    return;
  }
  const nextQuantity = getCartQuantity(productId) + 1;
  const changed = setCartQuantity(productId, nextQuantity);
  if (changed) {
    const message = nextQuantity > Number(product.quantity)
      ? `В корзине уже максимальное доступное количество: ${product.name}`
      : `Добавлено в корзину: ${product.name}`;
    showToast(message);
  }
}

export function removeFromCart(productId) {
  delete state.cart[String(productId)];
  syncCartUi();
}

export function clearCart() {
  state.cart = {};
  syncCartUi();
}

export function normalizeCart() {
  for (const [productId, quantity] of Object.entries(state.cart)) {
    const product = state.products.find((item) => item.id === Number(productId));
    if (!product || Number(product.quantity) <= 0) {
      delete state.cart[productId];
      continue;
    }
    state.cart[productId] = Math.min(quantity, Number(product.quantity));
  }
  saveCart();
}

export function handleCartInput(event) {
  const input = event.target.closest('[data-action="set-cart"]');
  if (!input) {
    return;
  }

  setCartQuantity(Number(input.dataset.id), Number(input.value));
}
