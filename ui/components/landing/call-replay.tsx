"use client"

import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react"
import { BookOpen, BrainCircuit, CalendarClock, Database, PackageCheck, Play, RotateCcw, Send, ShieldAlert, UserRound } from "lucide-react"

import { DEMO_SCENARIOS } from "@/components/landing/demo-data"
import { cn } from "@/lib/utils"

// Replay of recorded test calls (scripts/landing_demo.py): the customer chat on the left, what the shop sees on the right.

type Fact = { key: string; value: string; op?: string }
type DemoTurn = {
  customer: string
  agent: string
  route: string
  docs: string[]
  tools: { name: string; args: Record<string, unknown> }[]
  guard: { kinds: string[]; action: string | null; removed: string }[]
  memory: Fact[]
  totalMs: number
}
type DemoCall = {
  title: string
  brief: { products: string[]; facts: Fact[]; blockers: string[]; mustNotAsk: string[] } | null
  turns: DemoTurn[]
  endMemory: Fact[]
}
export type DemoScenario = { id: string; label: string; calls: DemoCall[] }

const KEY_LABEL: Record<string, string> = {
  budget_vnd: "ngân sách",
  color: "màu",
  size: "size",
  variant_sku: "mẫu",
  product_advised: "sản phẩm đã tư vấn",
  price_quoted_vnd: "giá đã báo",
  decision_maker: "người quyết định",
  honorific: "xưng hô",
  objection: "băn khoăn",
  address: "địa chỉ",
  payment: "thanh toán",
  order_id: "mã đơn",
  has_children: "có con nhỏ",
  room_area_m2: "diện tích phòng",
  callback_at: "lịch gọi lại",
  blocker: "vướng mắc",
}
const ROUTE_LABEL: Record<string, string> = {
  chot_don: "chốt đơn",
  gia_ton_kho: "giá & tồn kho",
  hen_goi_lai: "hẹn gọi lại",
  don_cu: "đơn cũ",
  khac: "khác",
}
const TOOL_LABEL: Record<string, string> = {
  "pricing.get_quote": "Báo giá",
  "inventory.check": "Kiểm kho",
  "order.create": "Tạo đơn",
  "order.status": "Tra đơn",
  "order.update": "Sửa đơn",
  "catalog.search": "Tìm sản phẩm",
  "schedule.callback": "Đặt lịch gọi lại",
}
const GUARD_LABEL: Record<string, string> = {
  jev: "Jev: câu chưa có căn cứ (lời hứa không có tool nào ghi lại)",
  price: "Luật giá: nêu thông tin không có trong kết quả tool",
  unverified: "Chưa kiểm chứng bằng tool",
  reask: "Hỏi lại điều khách đã nói",
}

const label = (k: string) => KEY_LABEL[k] ?? k
const toolArg = (args: Record<string, unknown>) =>
  Object.entries(args)
    .filter(([k]) => !["customer_phone", "qty"].includes(k))
    .slice(0, 3)
    .map(([k, v]) => `${k}: ${String(v).replace(/^(\d{4}-\d\d-\d\d)T/, "$1 ")}`)
    .join(" · ")

type Ev = { kind: "call"; c: number } | { kind: "customer" | "agent"; c: number; t: number } | { kind: "end"; c: number }

function events(s: DemoScenario): Ev[] {
  return s.calls.flatMap((call, c) => [
    { kind: "call", c } as Ev,
    ...call.turns.flatMap((_, t) => [{ kind: "customer", c, t } as Ev, { kind: "agent", c, t } as Ev]),
    { kind: "end", c } as Ev,
  ])
}

const REDUCED = "(prefers-reduced-motion: reduce)"
const subscribeReduced = (on: () => void) => {
  const q = window.matchMedia(REDUCED)
  q.addEventListener("change", on)
  return () => q.removeEventListener("change", on)
}
const useReducedMotion = () => useSyncExternalStore(subscribeReduced, () => window.matchMedia(REDUCED).matches, () => false)

export function CallReplay({ className }: { className?: string }) {
  const [si, setSi] = useState(0)
  const [step, setStep] = useState(0) // events shown
  const [typed, setTyped] = useState(0) // characters of the last agent reply
  const reduced = useReducedMotion()
  const scenario = DEMO_SCENARIOS[si]
  const evs = useMemo(() => events(scenario), [scenario])
  const chatRef = useRef<HTMLDivElement>(null)
  const shopRef = useRef<HTMLDivElement>(null)

  const shown = reduced ? evs : evs.slice(0, step)
  const last = shown.at(-1)
  const typing = !reduced && last?.kind === "agent" && typed < scenario.calls[last.c].turns[last.t].agent.length
  const next = evs[shown.length]
  const done = shown.length >= evs.length

  // Advance: customer lines wait for the visitor or 1.6 s; agent replies type at ~70 chars/s.
  useEffect(() => {
    if (reduced || done || typing) return
    const wait = step === 0 ? 900 : next?.kind === "customer" ? 1600 : next?.kind === "agent" ? 700 : 500
    const id = window.setTimeout(() => {
      setStep((n) => n + 1)
      setTyped(0)
    }, wait)
    return () => window.clearTimeout(id)
  }, [reduced, done, typing, step, next])

  useEffect(() => {
    if (!typing) return
    const id = window.setInterval(() => setTyped((n) => n + 3), 40)
    return () => window.clearInterval(id)
  }, [typing])

  useEffect(() => {
    for (const el of [chatRef.current, shopRef.current]) if (el) el.scrollTo({ top: el.scrollHeight, behavior: reduced ? "auto" : "smooth" })
  }, [shown.length, typed, reduced])

  const pick = (n: number) => {
    setSi(n)
    setStep(0)
    setTyped(0)
  }
  const send = () => {
    setStep((n) => n + 1)
    setTyped(0)
  }

  return (
    <div className={cn("ld-replay liquid-glass flex flex-col overflow-hidden rounded-[28px]", className)}>
      <div className="flex flex-wrap items-center gap-1.5 px-4 pt-4" role="tablist" aria-label="Chọn kịch bản">
        {DEMO_SCENARIOS.map((s, n) => (
          <button
            key={s.id}
            role="tab"
            aria-selected={n === si}
            onClick={() => pick(n)}
            className={cn(
              "rounded-full px-3 py-1.5 text-[12.5px] font-medium transition-colors",
              n === si ? "bg-foreground text-background" : "bg-foreground/6 text-muted-foreground hover:bg-foreground/10",
            )}
          >
            {s.label}
          </button>
        ))}
      </div>
      <p className="px-4 pt-2 text-[11px] text-muted-foreground">
        Phát lại cuộc gọi thử nghiệm {scenario.id} (bộ test private_v2, khách giả lập). Không sửa câu nào.
      </p>

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 p-3 md:grid-cols-[1fr_1.05fr]">
        {/* Customer side */}
        <section aria-label="Khách nhắn" className="flex min-h-0 flex-col rounded-[20px] bg-background/70">
          <header className="flex items-center gap-2 border-b border-foreground/6 px-3.5 py-2.5 text-[12px] font-semibold">
            <UserRound className="size-3.5" aria-hidden /> Khách
            <span className="ml-auto font-normal text-muted-foreground">Alomi trả lời</span>
          </header>
          <div ref={chatRef} className="ld-replay-scroll flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto px-3 py-3" aria-live="polite">
            {shown.map((e, n) => {
              if (e.kind === "call")
                return (
                  <p key={n} className="self-center rounded-full bg-foreground/6 px-2.5 py-0.5 text-[10.5px] text-muted-foreground">
                    {scenario.calls[e.c].title}
                  </p>
                )
              if (e.kind === "end") return null
              const turn = scenario.calls[e.c].turns[e.t]
              if (e.kind === "customer")
                return (
                  <p key={n} className="ld-bubble max-w-[88%] self-start rounded-2xl rounded-bl-md bg-foreground/7 px-3 py-2 text-[13px] leading-snug">
                    {turn.customer}
                  </p>
                )
              const isLast = n === shown.length - 1
              const text = isLast && !reduced ? turn.agent.slice(0, typed) : turn.agent
              return (
                <p key={n} className="ld-bubble max-w-[88%] self-end whitespace-pre-line rounded-2xl rounded-br-md bg-(--link) px-3 py-2 text-[13px] leading-snug text-white">
                  {text}
                  {isLast && typing ? <span className="ml-0.5 inline-block h-3 w-px animate-pulse bg-white align-middle" /> : null}
                </p>
              )
            })}
          </div>
          <div className="border-t border-foreground/6 p-2">
            {done ? (
              <div className="flex gap-2">
                <button onClick={() => pick(si)} className="flex items-center gap-1.5 rounded-full bg-foreground/6 px-3 py-2 text-[12.5px] font-medium hover:bg-foreground/10">
                  <RotateCcw className="size-3.5" aria-hidden /> Phát lại
                </button>
                <button
                  onClick={() => pick((si + 1) % DEMO_SCENARIOS.length)}
                  className="flex items-center gap-1.5 rounded-full bg-foreground px-3 py-2 text-[12.5px] font-medium text-background"
                >
                  <Play className="size-3.5" aria-hidden /> {DEMO_SCENARIOS[(si + 1) % DEMO_SCENARIOS.length].label}
                </button>
              </div>
            ) : next?.kind === "customer" && !typing ? (
              <button onClick={send} className="flex w-full items-center gap-2 rounded-full bg-foreground/6 px-3 py-2 text-left text-[12.5px] hover:bg-foreground/10">
                <span className="line-clamp-1 flex-1 text-muted-foreground">{scenario.calls[next.c].turns[next.t].customer}</span>
                <Send className="size-3.5 shrink-0" aria-label="Gửi" />
              </button>
            ) : (
              <p className="px-3 py-2 text-[12.5px] text-muted-foreground">{typing ? "Alomi đang trả lời…" : "…"}</p>
            )}
          </div>
        </section>

        {/* Shop side */}
        <section aria-label="Shop thấy gì" className="flex min-h-0 flex-col rounded-[20px] bg-background/45">
          <header className="flex items-center gap-2 border-b border-foreground/6 px-3.5 py-2.5 text-[12px] font-semibold">
            <BrainCircuit className="size-3.5" aria-hidden /> Màn hình của shop
            <span className="ml-auto font-normal text-muted-foreground">sale chỉ cần đọc</span>
          </header>
          <div ref={shopRef} className="ld-replay-scroll flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto px-3 py-3 text-[12px]">
            {shown.map((e, n) => {
              const call = scenario.calls[e.c]
              if (e.kind === "call") return <BriefCard key={n} call={call} />
              if (e.kind === "end") return call.endMemory.length ? <MemoryCard key={n} title="Kết thúc cuộc: ghi vào bộ nhớ" facts={call.endMemory} /> : null
              if (e.kind === "customer") return null
              return <TurnCards key={n} turn={call.turns[e.t]} />
            })}
          </div>
        </section>
      </div>
    </div>
  )
}

function Card({ icon: Icon, title, tone, children }: { icon: typeof Database; title: string; tone?: "warn" | "ok"; children?: React.ReactNode }) {
  return (
    <div className={cn("ld-bubble rounded-2xl bg-background/80 px-3 py-2.5 shadow-[0_1px_0_rgb(0_0_0/0.03)]", tone === "warn" && "ring-1 ring-(--warning)/45")}>
      <p className={cn("flex items-center gap-1.5 font-semibold", tone === "warn" && "text-(--warning)", tone === "ok" && "text-(--success)")}>
        <Icon className="size-3.5 shrink-0" aria-hidden /> {title}
      </p>
      {children ? <div className="mt-1.5 flex flex-col gap-1.5 text-muted-foreground">{children}</div> : null}
    </div>
  )
}

const Chips = ({ items }: { items: string[] }) => (
  <div className="flex flex-wrap gap-1">
    {items.map((x) => (
      <span key={x} className="rounded-full bg-foreground/6 px-2 py-0.5 text-[11px] text-foreground/80">
        {x}
      </span>
    ))}
  </div>
)

function BriefCard({ call }: { call: DemoCall }) {
  const b = call.brief
  if (!b) return <Card icon={UserRound} title="Khách mới: chưa có Call Brief" />
  return (
    <Card icon={BrainCircuit} title="Call Brief nạp lúc bắt máy" tone="ok">
      {b.products.length ? <p className="text-foreground">{b.products.join(", ")}</p> : null}
      {b.facts.length ? <p>{b.facts.map((f) => `${label(f.key)}: ${f.value}`).join(" · ")}</p> : null}
      {b.blockers.map((x) => (
        <p key={x}>Vướng lần trước: “{x}”</p>
      ))}
      {b.mustNotAsk.length ? (
        <div>
          <p className="mb-1">Không hỏi lại:</p>
          <Chips items={[...new Set(b.mustNotAsk.map(label))]} />
        </div>
      ) : null}
    </Card>
  )
}

function MemoryCard({ title, facts }: { title: string; facts: Fact[] }) {
  const set = facts.filter((f) => f.op !== "delete")
  const gone = facts.filter((f) => f.op === "delete")
  return (
    <Card icon={Database} title={title}>
      {set.length ? <Chips items={set.map((f) => `${label(f.key)}: ${f.value}`)} /> : null}
      {gone.map((f) => (
        <p key={f.key}>
          Đã gỡ {label(f.key)} cũ: <span className="line-through">“{f.value}”</span>
        </p>
      ))}
    </Card>
  )
}

function TurnCards({ turn }: { turn: DemoTurn }) {
  const order = turn.tools.find((t) => t.name === "order.create")
  const callback = turn.tools.find((t) => t.name === "schedule.callback")
  return (
    <>
      {turn.tools.length ? (
        <Card icon={PackageCheck} title={`Tra cứu qua MCP · route ${ROUTE_LABEL[turn.route] ?? turn.route}`}>
          {turn.tools.map((t, n) => (
            <p key={n}>
              <b className="font-medium text-foreground">{TOOL_LABEL[t.name] ?? t.name}</b> {toolArg(t.args)}
            </p>
          ))}
        </Card>
      ) : null}
      {turn.docs.length ? (
        <Card icon={BookOpen} title="Chính sách đưa vào prompt (RAG)">
          <Chips items={turn.docs} />
        </Card>
      ) : null}
      {turn.guard.map((g, n) => (
        <Card key={n} icon={ShieldAlert} title={g.action === "fallback" ? "Viết lại vẫn chưa đạt → câu an toàn" : "Guard chặn bản nháp, viết lại"} tone="warn">
          <p>{g.kinds.map((k) => GUARD_LABEL[k] ?? k).join(", ")}</p>
          {g.removed ? <p className="line-through decoration-(--warning)/60">“{g.removed}”</p> : null}
        </Card>
      ))}
      {order ? <Card icon={PackageCheck} title="Đơn đã tạo, nhân viên không phải nhập tay" tone="ok" /> : null}
      {callback ? (
        <Card icon={CalendarClock} title="Lịch gọi lại đã vào hệ thống" tone="ok">
          <p>{String(callback.args.callback_at ?? "").replace("T", " ")}</p>
        </Card>
      ) : null}
      {turn.memory.length ? <MemoryCard title="Ghi nhớ trong lượt" facts={turn.memory} /> : null}
      <p className="px-1 text-[10.5px] text-muted-foreground">Trả lời xong sau {(turn.totalMs / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} s</p>
    </>
  )
}
