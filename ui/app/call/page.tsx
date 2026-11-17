import { VoiceCallScreen } from "@/components/voice/voice-call-screen"

export const metadata = { title: "Gọi tổng đài · Telesale Agent" }

// Customer-side page (outside the staff sidebar group): call the hotline by voice or chat with the same agent.
export default function CallPage() {
  return <VoiceCallScreen />
}
