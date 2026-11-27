import { Suspense } from "react"

import { BrandLogo } from "@/components/brand-logo"
import { LoginForm } from "@/components/login-form"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

export const metadata = { title: "Đăng nhập · Alomi" }

// Only same-site paths are allowed as the post-login destination.
function safeNext(value: string | undefined) {
  return value && value.startsWith("/") && !value.startsWith("//")
    ? value
    : "/conversations"
}

// searchParams is request data: read it behind Suspense so the rest of the page prerenders (cacheComponents).
async function FormWithNext({
  searchParams,
}: {
  searchParams: PageProps<"/login">["searchParams"]
}) {
  const { next } = await searchParams
  return (
    <LoginForm next={safeNext(typeof next === "string" ? next : undefined)} />
  )
}

export default function LoginPage({ searchParams }: PageProps<"/login">) {
  return (
    <main className="flex min-h-svh items-center justify-center bg-sidebar p-4">
      <div className="flex w-full max-w-sm flex-col gap-6">
        <div className="flex justify-center">
          <BrandLogo className="h-8" />
        </div>
        <Card>
          <CardHeader>
            <CardTitle>Đăng nhập</CardTitle>
            <CardDescription>
              Tài khoản do supervisor cấp, chưa có thì hỏi người quản lý.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Suspense fallback={<LoginForm next="/conversations" />}>
              <FormWithNext searchParams={searchParams} />
            </Suspense>
          </CardContent>
        </Card>
      </div>
    </main>
  )
}
