const apiBase = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

export function apiEnabled() {
  return Boolean(apiBase);
}

export function setApiToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) window.sessionStorage.setItem("kc-access-token", token);
  else {
    window.sessionStorage.removeItem("kc-access-token");
    window.sessionStorage.removeItem("kc-csrf-token");
  }
}

export function setApiSession(token: string, csrfToken: string) {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem("kc-access-token", token);
  window.sessionStorage.setItem("kc-csrf-token", csrfToken);
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!apiBase) throw new Error("API URL is not configured");
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const csrfToken = typeof window === "undefined" ? null : window.sessionStorage.getItem("kc-csrf-token");
  if (csrfToken) headers.set("X-CSRF-Token", csrfToken);
  const request = (accessToken: string | null) => {
    const requestHeaders = new Headers(headers);
    if (accessToken) requestHeaders.set("Authorization", `Bearer ${accessToken}`);
    else requestHeaders.delete("Authorization");
    return fetch(`${apiBase}${path}`, { ...init, headers: requestHeaders, credentials: "include", cache: "no-store" });
  };
  let token = typeof window === "undefined" ? null : window.sessionStorage.getItem("kc-access-token");
  let response = await request(token);
  if (response.status === 401 && token && path !== "/auth/refresh" && path !== "/auth/otp/verify") {
    const refreshed = await fetch(`${apiBase}/auth/refresh`, { method: "POST", credentials: "include", cache: "no-store" });
    if (refreshed.ok) {
      const session = await refreshed.json() as { access_token: string; csrf_token: string };
      token = session.access_token;
      setApiSession(token, session.csrf_token);
      response = await request(token);
    } else {
      setApiToken(null);
    }
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return data as T;
}
