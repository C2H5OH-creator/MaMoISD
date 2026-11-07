import { state } from "./state.js";

export function getAuthHeaders() {
  if (!state.auth?.accessToken) {
    return {};
  }
  return {
    Authorization: `Bearer ${state.auth.accessToken}`,
  };
}

export async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let detail = `HTTP ${response.status}: ${url}`;
    try {
      const payload = await response.json();
      detail = payload.detail ?? detail;
    } catch {
      // Response body is optional for error states.
    }
    const error = new Error(detail);
    error.status = response.status;
    throw error;
  }
  if (response.status === 204) {
    return null;
  }
  return response.json();
}

export async function requestJson(url, method, payload = null) {
  const options = {
    method,
    headers: {
      ...getAuthHeaders(),
    },
  };

  if (payload !== null) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(payload);
  }

  return fetchJson(url, options);
}

export async function submitJson(url, payload) {
  return fetchJson(url, {
    method: "POST",
    headers: {
      ...getAuthHeaders(),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}
