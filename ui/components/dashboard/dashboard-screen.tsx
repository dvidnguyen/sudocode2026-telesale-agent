"use client"

import { EvalTab } from "@/components/dashboard/eval-tab"
import { OpsTab } from "@/components/dashboard/ops-tab"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

// Dashboard (docs/specs/dashboard-page.md): live operations of the gateway, and the C.4 metrics of an eval run.
export function DashboardScreen() {
  return (
    <ScrollArea className="min-h-0 min-w-0 flex-1">
      <div className="flex flex-col gap-4 p-4">
        <div>
          <h1 className="text-xl font-semibold">Dashboard</h1>
          <p className="text-sm text-muted-foreground">Vận hành các cuộc gọi qua web UI, và chỉ số chất lượng C.4 so với baseline không bộ nhớ.</p>
        </div>
        <Tabs defaultValue="ops">
          <TabsList>
            <TabsTrigger value="ops">Vận hành</TabsTrigger>
            <TabsTrigger value="eval">Chất lượng (C.4)</TabsTrigger>
          </TabsList>
          <TabsContent value="ops">
            <OpsTab />
          </TabsContent>
          <TabsContent value="eval">
            <EvalTab />
          </TabsContent>
        </Tabs>
      </div>
    </ScrollArea>
  )
}
