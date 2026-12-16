const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "eduquality_token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === "string" ? detail : `HTTP ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

// Called when the server says the token is no longer valid (expired / user disabled).
let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn) => (onUnauthorized = fn);

async function request(path, { method = "GET", body, auth = true } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = tokenStore.get();
  if (auth && token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && auth) onUnauthorized();
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(res.status, data.detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  health: () => request("/api/health", { auth: false }),
  universities: () => request("/api/v1/universities", { auth: false }),
  login: (email, password) =>
    request("/api/v1/auth/login", { method: "POST", body: { email, password }, auth: false }),
  me: () => request("/api/v1/auth/me"),
};

const crud = (path) => ({
  list: (params) =>
    request(`/api/v1/${path}${params ? `?${new URLSearchParams(params)}` : ""}`),
  create: (body) => request(`/api/v1/${path}`, { method: "POST", body }),
  update: (id, body) => request(`/api/v1/${path}/${id}`, { method: "PATCH", body }),
  remove: (id) => request(`/api/v1/${path}/${id}`, { method: "DELETE" }),
});

export const org = {
  faculties: crud("faculties"),
  departments: crud("departments"),
  programs: crud("programs"),
  years: crud("academic-years"),
  semesters: crud("semesters"),
};
