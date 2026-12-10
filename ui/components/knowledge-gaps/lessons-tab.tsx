"use client"

import * as React from "react"
import { LoaderCircle, Plus, RefreshCw } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { ApiError, decideLesson, generateLessons, listLessons, trialLesson } from "@/lib/api"
import type { Lesson, LessonDecision, LessonsView } from "@/lib/types"

const TOPICS: Record<string, string> = {
  needs: "Tìm hiểu nhu cầu và chọn sản phẩm", dat_qua: "Khách chê đắt", so_gia: "Khách so giá",
  khong_tin: "Khách chưa tin tưởng", can_hoi_nguoi_nha: "Khách cần hỏi người nhà",
  chua_can: "Khách chưa cần mua", care: "Chăm sóc và chuyển tiếp",
}
const STATUS: Record<Lesson["status"], string> = {
  proposed: "Chờ duyệt", approved: "Chờ áp dụng", testing: "Đang chạy thử",
  active: "Đang áp dụng", rejected: "Đã loại", retired: "Ngừng áp dụng", rolled_back: "Đã quay lui",
}
const ACTIONS: Record<string, string> = { edit: "Lưu bản chỉnh sửa", approved: "Duyệt để chạy thử", active: "Áp dụng", rejected: "Loại", retired: "Ngừng áp dụng", assess: "Đánh giá chạy thử", trial_started: "Bắt đầu thử", trial_completed: "Thử hoàn tất", trial_failed: "Thử thất bại" }
const FILTERS = { proposed: "Chờ duyệt", active: "Đang áp dụng", history: "Lịch sử" }

export function LessonsTab() {
  const [data, setData] = React.useState<LessonsView>()
  const [filter, setFilter] = React.useState("proposed")
  const [selected, setSelected] = React.useState("")
  const [reviewer, setReviewer] = React.useState("")
  const [call, setCall] = React.useState("")
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState("")
  const [notice, setNotice] = React.useState("")
  const [draft, setDraft] = React.useState<{ id: string; lesson: string; objection: string }>()
  const [generateOpen, setGenerateOpen] = React.useState(false)
  const [reviewAction, setReviewAction] = React.useState<LessonDecision["status"] | null>(null)
  const [assessments, setAssessments] = React.useState<Record<string, boolean>>({})
  const load = React.useCallback(async () => {
    try { setData(await listLessons()) }
    catch (e) { setError(e instanceof ApiError ? e.message : "Không tải được kho bài học.") }
  }, [])
  React.useEffect(() => { const timer = setTimeout(() => void load(), 0); return () => clearTimeout(timer) }, [load])
  const running = data?.lessons.some(x => x.status === "testing")
  React.useEffect(() => {
    if (!running) return
    const timer = setInterval(() => void load(), 3000)
    return () => clearInterval(timer)
  }, [running, load])
  function matches(x: Lesson, view = filter) {
    if (view === "history") return ["retired", "rejected", "rolled_back"].includes(x.status) ||
      (["proposed", "approved"].includes(x.status) && x.quality_version !== 2)
    if (view === "active") return x.status === "active" || Boolean(x.active_snapshot)
    return ["proposed", "approved", "testing"].includes(x.status) && x.quality_version === 2
  }
  const shown = data?.lessons.filter(x => matches(x)) ?? []
  const row = shown.find(x => x.id === selected) ?? shown[0]
  const text = draft && draft.id === row?.id ? draft.lesson : row?.lesson ?? ""
  const topic = draft && draft.id === row?.id ? draft.objection : row?.objection ?? "needs"
  const changed = row && (text !== row.lesson || topic !== row.objection)
  const trial = row?.trials.at(-1)
  const currentTrial = !changed && trial?.version === row?.version && trial?.mode === "agent_sandbox"
  const canApply = data?.in_prompt && currentTrial && Boolean(trial?.cases.length) && trial?.cases.every((c, i) => (assessments[`${trial.id}-${i}`] ?? c.assessment) === true && c.observable_ok)
  React.useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(""), 4000)
    return () => clearTimeout(timer)
  }, [notice])

  async function action(status: LessonDecision["status"]) {
    if (!row) return
    setBusy(true); setError(""); setNotice("")
    try {
      let revision = row.revision
      if (status === "active" && trial) {
        const updated = await decideLesson(row.id, { status: "assess", revision, reviewer,
          assessments: trial.cases.map((c, i) => assessments[`${trial.id}-${i}`] ?? c.assessment ?? false) })
        revision = updated.revision
      }
      await decideLesson(row.id, { status, revision, reviewer,
        lesson: text, objection: topic,
        assessments: trial?.cases.map((c, i) => assessments[`${trial.id}-${i}`] ?? c.assessment ?? false),
      })
      setDraft(undefined)
      setReviewAction(null)
      if (status === "approved") setFilter("proposed")
      if (status === "active") setFilter("active")
      setNotice(status === "active" ? "Đã áp dụng bài học." : "Đã lưu quyết định.")
      await load()
    } catch (e) {
      if (e instanceof ApiError && e.status === 422 && !reviewer.trim()) {
        setReviewAction(status)
      } else {
        setError(e instanceof ApiError ? e.message : "Không lưu được bài học.")
      }
      await load()
    }
    finally { setBusy(false) }
  }
  async function run(kind: "generate" | "trial") {
    setBusy(true); setError(""); setNotice("")
    try {
      if (kind === "generate") {
        const result = await generateLessons(call)
        setNotice(result.count ? `Đã tạo ${result.count} đề xuất.` : "Cách tiếp khách đã phù hợp, chưa có đề xuất cải thiện đủ căn cứ.")
        setGenerateOpen(false)
        setCall("")
        setFilter("proposed")
      } else if (row) {
        await trialLesson(row.id, row.revision, changed ? { lesson: text, objection: topic } : undefined)
        setDraft(undefined)
      }
      await load()
    } catch (e) { setError(e instanceof ApiError ? e.message : "Không thực hiện được. Hãy thử lại.") }
    finally { setBusy(false) }
  }
  if (!data) return <p role="status">{error || "Đang tải kho bài học…"}</p>
  return <div className="space-y-3">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex flex-wrap gap-1 rounded-xl bg-muted/40 p-1" role="group" aria-label="Trạng thái bài học">
        {Object.entries(FILTERS).map(([key, label]) => <Button key={key} size="sm"
          variant={filter === key ? "secondary" : "ghost"} aria-pressed={filter === key}
          onClick={() => { setFilter(key); setSelected(""); setNotice("") }}>{label} <span className="text-xs tabular-nums text-muted-foreground">{data.lessons.filter(x => matches(x, key)).length}</span></Button>)}
      </div>
      <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
        <Button size="sm" variant="outline" disabled={busy} onClick={() => setGenerateOpen(true)}><Plus className="size-4" />Xem lại cuộc gọi</Button>
        <Button variant="ghost" size="icon" aria-label="Tải lại bài học" onClick={() => { setError(""); void load() }}><RefreshCw className="size-4" /></Button>
      </div>
    </div>
    {!data.in_prompt && <p role="status" className="text-sm text-muted-foreground">Agent chưa bật sử dụng kho bài học. Bạn vẫn có thể xem và chạy thử.</p>}
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    {notice && <p role="status" className="text-sm text-muted-foreground">{notice}</p>}
    <div className="grid overflow-hidden rounded-2xl border bg-card/40 lg:grid-cols-[minmax(240px,0.85fr)_2fr]">
      <div className="max-h-[30vh] overflow-y-auto border-b lg:max-h-[65vh] lg:border-r lg:border-b-0">
        {!shown.length && <p className="p-6 text-sm text-muted-foreground">Chưa có bài học.</p>}
        {shown.map(x => <button key={x.id} disabled={busy} className={`w-full border-b border-l-2 p-4 text-left transition-colors hover:bg-muted/40 ${row?.id === x.id ? "border-l-primary bg-primary/5" : "border-l-transparent"}`}
          onClick={() => { setSelected(x.id); setNotice("") }} aria-pressed={row?.id === x.id}>
          <p className="text-xs text-muted-foreground">{TOPICS[x.objection]}</p>
          <p className="mt-2 line-clamp-3 text-sm font-medium leading-relaxed">{x.lesson}</p>
        </button>)}
      </div>
      <div className="min-w-0 p-5 md:p-6">
        {row ? <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-semibold">{TOPICS[row.objection]}</h3>
            <Badge variant="outline">{row.status === "testing" ? STATUS.testing : row.quality_version !== 2 && ["proposed", "approved"].includes(row.status) ? "Cần phân tích lại" : filter === "history" ? STATUS[row.status] : FILTERS[filter as keyof typeof FILTERS]}</Badge>
          </div>
          {row.active_snapshot && row.status !== "active" && <p className="text-xs text-muted-foreground">Đang dùng bản {row.active_snapshot.version}. Bản chỉnh sửa đang chờ duyệt.</p>}
          {row.quality_version === 2 ? <section className="space-y-3 rounded-xl border bg-muted/20 p-4 text-sm">
            <div><p className="mb-1 text-xs text-muted-foreground">Khách nói</p><p className="leading-relaxed">{row.customer_quote}</p></div>
            <div><p className="mb-1 text-xs text-muted-foreground">Agent đã nói</p><p className="leading-relaxed">{row.quote}</p></div>
            <div className="border-t pt-3"><p className="mb-1 font-medium">Điểm cần sửa</p><p className="leading-relaxed">{row.issue}</p></div>
          </section> : ["proposed", "approved"].includes(row.status) && <div className="space-y-2 rounded-xl border p-4 text-sm">
            <p>Đề xuất cũ chưa đủ bằng chứng theo tiêu chí mới.</p>
            <Button size="sm" variant="outline" disabled={busy || !data.calls.some(c => c.id === row.call)} onClick={() => { setCall(row.call); setGenerateOpen(true) }}>Phân tích lại cuộc gọi</Button>
            {!data.calls.some(c => c.id === row.call) && <p className="text-muted-foreground">Cuộc gọi gốc chưa có trong danh sách có thể phân tích.</p>}
          </div>}
          {row.suggested_reply && !changed && <section className="space-y-2 text-sm" aria-label="Gợi ý cách nói khéo hơn">
            <h4 className="font-medium">Gợi ý cách nói khéo hơn</h4>
            <p className="rounded-xl bg-primary/5 p-4 leading-relaxed">{row.suggested_reply}</p>
          </section>}
          <label className="block space-y-2 text-sm font-medium"><span>Kinh nghiệm cho lần sau</span>
            <Textarea rows={3} maxLength={1000} value={text} readOnly={!["proposed", "approved"].includes(row.status) || row.quality_version !== 2} disabled={busy || row.status === "testing"}
              className="min-h-28 text-base leading-relaxed"
              onChange={e => setDraft({ id: row.id, lesson: e.target.value, objection: topic })} />
          </label>
          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
            {["proposed", "approved"].includes(row.status) && row.quality_version === 2 && <>
              <Button variant={currentTrial ? "outline" : "default"} disabled={busy || text.trim().length < 15} onClick={() => void run("trial")}>
                {currentTrial ? "Chạy thử lại" : "Chạy thử bản này"}</Button>
              <Button variant="ghost" disabled={busy} onClick={() => void action("rejected")}>Bỏ qua</Button>
            </>}
            {(row.status === "active" || row.active_snapshot) && <Button variant="outline" disabled={busy} onClick={() => void action("retired")}>Ngừng áp dụng</Button>}
            {busy && <LoaderCircle aria-label="Đang xử lý" className="size-4 animate-spin text-muted-foreground" />}
          </div>
          {changed && <p className="text-xs text-muted-foreground">Nội dung đã đổi. Cần chạy thử bản mới trước khi áp dụng.</p>}
          {!data.in_prompt && row.status === "approved" && <p className="text-sm text-muted-foreground">Chưa bật áp dụng bài học cho agent.</p>}
          {row.trial_error && <p role="alert" className="text-sm text-destructive">{row.trial_error}</p>}
          {(row.status === "testing" || currentTrial) && !changed && <section aria-label="Kết quả chạy thử" className="space-y-4 border-t pt-4">
            <h4 className="text-sm font-semibold">Kết quả chạy thử</h4>
            {row.status === "testing" && <p role="status" className="flex items-center gap-2 py-6 text-sm"><LoaderCircle className="size-4 animate-spin" />Agent đang chạy thử…</p>}
            {trial && currentTrial && row.status !== "testing" && <div className="space-y-4">
              {trial.cases.map((c, i) => <section className="space-y-3 rounded-xl border p-4" key={`${trial.id}-${i}`}>
                <h4 className="text-sm font-medium">{c.question}</h4>
                <div className="grid gap-4 text-sm sm:grid-cols-2"><div><p className="mb-2 text-xs text-muted-foreground">Chưa áp dụng</p><p className="whitespace-pre-wrap leading-relaxed">{c.before}</p></div><div><p className="mb-2 text-xs text-muted-foreground">Có áp dụng</p><p className="whitespace-pre-wrap leading-relaxed">{c.after}</p></div></div>
                {!c.observable_ok && <p className="text-sm text-destructive">Kết quả chưa hợp lệ, cần chạy thử lại.</p>}
                {row.status === "approved" && <div className="flex gap-2">{[true, false].map(v => <Button size="sm" key={String(v)} disabled={busy || (v && !c.observable_ok)}
                  aria-pressed={(assessments[`${trial.id}-${i}`] ?? c.assessment) === v}
                  variant={(assessments[`${trial.id}-${i}`] ?? c.assessment) === v ? "secondary" : "outline"}
                  onClick={() => setAssessments(a => ({ ...a, [`${trial.id}-${i}`]: v }))}>{v ? "Đạt" : "Cần sửa"}</Button>)}</div>}
                <details className="text-xs text-muted-foreground"><summary className="cursor-pointer">Chi tiết tra cứu</summary><p className="mt-2">Công cụ trước · {c.before_trace?.tools.join(", ") || "Không gọi"}</p><p>Công cụ sau · {c.after_trace?.tools.join(", ") || "Không gọi"}</p><p>Tài liệu · {c.chunk_ids.join(", ") || "Không có"}</p></details>
              </section>)}
              <details className="text-xs text-muted-foreground"><summary className="cursor-pointer">Thông tin phép thử</summary><p className="mt-2">Phiên bản {trial.version} · {trial.provider}/{trial.model}</p><p>{trial.mode === "agent_sandbox" ? "Agent chạy trong phiên giả lập riêng." : "Phép thử câu trả lời với RAG."}</p></details>
            </div>}
            {row.status === "approved" && currentTrial && <div className="space-y-2">
              {!canApply && <p className="text-xs text-muted-foreground">Xác nhận Đạt cho từng câu trả lời nếu cách xử lý phù hợp và vẫn đúng chính sách.</p>}
              <Button disabled={busy || !canApply || !data.in_prompt} onClick={() => void action("active")}>Áp dụng bài học</Button>
            </div>}
          </section>}
          <div className="divide-y border-t text-sm">
            <details key={`evidence-${row.id}`} className="py-3"><summary className="cursor-pointer text-muted-foreground">Xem đầy đủ cuộc gọi · {row.evidence.length}</summary>
              {row.evidence.map((e, i) => <blockquote className="mt-3 border-l-2 pl-3" key={i}><p className="leading-relaxed">{e.quote}</p>
                {e.available ? <a className="mt-1 inline-block text-xs text-primary underline" href={`/conversations?session=${encodeURIComponent(e.call)}`}>Mở cuộc gọi · lượt {e.turn}</a>
                  : <p className="mt-1 text-xs text-muted-foreground">{e.call} · lượt {e.turn}</p>}
              </blockquote>)}
            </details>
            {row.reasons.length > 0 && <details key={`reasons-${row.id}`} className="py-3"><summary className="cursor-pointer text-muted-foreground">Lý do loại</summary><p className="mt-2">{row.reasons.join(" · ")}</p></details>}
            <details key={`more-${row.id}`} className="space-y-4 py-3"><summary className="cursor-pointer text-muted-foreground">Chi tiết và lịch sử</summary>
              <label className="block space-y-2"><span>Tình huống áp dụng</span>
                <select value={topic} disabled={busy || !["proposed", "approved"].includes(row.status) || row.quality_version !== 2} className="block w-full rounded-lg border bg-background p-2"
                  onChange={e => setDraft({ id: row.id, lesson: text, objection: e.target.value })}>
                  {Object.entries(TOPICS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </label>
              <p className="text-xs text-muted-foreground">Phiên bản {row.version} · {row.uses.length} lượt sử dụng đã ghi nhận</p>
              {row.uses.slice(0, 10).map((use, i) => <a key={i} className="block text-primary underline" href={`/conversations?session=${encodeURIComponent(use.call)}`}>Lượt {use.turn} · {new Date(use.at).toLocaleString("vi-VN")} · v{use.version}</a>)}
              {row.versions.map(v => <div key={v.version}><p className="font-medium">Phiên bản {v.version}</p><p className="mt-1">{v.lesson}</p>
                <Button className="mt-2" size="sm" variant="outline" disabled={busy || !["proposed", "approved"].includes(row.status) || row.quality_version !== 2}
                  onClick={() => setDraft({ id: row.id, lesson: v.lesson, objection: v.objection ?? row.objection })}>Dùng làm bản nháp</Button>
              </div>)}
              {row.history.map((h, i) => <p key={i} className="text-xs text-muted-foreground">{new Date(h.at).toLocaleString("vi-VN")} · {ACTIONS[h.action] ?? h.action} · {h.reviewer}</p>)}
            </details>
          </div>
        </div> : <p className="text-sm text-muted-foreground">Chọn một bài học để xem.</p>}
      </div>
    </div>
    <Dialog open={generateOpen} onOpenChange={open => { if (!busy) setGenerateOpen(open) }}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader><DialogTitle>Xem lại cách tiếp khách</DialogTitle><DialogDescription>Chọn cuộc gọi để tìm chỗ có thể tiếp khách khéo hơn. Chỉ đề xuất khi có bằng chứng cụ thể.</DialogDescription></DialogHeader>
        <label className="space-y-2 text-sm font-medium"><span>Cuộc gọi đã kết thúc</span>
          <select aria-label="Cuộc gọi đã kết thúc" value={call} onChange={e => setCall(e.target.value)} disabled={busy}
            className="mt-2 block w-full min-w-0 rounded-lg border bg-background p-3 text-sm">
            <option value="">Chọn cuộc gọi</option>
            {data.calls.map(c => <option key={c.id} value={c.id}>{c.label || c.id} · {c.turns} lượt</option>)}
          </select>
        </label>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <DialogFooter><Button variant="outline" disabled={busy} onClick={() => setGenerateOpen(false)}>Đóng</Button><Button disabled={busy || !call} onClick={() => void run("generate")}>{busy && <LoaderCircle className="size-4 animate-spin" />}Tạo đề xuất</Button></DialogFooter>
      </DialogContent>
    </Dialog>
    <Dialog open={Boolean(reviewAction)} onOpenChange={open => { if (!open && !busy) setReviewAction(null) }}>
      <DialogContent className="sm:max-w-sm">
        <DialogHeader><DialogTitle>Xác nhận người duyệt</DialogTitle><DialogDescription>Tên được lưu cùng quyết định của bạn.</DialogDescription></DialogHeader>
        <label className="space-y-2 text-sm font-medium"><span>Tên người duyệt</span><Input autoFocus aria-label="Tên người duyệt" value={reviewer} maxLength={80} onChange={e => setReviewer(e.target.value)} /></label>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <DialogFooter><Button disabled={busy || !reviewer.trim()} onClick={() => reviewAction && void action(reviewAction)}>Xác nhận</Button></DialogFooter>
      </DialogContent>
    </Dialog>

  </div>
}
