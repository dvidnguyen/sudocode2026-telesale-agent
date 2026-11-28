// Optimistic auth gate (Next 16 "proxy", formerly middleware): verifies the access cookie before a page renders.
// Expired access + valid refresh cookie → renews through the gateway and continues; otherwise → /login.
import { NextResponse, type NextRequest } from "next/server"

import { AUTH_REQUIRED } from "@/lib/auth/config"
import {
  ACCESS_COOKIE,
  REFRESH_COOKIE,
  clearAuthCookies,
  setAuthCookies,
} from "@/lib/auth/cookies"
import { refresh } from "@/lib/auth/gateway"
import { verifyAccessToken } from "@/lib/auth/token"

const LOGIN = "/login"
const HOME = "/conversations"

export async function proxy(request: NextRequest) {
  if (!AUTH_REQUIRED) return NextResponse.next()
  const { pathname, search } = request.nextUrl
  if (pathname === "/") return NextResponse.next() // public landing page
  const access = request.cookies.get(ACCESS_COOKIE)?.value
  const verified = await verifyAccessToken(access)

  if (pathname === LOGIN) {
    return verified.status === "ok"
      ? NextResponse.redirect(new URL(HOME, request.url))
      : NextResponse.next()
  }
  if (verified.status === "ok") return NextResponse.next()

  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value
  if (verified.status === "expired" && refreshToken) {
    const renewed = await refresh(refreshToken)
    if (renewed.ok) {
      // Downstream (server components) must see the new token, so rewrite the request's Cookie header too.
      const headers = new Headers(request.headers)
      headers.set(
        "cookie",
        `${ACCESS_COOKIE}=${renewed.data.access_token}; ${REFRESH_COOKIE}=${renewed.data.refresh_token}`,
      )
      const response = NextResponse.next({ request: { headers } })
      setAuthCookies(response.cookies, renewed.data)
      return response
    }
  }

  const login = new URL(LOGIN, request.url)
  login.searchParams.set("next", pathname + search)
  const response = NextResponse.redirect(login)
  clearAuthCookies(response.cookies)
  return response
}

export const config = {
  // Pages only: API routes, Next internals and static files are not gated here.
  matcher: ["/((?!api|_next|favicon.ico|.*\\.[a-z0-9]+$).*)"],
}
