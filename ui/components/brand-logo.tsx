import Image from "next/image"

import { cn } from "@/lib/utils"

// Brand wordmark: black file in light theme, white file in dark theme. Height via className (default h-6).
export function BrandLogo({ className }: { className?: string }) {
  const size = cn("h-6 w-auto shrink-0", className)
  return (
    <>
      <Image src="/branding/logo-black.svg" alt="Alomi" width={142} height={42} priority unoptimized className={cn(size, "dark:hidden")} />
      <Image src="/branding/logo-white.svg" alt="Alomi" width={142} height={42} priority unoptimized className={cn(size, "hidden dark:block")} />
    </>
  )
}
