import "server-only"

import { cookies } from "next/headers"
import { redirect } from "next/navigation"

import { AUTH_REQUIRED } from "@/lib/auth/config"
import { ACCESS_COOKIE } from "@/lib/auth/cookies"
import { verifyAccessToken, type SessionUser } from "@/lib/auth/token"

// Data Access Layer: the one place server components read who is logged in.
// Reads cookies(), so callers must sit inside a <Suspense> boundary (cacheComponents).
// With AUTH_REQUIRED off it returns null (guest) instead of redirecting.
export async function getCurrentUser(): Promise<SessionUser | null> {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value
  const result = await verifyAccessToken(token)
  if (result.status === "ok") return result.user
  if (AUTH_REQUIRED) redirect("/login")
  return null
}
