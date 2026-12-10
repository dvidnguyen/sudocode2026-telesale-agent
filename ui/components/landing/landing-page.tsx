import { Source_Serif_4 } from "next/font/google"
import Link from "next/link"
import { ArrowRight, BookOpenCheck, BrainCircuit, Mic, RefreshCcw, ShieldCheck, Sparkles } from "lucide-react"

import { CallReplay } from "@/components/landing/call-replay"
import { ImpactCalculator } from "@/components/landing/impact-calculator"
import { LandingMotion } from "@/components/landing/landing-motion"
import { Letters } from "@/components/landing/letters"
import { CountOnView, RevealRoot } from "@/components/landing/reveal"
import { ThemeToggle } from "@/components/theme-toggle"

const serif = Source_Serif_4({ subsets: ["latin", "vietnamese"], style: ["italic"], weight: ["500"], variable: "--font-serif" })

// Every number below comes from docs/eval/bao-cao-danh-gia.md (private_v2, 40 scenarios, memory vs no memory).
const METRICS = [
  { v: "34/40", l: "hành trình có lên đơn, không nhớ: 27/40" },
  { v: "89/93", l: "cuộc agent tự xử lý, không cần chuyển người" },
  { v: "38", l: "lịch gọi lại tự ghi vào hệ thống" },
  { v: "13 USD", l: "chi phí LLM cho 1.000 cuộc" },
  { v: "97,5%", l: "hoàn thành nhiệm vụ" },
  { v: "2,7%", l: "hỏi lại điều khách đã nói" },
  { v: "1,2%", l: "bịa giá / khuyến mãi" },
  { v: "53 ms", l: "nạp Call Brief, p95" },
]

// Hero row: four of the numbers above.
const HERO_METRICS = [METRICS[0], METRICS[1], METRICS[4], METRICS[6]]

// Business view of the same run (trace.jsonl vs trace_baseline.jsonl, eval/runs/2026-11-28-private-v2-final, cost.md).
type Viz = { kind: "bars"; base: number; ours: number; max: number; unit: string } | { kind: "dots"; of: number; hit: number; tone: "good" | "staff" }
const IMPACT: { who: string; value: number; decimals?: number; suffix: string; label: string; note: string; viz: Viz }[] = [
  {
    who: "Đơn hàng",
    value: 34,
    suffix: "/40",
    label: "hành trình khách có lên đơn",
    note: "Bản không nhớ: 27/40. Thêm 7 hành trình ra đơn trên cùng bộ kịch bản.",
    viz: { kind: "bars", base: 27, ours: 34, max: 40, unit: "" },
  },
  {
    who: "Nhân viên",
    value: 89,
    suffix: "/93",
    label: "cuộc agent tự xử lý trọn",
    note: "Chỉ 4 cuộc chuyển cho nhân viên, không lần nào chuyển thừa.",
    viz: { kind: "dots", of: 93, hit: 4, tone: "staff" },
  },
  {
    who: "Cơ hội",
    value: 38,
    suffix: "",
    label: "lịch gọi lại agent tự ghi",
    note: "Khách hẹn là có lịch trong trang Lịch gọi lại, nhân viên không phải ghi tay.",
    viz: { kind: "dots", of: 93, hit: 38, tone: "good" },
  },
  {
    who: "Chi phí",
    value: 13,
    suffix: " USD",
    label: "chi phí LLM cho 1.000 cuộc",
    note: "Thêm bộ nhớ chỉ tăng khoảng 1% (12,89 → 13,05 USD).",
    viz: { kind: "bars", base: 12.89, ours: 13.05, max: 14, unit: "" },
  },
]

const HEADLINE = [
  { value: 97.5, decimals: 1, suffix: "%", label: "hoàn thành nhiệm vụ (TSR)", tag: "Chốt đúng việc khách cần", note: "Không nhớ: 70,0%" },
  { value: 72.7, decimals: 1, suffix: "%", label: "giảm hỏi lại điều khách đã nói", tag: "Không bắt khách nhắc lại", note: "9,9% → 2,7%" },
  { value: 1.2, decimals: 1, suffix: "%", label: "câu bịa giá / khuyến mãi", tag: "Giá nào cũng có nguồn", note: "Mục tiêu ≤ 5%" },
  { value: 53, decimals: 0, suffix: " ms", label: "nạp Call Brief khách cũ, p95", tag: "Nhớ ra khách ngay khi máy đổ chuông", note: "Mục tiêu ≤ 5 s" },
]

const COMPARE = [
  { label: "Hoàn thành nhiệm vụ", base: 70.0, ours: 97.5, better: "up" },
  { label: "Dùng lại thông tin phiên trước", base: 2.0, ours: 66.7, better: "up" },
  { label: "Hỏi lại điều khách đã nói", base: 9.9, ours: 2.7, better: "down" },
  { label: "Bịa giá / khuyến mãi", base: 4.2, ours: 1.2, better: "down" },
] as const

const TICKER = ["Call Brief", "Bộ nhớ dài hạn", "RAG chính sách", "Kiểm duyệt Jev", "Gọi thoại tiếng Việt", "Copilot", "Zalo · Facebook"]
const STACK = ["Postgres 17", "Qdrant", "BM25 + ColBERT", "Whisper large-v3-turbo", "MCP servers", "Jev guard", "FastAPI", "Next.js", "ZeroTTS"]

const FEATURES = [
  {
    icon: BrainCircuit,
    title: "Bộ nhớ dài hạn",
    body: "Mỗi cuộc gọi kết thúc, agent ghi lại sở thích, đơn hàng, việc còn dở. Lần sau khách gọi, Call Brief đã sẵn: chào đúng tên, nhắc đúng đơn, không hỏi lại size.",
  },
  {
    icon: BookOpenCheck,
    title: "Trả lời có nguồn",
    body: "Giá, khuyến mãi, chính sách đổi trả đều tra từ catalog và tài liệu của shop bằng BM25 + ColBERT, có kiểm hiệu lực. Không có trong tài liệu thì nói không có.",
  },
  {
    icon: ShieldCheck,
    title: "Kiểm duyệt trước khi nói",
    body: "Mỗi câu trả lời qua lớp guard và bộ kiểm duyệt Jev: chặn lời hứa không có công cụ ghi, chặn con số không khớp dữ liệu, giữ đúng luật an toàn.",
  },
  {
    icon: Mic,
    title: "Gọi thoại tiếng Việt",
    body: "Nhận giọng Whisper chạy ngay trên máy, câu đệm tự nhiên trong lúc tra cứu, giọng đọc theo miền. Cùng một agent cho gọi điện, Zalo và Facebook.",
  },
  {
    icon: RefreshCcw,
    title: "Học từ lỗi",
    body: "Câu agent không trả lời được được gom lại, nhân viên duyệt, bổ sung tài liệu rồi đo lại trên bộ test trước khi áp dụng. Không đạt thì quay lui.",
  },
  {
    icon: Sparkles,
    title: "Copilot cho nhân viên",
    body: "Agent soạn sẵn câu trả lời và thao tác, nhân viên duyệt rồi gửi. Có cảnh báo chính sách ngay khi đang gõ.",
  },
]

const FLOW = [
  { step: "01", title: "Khách gọi", body: "Nhận diện qua số điện thoại, Zalo hoặc Facebook." },
  { step: "02", title: "Nạp Call Brief", body: "Lần trước mua gì, còn việc gì dở, điều gì không cần hỏi lại." },
  { step: "03", title: "Tra cứu", body: "Catalog, tồn kho, đơn hàng, chính sách đang hiệu lực." },
  { step: "04", title: "Trả lời + kiểm duyệt", body: "Stream từng câu, guard chặn điều chưa có căn cứ." },
  { step: "05", title: "Ghi nhớ", body: "Cuối cuộc, trích dữ kiện vào bộ nhớ, che thông tin nhạy cảm." },
]

const d = (s: number) => ({ "--d": `${s}s` }) as React.CSSProperties
const i = (n: number) => ({ "--i": n }) as React.CSSProperties

function Chevron() {
  return (
    <svg viewBox="0 0 12 12" fill="none" aria-hidden>
      <path d="M4.5 2.5 8 6l-3.5 3.5" stroke="#0b1d3a" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

// Pill button whose glowing dot grows into an arrow circle on hover.
function DotButton({ href, children, className = "" }: { href: string; children: React.ReactNode; className?: string }) {
  const inner = (
    <>
      <span className="ld-lbl">{children}</span>
      <span className="ld-dot">
        <Chevron />
      </span>
    </>
  )
  return href.startsWith("#") ? (
    <a href={href} className={`ld-btn ${className}`}>
      {inner}
    </a>
  ) : (
    <Link href={href} className={`ld-btn ${className}`}>
      {inner}
    </Link>
  )
}

// Small picture under an impact number: before / after bars, or one dot per call.
function ImpactViz({ viz }: { viz: Viz }) {
  if (viz.kind === "bars") {
    const rows = [
      ["Không nhớ", viz.base, "bg-(--viz-other)/60"],
      ["Alomi", viz.ours, "bg-(--viz-1)"],
    ] as const
    return (
      <div className="mt-5 flex flex-col gap-1.5">
        {rows.map(([k, v, color], j) => (
          <div key={k} className="flex items-center gap-2 text-[11px] text-muted-foreground" style={i(j)}>
            <span className="w-16 shrink-0">{k}</span>
            <div className="h-2 flex-1 overflow-hidden rounded-full bg-foreground/5">
              <div className={`bar-grow h-full rounded-full ${color}`} style={{ width: `${(v / viz.max) * 100}%` }} />
            </div>
            <span className="w-14 text-right tabular-nums">
              {v.toLocaleString("vi-VN")}
              {viz.unit}
            </span>
          </div>
        ))}
      </div>
    )
  }
  const staff = viz.tone === "staff"
  return (
    <div aria-hidden className="mt-5 grid grid-cols-[repeat(31,1fr)] gap-[3px]">
      {Array.from({ length: viz.of }, (_, k) => {
        const hit = staff ? k >= viz.of - viz.hit : k < viz.hit
        const color = hit ? (staff ? "bg-(--viz-4)" : "bg-(--viz-2)") : staff ? "bg-(--viz-1)/70" : "bg-foreground/10"
        return <span key={k} className={`aspect-square rounded-full ${color}`} />
      })}
    </div>
  )
}

function Section({ id, eyebrow, title, lead, children }: { id?: string; eyebrow: string; title: string; lead?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="mx-auto w-full max-w-6xl scroll-mt-24 px-6 py-24">
      <div data-reveal className="mx-auto max-w-2xl text-center">
        <p className="text-[13px] font-semibold uppercase tracking-[0.14em] text-(--link)">{eyebrow}</p>
        <h2 className="mt-3 text-balance text-3xl font-semibold tracking-tight md:text-[44px] md:leading-[1.08]">{title}</h2>
        {lead && <p className="mt-4 text-pretty text-[17px] leading-relaxed text-muted-foreground">{lead}</p>}
      </div>
      <div className="mt-14">{children}</div>
    </section>
  )
}

export function LandingPage() {
  return (
    <RevealRoot>
      <div className={`landing ${serif.variable}`}>
        <LandingMotion />

        {/* Nav: liquid glass pill, CTA pops in once the statement is 40% revealed */}
        <header id="ld-nav" className="ld-nav liquid-glass ld-glass-strong">
          <Link href="/" className="flex items-center" aria-label="Alomi">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/branding/logo-black.svg" alt="Alomi" className="h-6 w-auto dark:hidden" />
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/branding/logo-white.svg" alt="" className="hidden h-6 w-auto dark:block" />
          </Link>
          <nav className="absolute left-1/2 hidden -translate-x-1/2 items-center gap-7 text-sm font-medium md:flex">
            <a href="#tac-dong" className="opacity-90 transition-opacity hover:opacity-55">Tác động</a>
            <a href="#so-lieu" className="opacity-90 transition-opacity hover:opacity-55">Số liệu</a>
            <a href="#tinh-nang" className="opacity-90 transition-opacity hover:opacity-55">Tính năng</a>
            <a href="#cach-hoat-dong" className="opacity-90 transition-opacity hover:opacity-55">Cách hoạt động</a>
          </nav>
          <div className="ml-auto flex items-center">
            <ThemeToggle />
            <Link href="/conversations" className="px-3 text-sm font-medium opacity-90 transition-opacity hover:opacity-55">
              Vào hệ thống
            </Link>
            <div className="ld-navcta">
              <DotButton href="/call">Gọi thử agent</DotButton>
            </div>
          </div>
        </header>

        <main>
          {/* Scene 1: hero over the bowl glow */}
          <section className="ld-hero">
            <div className="ld-lines left" aria-hidden>
              {Array.from({ length: 12 }, (_, n) => (
                <i key={n} style={{ width: 60 + n * 14, animationDelay: `${n * 0.25}s` }} />
              ))}
            </div>
            <div className="ld-lines right" aria-hidden>
              {Array.from({ length: 12 }, (_, n) => (
                <i key={n} style={{ width: 60 + n * 14, animationDelay: `${n * 0.25}s` }} />
              ))}
            </div>
            <div className="ld-pblur" aria-hidden />

            <div className="ld-hero-copy">
              <div className="ld-ticker ld-fade" style={d(0.9)}>
                <div className="ld-ticker-track">
                  {[...TICKER, ...TICKER, ...TICKER, ...TICKER].map((t, n) => (
                    <span key={n} className="ld-rim">{t}</span>
                  ))}
                </div>
              </div>
              <h1 id="ld-h1" className="ld-h1">
                <Letters lines={[["Gặp Alomi, agent telesale"], [{ text: "nhớ", hl: true, className: "font-serif-it" }, " từng khách hàng"]]} />
              </h1>
              <p className="ld-trust ld-fade" style={d(1.15)}>
                Khách nhắn, Alomi trả lời bằng giá và chính sách tra được. Bên cạnh, shop thấy ngay agent đã tra gì, chặn câu nào, ghi nhớ điều gì,
                để sale chỉ duyệt những ca cần người.
              </p>
              <div className="ld-cta ld-fade" style={d(1.3)}>
                <DotButton href="/call" className="lg">Gọi thử agent</DotButton>
                <DotButton href="#so-lieu" className="lg glass ld-rim">Xem số đo</DotButton>
              </div>
              <div className="ld-metrics" aria-label="Số đo chính">
                {HERO_METRICS.map((m, n) => (
                  <div key={m.l} className="ld-fade" style={d(1.4 + n * 0.07)}>
                    <b>{m.v}</b>
                    <span>{m.l}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="ld-hero-demo ld-fade" style={d(1.1)}>
              <CallReplay className="h-full" />
            </div>
          </section>

          {/* Scene 2: pinned statement, letters reveal as the glow floods the screen */}
          <section className="ld-statement">
            <div className="ld-pin">
              <p id="ld-stmt" className="ld-stmt">
                <Letters
                  lines={[
                    ["Alomi là agent telesale"],
                    ["nhớ khách đã mua gì, tra đúng giá và chính sách,"],
                    ["kiểm từng câu trước khi nói, ghi lại việc còn dở"],
                    ["để khách không phải ", { text: "kể lại", hl: true, className: "font-serif-it" }, " lần nữa"],
                  ]}
                />
              </p>
            </div>
          </section>

          {/* Scene 3: dark split, headline reveals, glass Call Brief zooms out into place */}
          <section id="ld-split" className="ld-split">
            <div className="l">
              <h2 id="ld-h2" className="ld-h2">
                <Letters lines={[["Làm việc như tổng đài viên"], [{ text: "giỏi nhất", hl: true, className: "font-serif-it" }, " của bạn"]]} />
              </h2>
              <div id="ld-row" className="ld-row">
                <h3 className="text-[clamp(17px,1.4vw,21px)] font-normal">Đội telesale</h3>
                <p className="max-w-[22em] text-[clamp(13px,1.1vw,16px)] leading-[1.42] text-white/55">
                  <b className="font-medium text-white">Không hỏi lại. Không bịa giá. Không quên hẹn.</b> Alomi nạp Call Brief, tra catalog và tồn kho,
                  lên đơn, hẹn gọi lại, để nhân viên chỉ duyệt những ca cần người.
                </p>
              </div>
            </div>
            <div className="r">
              <div id="ld-stage" className="ld-stage">
                <div className="ld-card ld-rim float-chip [--d:9s]">
                  <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-[0.14em] text-white/60">
                    <span>Call Brief</span>
                    <span className="flex items-center gap-1.5 normal-case tracking-normal">
                      <span className="size-1.5 rounded-full bg-(--ld-dot) shadow-[0_0_8px_var(--ld-dot)]" /> nạp sau 53 ms
                    </span>
                  </div>
                  <p className="mt-4 text-[22px] font-medium tracking-tight">Chị Lan · gọi lần 3</p>
                  <p className="text-[13px] text-white/55">Khách quen · Zalo</p>
                  <div className="mt-5 rounded-2xl bg-white/10 p-3.5 text-[14px] leading-snug shadow-[inset_0_0_0_1px_rgb(255_255_255/0.12)]">
                    “Dạ chị Lan, đôi giày màu be size 38 chị đặt hôm trước, em kiểm tra lịch giao cho chị nhé?”
                  </div>
                  <dl className="mt-4 grid gap-3 text-[13px]">
                    <div className="flex justify-between gap-4">
                      <dt className="text-white/55">Việc còn dở</dt>
                      <dd>Hỏi lịch giao đơn</dd>
                    </div>
                    <div className="flex justify-between gap-4">
                      <dt className="text-white/55">Lần trước</dt>
                      <dd>Đổi từ màu đen sang be</dd>
                    </div>
                    <div>
                      <dt className="text-white/55">Không hỏi lại</dt>
                      <dd className="mt-2 flex flex-wrap gap-1.5">
                        {["size 38", "màu be", "địa chỉ giao"].map((c) => (
                          <span key={c} className="rounded-full bg-white/12 px-2.5 py-1 text-[12px] shadow-[inset_0_0_0_1px_rgb(255_255_255/0.15)]">
                            {c}
                          </span>
                        ))}
                      </dd>
                    </div>
                  </dl>
                </div>
              </div>
            </div>
          </section>

          {/* Stack marquee in a glass bar */}
          <section className="relative z-2 mx-auto w-full max-w-6xl px-6 pt-16">
            <div data-reveal className="liquid-glass flex flex-col items-center gap-4 rounded-[22px] px-6 py-5 md:flex-row md:gap-8">
              <p className="max-w-40 shrink-0 text-[14px] font-medium leading-snug text-muted-foreground">Chạy trên nền tảng mở, cài được tại chỗ</p>
              <div className="ld-marquee min-w-0 flex-1">
                <div className="ld-marquee-track">
                  {[...STACK, ...STACK].map((s, n) => (
                    <span key={n} className="whitespace-nowrap text-[16px] font-semibold tracking-tight">
                      {s}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </section>

          {/* Business impact: measured counts, then an estimate the visitor drives */}
          <Section
            id="tac-dong"
            eyebrow="Tác động kinh doanh"
            title="Thêm đơn, bớt việc trực máy, không rơi lịch hẹn"
            lead="Cùng 40 hành trình khách, 93 cuộc gọi: đếm đơn được tạo, cuộc phải chuyển người, lịch gọi lại và chi phí."
          >
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {IMPACT.map((m, n) => (
                <div key={m.who} data-reveal style={i(n)} className="liquid-glass flex flex-col rounded-[22px] p-6">
                  <span className="text-[12px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">{m.who}</span>
                  <span className="mt-5 text-[48px] font-light leading-none tracking-[-0.045em]">
                    <CountOnView value={m.value} decimals={m.decimals} suffix={m.suffix} />
                  </span>
                  <span className="mt-2 text-[15px]">{m.label}</span>
                  <ImpactViz viz={m.viz} />
                  <span className="mt-auto pt-5 text-[13px] leading-snug text-muted-foreground">{m.note}</span>
                </div>
              ))}
            </div>
            <div data-reveal className="mt-4">
              <ImpactCalculator />
            </div>
          </Section>

          {/* Headline stats */}
          <Section
            id="so-lieu"
            eyebrow="Số liệu"
            title="Đo bằng số, không bằng lời hứa"
            lead="Cùng 40 kịch bản, 93 cuộc gọi, so agent có bộ nhớ với chính nó khi không nhớ phiên trước."
          >
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {HEADLINE.map((s, n) => (
                <div key={s.label} data-reveal style={i(n)} className="liquid-glass flex flex-col rounded-[22px] p-6">
                  <span className="w-fit rounded-full bg-(--link)/10 px-2.5 py-1 text-[12px] font-medium text-(--link)">{s.tag}</span>
                  <span className="mt-6 text-[52px] font-semibold leading-none tracking-[-0.04em]">
                    <CountOnView value={s.value} decimals={s.decimals} suffix={s.suffix} />
                  </span>
                  <span className="mt-2 text-[15px] text-foreground/80">{s.label}</span>
                  <span className="mt-auto pt-5 text-[13px] text-muted-foreground">{s.note}</span>
                </div>
              ))}
            </div>

            <div data-reveal className="liquid-glass mt-4 grid gap-10 rounded-[22px] p-6 md:grid-cols-[1fr_1.4fr] md:p-10">
              <div>
                <h3 className="text-2xl font-semibold tracking-tight">Có nhớ khác không nhớ thế nào</h3>
                <p className="mt-3 text-[15px] leading-relaxed text-muted-foreground">
                  Bản không nhớ coi mỗi cuộc gọi là khách mới. Bản có nhớ nạp Call Brief từ các phiên trước. Ở 22 ca khó (đổi ý giữa chừng, khuyến mãi hết hạn, mâu thuẫn phiên trước), tỉ lệ hoàn thành tăng từ 59,1% lên 95,5%.
                </p>
                <div className="mt-6 flex gap-5 text-[13px] text-muted-foreground">
                  <span className="flex items-center gap-2"><span className="h-2 w-5 rounded-full bg-(--viz-other)/60" /> Không nhớ</span>
                  <span className="flex items-center gap-2"><span className="h-2 w-5 rounded-full bg-(--viz-1)" /> Alomi</span>
                </div>
              </div>
              <ul className="flex flex-col gap-6">
                {COMPARE.map((c, n) => (
                  <li key={c.label} style={i(n)}>
                    <div className="flex items-baseline justify-between text-[15px]">
                      <span>{c.label}</span>
                      <span className="text-[13px] text-muted-foreground">{c.better === "up" ? "cao hơn là tốt" : "thấp hơn là tốt"}</span>
                    </div>
                    <div className="mt-2.5 flex flex-col gap-1.5">
                      {([["base", c.base, "bg-(--viz-other)/60"], ["ours", c.ours, "bg-(--viz-1)"]] as const).map(([k, v, color]) => (
                        <div key={k} className="flex items-center gap-3">
                          <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-foreground/5">
                            <div className={`bar-grow h-full rounded-full ${color}`} style={{ width: `${Math.max(v, 1.5)}%` }} />
                          </div>
                          <span className={`w-14 text-right text-[13px] tabular-nums ${k === "ours" ? "font-semibold" : "text-muted-foreground"}`}>
                            {v.toLocaleString("vi-VN", { minimumFractionDigits: 1 })}%
                          </span>
                        </div>
                      ))}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
            <p data-reveal className="mx-auto mt-6 max-w-3xl text-center text-[12px] leading-relaxed text-muted-foreground">
              Đo trên bộ test nội bộ 40 kịch bản do đội soạn, so với bản không nhớ phiên trước, mỗi bản chạy một lần, temperature 0. Bộ test đã được dùng khi sửa agent nên số trên dữ liệu mới có thể thấp hơn. WER đo trên audio mẫu của BTC. Chi tiết trong báo cáo đánh giá.
            </p>
          </Section>

          {/* Features */}
          <Section
            id="tinh-nang"
            eyebrow="Tính năng"
            title="Một agent, đủ việc của một tổng đài viên giỏi"
            lead="Nhớ khách, tra đúng tài liệu, biết khi nào phải chuyển cho người."
          >
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {FEATURES.map((f, n) => (
                <div key={f.title} data-reveal style={i(n % 3)} className="liquid-glass rounded-[22px] p-7">
                  <span className="grid size-11 place-items-center rounded-full bg-(--link)/10 text-(--link)">
                    <f.icon className="size-5" />
                  </span>
                  <h3 className="mt-5 text-lg font-semibold tracking-tight">{f.title}</h3>
                  <p className="mt-2 text-[15px] leading-relaxed text-muted-foreground">{f.body}</p>
                </div>
              ))}
            </div>
          </Section>

          {/* Flow */}
          <Section id="cach-hoat-dong" eyebrow="Cách hoạt động" title="Từ lúc chuông đổ đến khi ghi nhớ">
            <ol className="grid gap-4 md:grid-cols-5">
              {FLOW.map((f, n) => (
                <li key={f.step} data-reveal style={i(n)} className="liquid-glass relative rounded-[22px] p-6">
                  <span className="font-mono text-[13px] text-(--link)">{f.step}</span>
                  <h3 className="mt-3 text-[17px] font-semibold tracking-tight">{f.title}</h3>
                  <p className="mt-2 text-[14px] leading-relaxed text-muted-foreground">{f.body}</p>
                </li>
              ))}
            </ol>
          </Section>

          {/* Closing CTA */}
          <section className="mx-auto w-full max-w-6xl px-6 pb-24">
            <div data-reveal className="liquid-glass ld-glass-strong overflow-hidden rounded-[32px] px-6 py-16 text-center md:py-20">
              <div aria-hidden className="absolute -right-24 -top-24 opacity-70 [--orb-size:280px]">
                <div className="orb">
                  <div className="orb-halo" />
                  <div className="orb-body">
                    <div className="orb-core" />
                    <div className="orb-iris" />
                    <div className="orb-spec" />
                  </div>
                </div>
              </div>
              <h2 className="relative text-balance text-3xl font-semibold tracking-tight md:text-5xl">
                Gọi thử, rồi gọi lại <span className="font-serif-it">lần nữa</span>.
              </h2>
              <p className="relative mx-auto mt-4 max-w-xl text-[17px] text-muted-foreground">
                Lần thứ hai agent sẽ nhớ bạn. Đó là điều Alomi được xây để làm.
              </p>
              <div className="relative mt-8 flex flex-wrap justify-center gap-3">
                <DotButton href="/call" className="lg">Gọi thử agent</DotButton>
                <Link
                  href="/conversations"
                  className="liquid-glass inline-flex h-[60px] items-center gap-2 rounded-full px-7 text-[16px] font-medium transition-transform hover:scale-[1.02]"
                >
                  Vào hệ thống <ArrowRight className="size-4" />
                </Link>
              </div>
            </div>
          </section>
        </main>

        <footer className="relative z-1 mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-3 px-6 pb-10 text-[13px] text-muted-foreground">
          <span>Alomi · Agent telesale tiếng Việt</span>
          <span>SUDO CODE 2026</span>
        </footer>
      </div>
    </RevealRoot>
  )
}
