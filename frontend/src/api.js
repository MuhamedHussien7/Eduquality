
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

async function upload(path, file, fields = {}) {
  const form = new FormData();
  form.append("file", file);
  for (const [k, v] of Object.entries(fields)) if (v !== "" && v != null) form.append(k, v);
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { Authorization: `Bearer ${tokenStore.get()}` },
    body: form,
  });
  if (res.status === 401) onUnauthorized();
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(res.status, data.detail);
  }
  return res.json();
}

async function downloadFile(path, filename, method = "GET") {
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: { Authorization: `Bearer ${tokenStore.get()}` },
  });
  if (res.status === 401) onUnauthorized();
  if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => ({}))).detail);
  const url = URL.createObjectURL(await res.blob());
  const fromServer = /filename="?([^";]+)"?/.exec(res.headers.get("Content-Disposition") ?? "")?.[1];
  const a = document.createElement("a");
  a.href = url;
  a.download = fromServer ?? filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const importApi = {
  template: () => downloadFile("/api/v1/import/template", "eduquality_import_template.xlsx"),
  preview: (file) => upload("/api/v1/import/preview", file),
  commit: (file) => upload("/api/v1/import/commit", file),
};

export const resultsApi = {
  get: (id) => request(`/api/v1/surveys/${id}/results`),
  report: (id) => downloadFile(`/api/v1/surveys/${id}/report`, `survey_analysis_${id}.docx`, "POST"),
};

export const surveyApi = {
  templates: () => request("/api/v1/survey-templates"),
  courses: () => request("/api/v1/courses"),
  uploadSchedule: (file, fields) => upload("/api/v1/schedules", file, fields),
  schedule: (id) => request(`/api/v1/schedules/${id}`),
  fixEntry: (id, body) => request(`/api/v1/schedule-entries/${id}`, { method: "PATCH", body }),
  generate: (uploadId, body) => request(`/api/v1/schedules/${uploadId}/generate`, { method: "POST", body }),
  list: (params) => request(`/api/v1/surveys${params ? `?${new URLSearchParams(params)}` : ""}`),
  patch: (id, body) => request(`/api/v1/surveys/${id}`, { method: "PATCH", body }),
  remove: (id) => request(`/api/v1/surveys/${id}`, { method: "DELETE" }),
};

export const publicApi = {
  get: (token) => request(`/api/v1/public/surveys/${token}`, { auth: false }),
  submit: (token, body) =>
    request(`/api/v1/public/surveys/${token}/responses`, { method: "POST", body, auth: false }),
};

export const api = {
  health: () => request("/api/health", { auth: false }),
  universities: () => request("/api/v1/universities", { auth: false }),

  login: (email, password) =>
    request("/api/v1/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
    }),

  googleExchange: (code) =>
    request("/api/v1/auth/google/exchange", {
      method: "POST",
      body: { code },
      auth: false,
    }),

  me: () => request("/api/v1/auth/me"),

  managedUsers: () => request("/api/v1/users"),
  academicOptions: () => request("/api/v1/user-management/academic-options"),
  managedRoles: () => request("/api/v1/roles"),
  inviteUser: (body) => request("/api/v1/users", { method: "POST", body }),
  updateUser: (id, body) => request(`/api/v1/users/${id}`, { method: "PATCH", body }),
  setUserStatus: (id, is_active) => request(`/api/v1/users/${id}/status`, { method: "PATCH", body: { is_active } }),
  updateUserRole: (id, body) => request(`/api/v1/users/${id}/role`, { method: "PATCH", body }),
  resendInvitation: (id) => request(`/api/v1/users/${id}/invitations/resend`, { method: "POST" }),
  cancelInvitation: (userId, invitationId) => request(`/api/v1/users/${userId}/invitations/${invitationId}`, { method: "DELETE" }),
  acceptInvitation: (token, password) => request("/api/v1/users/invitations/accept", { method: "POST", body: { token, password }, auth: false }),
  qualityOfficers: () => request("/api/v1/user-management/quality-officers"),
  delegations: () => request("/api/v1/user-management/delegations"),
  grantDelegation: (user_role_id) => request("/api/v1/user-management/delegations", { method: "POST", body: { user_role_id } }),
  revokeDelegation: (id) => request(`/api/v1/user-management/delegations/${id}`, { method: "DELETE" }),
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

export const qualityApi = {
  frameworks: crud("quality/frameworks"),
  standards: crud("quality/standards"),
  criteria: crud("quality/criteria"),
  kpis: crud("quality/kpis"),
  criteriaImportTemplate: (standardId) =>
    downloadFile(`/api/v1/quality/criteria/import-template?standard_id=${standardId}`, "criteria_import_template.xlsx"),
  criteriaImportPreview: (standardId, file) =>
    upload("/api/v1/quality/criteria/import-preview", file, { standard_id: standardId }),
  criteriaImportCommit: (standardId, file) =>
    upload("/api/v1/quality/criteria/import-commit", file, { standard_id: standardId }),
  kpiImportTemplate: (standardId) =>
    downloadFile(`/api/v1/quality/kpis/import-template?standard_id=${standardId}`, "kpi_import_template.xlsx"),
  kpiImportPreview: (standardId, file) =>
    upload("/api/v1/quality/kpis/import-preview", file, { standard_id: standardId }),
  kpiImportCommit: (standardId, file) =>
    upload("/api/v1/quality/kpis/import-commit", file, { standard_id: standardId }),
};
