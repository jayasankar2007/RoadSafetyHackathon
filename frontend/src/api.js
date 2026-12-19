import axios from "axios";

export const API_URL =
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api/v1";

export const api = axios.create({ baseURL: API_URL, timeout: 15000 });

let token = null;
let onUnauthorized = () => {};

export function setToken(value) {
  token = value;
}

export function setUnauthorizedHandler(handler) {
  onUnauthorized = handler;
}

api.interceptors.request.use((config) => {
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && token) onUnauthorized();
    return Promise.reject(error);
  },
);

/** Turn any API error into one readable sentence. */
export function errorText(error) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => `${(d.loc || []).slice(-1)[0] || "field"}: ${d.msg}`)
      .join("; ");
  }
  if (error?.code === "ERR_NETWORK") {
    return "Cannot reach the server. Check the connection and try again.";
  }
  return error?.message || "Something went wrong.";
}

export const caseToken = (id) => `RR-${String(id).slice(0, 8).toUpperCase()}`;
