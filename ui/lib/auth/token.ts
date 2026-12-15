// Verify the gateway's access JWT (HS256, shared AUTH_JWT_SECRET). Runs in proxy.ts and server components.
import { jwtVerify, errors } from "jose"
import { apiUrl } from "@/lib/auth/gateway"

export type SessionUser = {
  id: string
  sessionId: string
  username: string
  email: string
  displayName: string
  role: "staff" | "supervisor"
}

export type VerifyResult =
  | { status: "ok"; user: SessionUser }
  | { status: "expired" }
  | { status: "invalid" }

function secret() {
  const value = process.env.AUTH_JWT_SECRET
  if (!value || value.length < 32) throw new Error("AUTH_JWT_SECRET missing in the root .env (32+ chars)")
  return new TextEncoder().encode(value)
}

export async function verifyAccessToken(token: string | undefined): Promise<VerifyResult> {
  if (!token) return { status: "invalid" }
  try {
    if (process.env.AUTH_VERIFY_VIA_API === "true") {
      const response = await fetch(`${apiUrl()}/auth/session`, {
        headers: { authorization: `Bearer ${token}` },
        cache: "no-store",
        redirect: "error",
      })
      const body = await response.json()
      if (response.ok) return { status: "ok", user: body as SessionUser }
      return { status: body.detail?.code === "token_expired" ? "expired" : "invalid" }
    }
    const { payload } = await jwtVerify(token, secret(), { algorithms: ["HS256"] })
    return {
      status: "ok",
      user: {
        id: String(payload.sub),
        sessionId: String(payload.sid),
        username: String(payload.username),
        email: String(payload.email),
        displayName: String(payload.name),
        role: payload.role === "supervisor" ? "supervisor" : "staff",
      },
    }
  } catch (error) {
    return { status: error instanceof errors.JWTExpired ? "expired" : "invalid" }
  }
}
