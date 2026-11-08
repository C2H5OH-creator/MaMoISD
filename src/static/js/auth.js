import { resetCategoryForm, resetProductForm } from "./admin.js";
import { fetchJson } from "./api.js";
import { renderCategories, renderProducts } from "./catalog.js";
import { els, isAdmin, saveAuth, state } from "./state.js";
import { setAdminMessage } from "./utils.js";

export function renderAuthState() {
  document.dispatchEvent(new Event("auth-state-changed"));
  const adminMode = isAdmin();
  els.adminForms.hidden = !adminMode;
  els.loginForm.hidden = Boolean(state.auth);
  els.logoutButton.hidden = !state.auth;

  if (!state.auth) {
    els.authStatus.textContent = "Вы работаете в режиме просмотра.";
  } else if (adminMode) {
    els.authStatus.textContent = `Вход выполнен: ${state.auth.username}, роль администратора.`;
  } else {
    els.authStatus.textContent = `Вход выполнен: ${state.auth.username}, режим просмотра.`;
  }

  if (!adminMode) {
    resetCategoryForm();
    resetProductForm();
  }
}

export async function handleLoginSubmit(event) {
  event.preventDefault();
  const formData = new FormData(els.loginForm);
  const payload = {
    username: String(formData.get("username")).trim(),
    password: String(formData.get("password")),
  };

  try {
    const response = await fetchJson("/auth/login", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });
    state.auth = {
      accessToken: response.access_token,
      username: response.username,
      role: response.role,
      expiresAt: Date.now() + Number(response.expires_in) * 1000,
    };
    saveAuth(state.auth);
    els.loginForm.reset();
    renderAuthState();
    renderCategories();
    renderProducts();
    setAdminMessage(
      isAdmin()
        ? "Вход выполнен. Доступно редактирование данных."
        : "Вход выполнен. Доступен режим просмотра.",
    );
  } catch (error) {
    setAdminMessage(`Ошибка входа: ${error.message}`, true);
  }
}

export function handleLogout() {
  state.auth = null;
  saveAuth(null);
  renderAuthState();
  renderCategories();
  renderProducts();
  setAdminMessage("Вы вышли из режима администратора.");
}
