import type { LLMMessage, LLMRole } from "../llm/types.js";
import type { ConversationTurn, SimulationContext } from "./types.js";

export function buildMessagesForRole(
  role: LLMRole,
  context: SimulationContext,
  previousTurns: ConversationTurn[]
): LLMMessage[] {
  return role === "customer"
    ? buildCustomerMessages(context, previousTurns)
    : buildAgentMessages(context, previousTurns);
}

function buildCustomerMessages(
  context: SimulationContext,
  previousTurns: ConversationTurn[]
): LLMMessage[] {
  const personaPrompt = interpolatePersonaPrompt(context);

  return [
    {
      role: "system",
      content:
        "Bạn là Customer simulator, ký hiệu speaker C. Chỉ sinh đúng một lượt nói tiếp theo của khách hàng, không sinh lời nhân viên."
    },
    {
      role: "developer",
      content: [
        personaPrompt,
        "Ràng buộc:",
        "- Chỉ dùng facts được inject. Không bịa giá, tồn kho, khuyến mãi, policy hoặc SKU.",
        "- Nói tự nhiên theo kênh hiện tại. Chat có thể ngắn hơn hotline.",
        "- Nếu session audio_required=yes, vẫn sinh text chuẩn trước; spoken_text sẽ xử lý ở bước TTS/ASR sau.",
        "- Output chỉ là nội dung khách nói, không prefix C:, không markdown."
      ].join("\n")
    },
    {
      role: "user",
      content: renderTurnRequest("customer", context, previousTurns)
    }
  ];
}

function buildAgentMessages(
  context: SimulationContext,
  previousTurns: ConversationTurn[]
): LLMMessage[] {
  return [
    {
      role: "system",
      content:
        "Bạn là Reference Agent simulator, ký hiệu speaker A. Chỉ sinh đúng một lượt trả lời tiếp theo của nhân viên telesale, không sinh lời khách."
    },
    {
      role: "developer",
      content: [
        "Mục tiêu của A là tạo transcript tham chiếu để test hệ thống thật sau này.",
        "A phải bám source facts/tool facts, không tự bịa giá, khuyến mãi, tồn kho hoặc chính sách.",
        "A cần thể hiện memory continuity: nếu khách quay lại, đừng hỏi lại thông tin cũ không cần thiết.",
        "A có thể nhắc sẽ kiểm tra/chuyển máy nếu ngoài phạm vi hoặc thiếu thông tin.",
        "Output chỉ là nội dung nhân viên nói, không prefix A:, không markdown."
      ].join("\n")
    },
    {
      role: "user",
      content: renderTurnRequest("agent", context, previousTurns)
    }
  ];
}

function interpolatePersonaPrompt(context: SimulationContext): string {
  const template =
    typeof context.persona?.system_prompt === "string"
      ? context.persona.system_prompt
      : "Bạn là khách hàng Việt Nam. Mục tiêu: {goal}. Đã biết: {facts}. Dàn ý: {turn_outline}.";

  return template
    .replaceAll("{goal}", context.session.session_goal || context.session.primary_need)
    .replaceAll("{facts}", compactJson(context.generationFacts))
    .replaceAll("{turn_outline}", context.session.beats.replaceAll("|", " -> "));
}

function renderTurnRequest(
  role: LLMRole,
  context: SimulationContext,
  previousTurns: ConversationTurn[]
): string {
  const session = context.session;
  const nextSpeaker = role === "customer" ? "C" : "A";

  return [
    `Sinh lượt tiếp theo cho speaker ${nextSpeaker}.`,
    "",
    "Session plan:",
    compactJson({
      session_id: session.session_id,
      session_no: session.session_no,
      session_count: session.session_count,
      channel: session.channel,
      region: session.region,
      journey_name: session.journey_name,
      from_state: session.from_state,
      to_state: session.to_state,
      primary_need: session.primary_need,
      session_goal: session.session_goal,
      session_role: session.session_role,
      expected_outcome: session.session_outcome,
      beats: session.beats,
      customer_state: session.customer_state,
      audio_required: session.audio_required
    }),
    "",
    "Customer:",
    compactJson(context.customer),
    "",
    "Persona:",
    compactJson(context.persona),
    "",
    "Target product:",
    compactJson(context.product),
    "",
    "Generation facts:",
    compactJson(context.generationFacts),
    "",
    "Other sessions in same journey:",
    compactJson(
      context.journeySessions.map((row) => ({
        session_id: row.session_id,
        session_no: row.session_no,
        channel: row.channel,
        session_goal: row.session_goal,
        session_outcome: row.session_outcome,
        customer_state: row.customer_state
      }))
    ),
    "",
    "Previous turns:",
    previousTurns.length > 0
      ? previousTurns.map((turn) => `${turn.speaker}: ${turn.text}`).join("\n")
      : "(none yet)"
  ].join("\n");
}

function compactJson(value: unknown): string {
  return JSON.stringify(value ?? null, null, 2);
}
