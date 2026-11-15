import { Suspense } from "react"

import { ConversationsScreen } from "@/components/conversations/conversations-screen"
import { getCurrentUser } from "@/lib/auth/session"

// The staff member is read from the cookie (DAL), so the screen sits in a Suspense boundary (cacheComponents).
async function Screen() {
  const user = await getCurrentUser()
  return <ConversationsScreen user={user ? { name: user.displayName } : null} />
}

export default function Page() {
  return (
    <Suspense fallback={null}>
      <Screen />
    </Suspense>
  )
}
