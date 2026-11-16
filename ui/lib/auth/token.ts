// Verify the gateway's access JWT (HS256, shared AUTH_JWT_SECRET). Runs in proxy.ts and server components.
import { jwtVerify, errors } from "jose"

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
  if (!value || value.length < 32) throw new Error("AUTH_JWT_SECRET missing in ui/.env.local (32+ chars)")
  return new TextEncoder().encode(value)
}

export async function verifyAccessToken(token: string | undefined): Promise<VerifyResult> {
  if (!token) return { status: "invalid" }
  try {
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
