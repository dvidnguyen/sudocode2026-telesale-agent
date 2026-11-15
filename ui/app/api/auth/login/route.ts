import { NextResponse } from "next/server"

import { setAuthCookies } from "@/lib/auth/cookies"
import { login } from "@/lib/auth/gateway"

// Browser → here → gateway /auth/login; tokens end up in httpOnly cookies, only the user goes back to the page.
export async function POST(request: Request) {
  const body = (await request.json().catch(() => null)) as { login?: string; password?: string } | null
  if (!body?.login || !body.password) {
    return NextResponse.json({ code: "invalid_value", message: "Thiếu tên đăng nhập hoặc mật khẩu" }, { status: 400 })
  }
  const result = await login(body.login, body.password, request.headers.get("user-agent"))
  if (!result.ok) return NextResponse.json(result.error, { status: result.status })
  const response = NextResponse.json({ user: result.data.user })
  setAuthCookies(response.cookies, result.data)
  return response
}
