import { Suspense } from "react"

import { CustomersScreen } from "@/components/customers/customers-screen"

export default function Page() {
  return (
    <Suspense>
      <CustomersScreen />
    </Suspense>
  )
}
