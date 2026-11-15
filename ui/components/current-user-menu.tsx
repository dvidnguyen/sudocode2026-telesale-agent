import { getCurrentUser } from "@/lib/auth/session"
import { UserMenu } from "@/components/user-menu"

// Server half: reads the session cookie, so it is rendered inside <Suspense> in the header.
export async function CurrentUserMenu() {
  const user = await getCurrentUser()
  return <UserMenu user={user} />
}
