import { cookies } from "next/headers"
import { NextResponse } from "next/server"

import { REFRESH_COOKIE, clearAuthCookies, setAuthCookies } from "@/lib/auth/cookies"
import { refresh } from "@/lib/auth/gateway"

// For client-side fetches that got 401 token_expired from /api/gw/*: renew, then the caller retries.
export async function POST() {
  const token = (await cookies()).get(REFRESH_COOKIE)?.value
  const result = token ? await refresh(token) : null
  if (!result || !result.ok) {
    const response = NextResponse.json(result ? result.error : { code: "unauthenticated", message: "Chưa đăng nhập" }, { status: 401 })
    clearAuthCookies(response.cookies)
    return response
  }
  const response = NextResponse.json({ user: result.data.user })
  setAuthCookies(response.cookies, result.data)
  return response
}
