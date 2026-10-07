import { optionalEnv } from "../config/env.js";
import { createRoleLLMClients } from "../llm/providerRegistry.js";
import { LLMSimulatorActor } from "../simulator/actors.js";
import { loadSimulationContext } from "../simulator/contextLoader.js";
import { RoleProviderRotator } from "../simulator/providerRotation.js";
import type { ConversationTurn } from "../simulator/types.js";

const args = parseArgs(process.argv.slice(2));
const sessionId = args.session ?? optionalEnv("SIM_SAMPLE_SESSION_ID", "S001");

const context = loadSimulationContext(sessionId);
const rotator = new RoleProviderRotator({
  customer: createRoleLLMClients("customer"),
  agent: createRoleLLMClients("agent")
});

const turns: ConversationTurn[] = [];

const customer = new LLMSimulatorActor("customer", rotator.next("customer"));
const firstCustomerTurn = await customer.nextTurn(context, turns);
turns.push(firstCustomerTurn);

const agent = new LLMSimulatorActor("agent", rotator.next("agent"));
const firstAgentTurn = await agent.nextTurn(context, turns);
turns.push(firstAgentTurn);

console.log(
  JSON.stringify(
    {
      session_id: context.session.session_id,
      customer_id: context.session.customer_id,
      persona_id: context.session.persona_id,
      target_sku: context.session.target_sku,
      turns
    },
    null,
    2
  )
);

function parseArgs(argv: string[]): Record<string, string> {
  const parsed: Record<string, string> = {};

  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (!arg.startsWith("--")) continue;

    const key = arg.slice(2);
    const value = argv[index + 1];
    if (!value || value.startsWith("--")) {
      parsed[key] = "true";
      continue;
    }

    parsed[key] = value;
    index += 1;
  }

  return parsed;
}
