// Auth cookies set by the Next.js route handlers / proxy, read by proxy.ts and the gateway (via rewrite).
// Both are httpOnly; the refresh cookie lives as long as the session so an expired access token can be renewed.

export const ACCESS_COOKIE = "access"
export const REFRESH_COOKIE = "refresh"

export type GatewayTokens = {
  session_id: string
  access_token: string
  access_exp_at: string
  refresh_token: string
  refresh_exp_at: string
}

type CookieJar = {
  set: (name: string, value: string, options: CookieOptions) => unknown
}

type CookieOptions = {
  httpOnly: boolean
  sameSite: "lax"
  secure: boolean
  path: string
  expires: Date
}

function base(expires: Date): CookieOptions {
  return {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    expires,
  }
}

export function setAuthCookies(jar: CookieJar, tokens: GatewayTokens) {
  const refreshExp = new Date(tokens.refresh_exp_at)
  // Access cookie outlives the token on purpose: proxy.ts sees "expired" (and refreshes) instead of "missing".
  jar.set(ACCESS_COOKIE, tokens.access_token, base(refreshExp))
  jar.set(REFRESH_COOKIE, tokens.refresh_token, base(refreshExp))
}

export function clearAuthCookies(jar: CookieJar) {
  const gone = new Date(0)
  jar.set(ACCESS_COOKIE, "", base(gone))
  jar.set(REFRESH_COOKIE, "", base(gone))
}
