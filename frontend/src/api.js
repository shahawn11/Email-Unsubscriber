const BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

async function req(path, opts = {}) {
  const res = await fetch(BASE + path, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail || detail;
    } catch {
      /* ignore */
    }
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

export const loginUrl = BASE + "/auth/google/login";
export const loginUrlMicrosoft = BASE + "/auth/microsoft/login";

export const api = {
  me: () => req("/api/me"),
  subscriptions: (refresh = false) => req(`/api/subscriptions${refresh ? "?refresh=true" : ""}`),
  unsubscribe: (senders, deletePast) =>
    req("/api/unsubscribe", {
      method: "POST",
      body: JSON.stringify({ senders, delete_past: deletePast }),
    }),
  deletePast: (senders) =>
    req("/api/delete", { method: "POST", body: JSON.stringify({ senders }) }),
  logout: () => req("/auth/logout", { method: "POST" }),
};
