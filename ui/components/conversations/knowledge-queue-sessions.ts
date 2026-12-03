import { isInKnowledgeQueue, isStaffProposal } from "@/components/knowledge-gaps/queue-model"
import { getC5CandidateContext, listC5Candidates } from "@/lib/api"

export async function listKnowledgeQueueSessions() {
  const { candidates } = await listC5Candidates({ scope: "actionable", limit: 500 })
  const queued = candidates.filter(isInKnowledgeQueue)
  const mergedIds = new Set(queued.flatMap(({ group }) => group?.members.map(({ id }) => id) ?? []))
  // Merged questions are absent from the actionable list but can represent another call.
  const merged = mergedIds.size
    ? (await listC5Candidates({ scope: "all", limit: 500 }).catch(() => null))?.candidates.filter(({ id }) => mergedIds.has(id)) ?? []
    : []
  const linked = [...queued, ...merged]
  const sessions = new Set<string>()
  for (const { session } of linked) {
    if (session) sessions.add(session)
  }

  // Proposals sent from the UI can keep only a session hash in the candidate list.
  const proposals = linked.filter((candidate) => !candidate.session && isStaffProposal(candidate))
  for (let i = 0; i < proposals.length; i += 8) {
    const contexts = await Promise.allSettled(proposals.slice(i, i + 8).map(({ id }) => getC5CandidateContext(id)))
    for (const result of contexts) {
      if (result.status === "fulfilled" && result.value.session_id) sessions.add(result.value.session_id)
    }
  }
  return sessions
}
