import * as React from "react"

import { CountUp } from "@/components/dashboard/charts"
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card"

// Stat tile: one headline number, an optional change badge beside it and a line of context under it.
export function Tile({ label, value, badge, hint, tone }: {
  label: string
  value: React.ReactNode
  badge?: React.ReactNode
  hint?: React.ReactNode
  tone?: "alert"
}) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <div className="flex items-center gap-2">
          <span className={`text-3xl font-semibold tracking-tight ${tone === "alert" ? "text-destructive" : ""}`}>{typeof value === "number" ? <CountUp value={value} /> : value}</span>
          {badge}
        </div>
      </CardHeader>
      {hint ? <CardContent className="text-xs text-muted-foreground">{hint}</CardContent> : null}
    </Card>
  )
}
