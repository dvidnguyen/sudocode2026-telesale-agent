import { cookies } from "next/headers"
import { NextResponse } from "next/server"

import { ACCESS_COOKIE, REFRESH_COOKIE, clearAuthCookies } from "@/lib/auth/cookies"
import { logout } from "@/lib/auth/gateway"

// Revokes the session at the gateway, then drops both cookies. Always succeeds from the browser's point of view.
export async function POST() {
  const jar = await cookies()
  await logout(jar.get(ACCESS_COOKIE)?.value, jar.get(REFRESH_COOKIE)?.value)
  const response = NextResponse.json({ ok: true })
  clearAuthCookies(response.cookies)
  return response
}
