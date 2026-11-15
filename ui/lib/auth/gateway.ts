// Server-side calls to the gateway's /auth/* endpoints (route handlers and proxy.ts). Never imported by the browser.
import type { GatewayTokens } from "@/lib/auth/cookies"

export type GatewayUser = {
  id: string
  username: string
  email: string
  display_name: string
  role: "staff" | "supervisor"
  status: "active" | "disabled"
  phone: string | null
  avatar: string | null
}

export type GatewayError = { code: string; message: string }

export type AuthResponse = GatewayTokens & { user: GatewayUser }

export function apiUrl() {
  return process.env.API_URL ?? "http://localhost:8000"
}

async function post<T>(path: string, body: unknown, headers: HeadersInit = {}): Promise<{ ok: true; data: T } | { ok: false; status: number; error: GatewayError }> {
  let res: Response
  try {
    res = await fetch(`${apiUrl()}${path}`, {
      method: "POST",
      headers: { "content-type": "application/json", ...headers },
      body: JSON.stringify(body),
      cache: "no-store",
    })
  } catch {
    return { ok: false, status: 503, error: { code: "gateway_down", message: "Không kết nối được gateway" } }
  }
  const json = (await res.json().catch(() => null)) as { detail?: GatewayError | string } | T | null
  if (res.ok) return { ok: true, data: json as T }
  const detail = json && typeof json === "object" && "detail" in json ? json.detail : undefined
  const error: GatewayError =
    detail && typeof detail === "object" ? detail : { code: "error", message: typeof detail === "string" ? detail : res.statusText }
  return { ok: false, status: res.status, error }
}

export function login(login: string, password: string, userAgent: string | null) {
  return post<AuthResponse>("/auth/login", { login, password }, userAgent ? { "user-agent": userAgent } : {})
}

export function refresh(refreshToken: string) {
  return post<AuthResponse>("/auth/refresh", { refresh_token: refreshToken })
}

export function logout(accessToken: string | undefined, refreshToken: string | undefined) {
  return post<{ revoked: boolean }>(
    "/auth/logout",
    { refresh_token: refreshToken ?? null },
    accessToken ? { authorization: `Bearer ${accessToken}` } : {},
  )
}
