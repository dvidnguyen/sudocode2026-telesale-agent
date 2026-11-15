"use client"

import { useRouter } from "next/navigation"
import { useState, useTransition } from "react"

import { Button } from "@/components/ui/button"
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"

const MESSAGES: Record<string, string> = {
  invalid_credentials: "Sai tên đăng nhập hoặc mật khẩu.",
  user_disabled: "Tài khoản đã bị khoá. Liên hệ supervisor.",
  gateway_down: "Không kết nối được máy chủ. Thử lại sau.",
}

export function LoginForm({ next }: { next: string }) {
  const router = useRouter()
  const [pending, startTransition] = useTransition()
  const [error, setError] = useState<string | null>(null)

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setError(null)
    startTransition(async () => {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ login: form.get("login"), password: form.get("password") }),
      })
      if (!res.ok) {
        const body = (await res.json().catch(() => ({}))) as { code?: string; message?: string }
        setError((body.code && MESSAGES[body.code]) ?? body.message ?? "Đăng nhập thất bại.")
        return
      }
      router.replace(next)
      router.refresh()
    })
  }

  return (
    <form onSubmit={onSubmit} noValidate>
      <FieldGroup>
        <Field>
          <FieldLabel htmlFor="login">Tên đăng nhập hoặc email</FieldLabel>
          <Input id="login" name="login" autoComplete="username" autoFocus required />
        </Field>
        <Field data-invalid={error ? true : undefined}>
          <FieldLabel htmlFor="password">Mật khẩu</FieldLabel>
          <Input id="password" name="password" type="password" autoComplete="current-password" required aria-invalid={error ? true : undefined} />
          {error ? <FieldError>{error}</FieldError> : null}
        </Field>
        <Button type="submit" disabled={pending} className="w-full">
          {pending ? <Spinner data-icon="inline-start" /> : null}
          Đăng nhập
        </Button>
      </FieldGroup>
    </form>
  )
}
