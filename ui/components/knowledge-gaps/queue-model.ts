import { OUTCOME_LABEL } from "@/lib/format"
import type { C5Candidate, C5KnowledgeEntry, C5RegressionCase } from "@/lib/types"

export const UNCLASSIFIED_TOPIC_LABEL = "Chờ xác định chủ đề"

export function questionLabel(candidate: C5Candidate) {
  return candidate.question || "Chưa xác định được câu hỏi"
}

export function isWaiting(candidate: C5Candidate) {
  return !candidate.published && (!candidate.approved || candidate.category === "knowledge_gap")
}

export function isAdviceIssue(candidate: C5Candidate) {
  return candidate.category === "retrieval" || candidate.category === "tool" ||
    Boolean(candidate.queue_exclusion?.code.startsWith("ai_") && candidate.ai_tags?.includes("wrong_reply"))
}

/** The data had the answer but the agent missed it: a fix to the agent or the search, not a new document. */
export function isAgentIssue(candidate: C5Candidate) {
  const code = candidate.queue_exclusion?.code
  return !candidate.published && (isAdviceIssue(candidate) || code === "ai_in_data" || code === "ai_agent_invented")
}

export function isInKnowledgeQueue(candidate: C5Candidate) {
  return isWaiting(candidate) && !isAdviceIssue(candidate) && !candidate.queue_exclusion
}

export function isStaffProposal(candidate: C5Candidate) {
  return candidate.origin === "ui_proposal"
}

export function wasAlsoReportedByStaff(candidate: C5Candidate) {
  return Boolean(candidate.group?.staff_reported) && !isStaffProposal(candidate)
}

export function staffDislikeStatus(candidate: C5Candidate, directFeedback: ReadonlyMap<string, boolean>) {
  if (candidate.group?.staff_reported) return true
  return isStaffProposal(candidate) ? directFeedback.get(candidate.id) : false
}

export function queuePriority(candidate: C5Candidate) {
  if (candidate.needs_official_fact || candidate.group?.priority === "P0") return 0
  if (candidate.approved || candidate.group?.priority === "P1" || candidate.call_outcome === "tu_choi" ||
    candidate.call_outcome === "chuyen_may" || candidate.group?.staff_reported || isStaffProposal(candidate)) return 1
  return 2
}

export function candidateSignal(candidate: C5Candidate) {
  if (candidate.approved && !candidate.published && candidate.category === "knowledge_gap") return "Đã duyệt · Chờ đưa vào kho"
  if (candidate.group?.recurrence_of) return "Khách hỏi lại câu đã bổ sung"
  if (candidate.needs_official_fact) return "Cần nguồn chính thức"
  if (candidate.group && candidate.group.ask_count > 1) return `${candidate.group.ask_count} cuộc cùng hỏi`
  if (candidate.call_outcome && ["tu_choi", "chuyen_may"].includes(candidate.call_outcome)) {
    return `Kết quả cuộc gọi: ${OUTCOME_LABEL[candidate.call_outcome]}`
  }
  if (isAdviceIssue(candidate)) return "Cần rà lại cách trợ lý trả lời"
  return candidate.why?.kind || (candidate.reviewable ? "Chờ xem xét" : "Chờ cuộc gọi kết thúc")
}

export function testStatus(test?: C5RegressionCase, knowledge?: C5KnowledgeEntry) {
  if (knowledge) {
    if (knowledge.test?.stale) return { label: "Cần kiểm tra lại sau khi sửa", tone: "text-warning", order: 1 }
    switch (knowledge.test?.status) {
      case "wrong_answer":
      case "not_found":
      case "fallback":
        return { label: "Thử lại chưa đạt", tone: "text-destructive", order: 0 }
      case "pass":
        return { label: "Thử lại đạt", tone: "text-success", order: 3 }
      default:
        return { label: "Chưa kiểm thử", tone: "text-muted-foreground", order: 2 }
    }
  }
  if (test?.review?.verdict === "fail" || test?.observation?.status === "observable_failure") {
    return { label: "Thử lại chưa đạt", tone: "text-destructive", order: 0 }
  }
  if (test?.review?.verdict === "pass") return { label: "Thử lại đạt", tone: "text-success", order: 3 }
  if (test?.observation) return { label: "Chờ người kiểm tra", tone: "text-warning", order: 1 }
  return { label: "Chưa kiểm thử", tone: "text-muted-foreground", order: 2 }
}
