"use client"

import { useRouter } from "next/navigation"
import { useTransition } from "react"
import Link from "next/link"
import { LogIn, LogOut } from "lucide-react"

import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Spinner } from "@/components/ui/spinner"
import type { SessionUser } from "@/lib/auth/token"

// "Nguyễn Văn An" → "VA": last two words, like the CLI avatars people are used to.
export function initials(name: string) {
  const words = name.trim().split(/\s+/).filter(Boolean)
  return (
    words
      .slice(-2)
      .map((w) => w[0]?.toUpperCase() ?? "")
      .join("") || "?"
  )
}

// Guest state (auth gate off or not logged in): neutral avatar, one item to go log in.
function GuestMenu() {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <Button
            variant="ghost"
            size="icon-sm"
            className="rounded-full"
            aria-label="Tài khoản"
          />
        }
      >
        <Avatar className="size-7">
          <AvatarFallback>?</AvatarFallback>
        </Avatar>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="font-normal text-muted-foreground">
            Chưa đăng nhập
          </DropdownMenuLabel>
          <DropdownMenuItem render={<Link href="/login" />}>
            <LogIn />
            Đăng nhập
          </DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export function UserMenu({ user }: { user: SessionUser | null }) {
  const router = useRouter()
  const [pending, startTransition] = useTransition()

  if (!user) return <GuestMenu />

  function logout() {
    startTransition(async () => {
      await fetch("/api/auth/logout", { method: "POST" })
      router.replace("/login")
      router.refresh()
    })
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <Button
            variant="ghost"
            size="icon-sm"
            className="rounded-full"
            aria-label="Tài khoản"
          />
        }
      >
        <Avatar className="size-7">
          <AvatarFallback>{initials(user.displayName)}</AvatarFallback>
        </Avatar>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="flex items-center gap-2.5 py-1.5 font-normal">
            <Avatar className="size-8">
              <AvatarFallback>{initials(user.displayName)}</AvatarFallback>
            </Avatar>
            <div className="flex min-w-0 flex-col">
              <span className="truncate font-medium text-foreground">
                {user.displayName}
              </span>
              <span className="truncate text-xs text-muted-foreground">
                {user.email}
              </span>
            </div>
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem onClick={logout} disabled={pending}>
            {pending ? <Spinner /> : <LogOut />}
            Đăng xuất
          </DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
