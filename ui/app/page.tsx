import "./landing.css"
import { LandingPage } from "@/components/landing/landing-page"

export const metadata = { title: "Alomi · Agent telesale nhớ từng khách hàng" }

// Public landing page (outside the staff sidebar group, not gated in proxy.ts).
export default function Home() {
  return <LandingPage />
}
