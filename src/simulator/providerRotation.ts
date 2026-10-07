import type { LLMClient, LLMRole } from "../llm/types.js";

export class RoleProviderRotator {
  private readonly cursors: Record<LLMRole, number> = {
    customer: 0,
    agent: 0
  };

  constructor(private readonly pools: Record<LLMRole, LLMClient[]>) {
    for (const role of ["customer", "agent"] as const) {
      if (pools[role].length === 0) {
        throw new Error(`Provider pool for role=${role} is empty.`);
      }
    }
  }

  next(role: LLMRole): LLMClient {
    const pool = this.pools[role];
    const cursor = this.cursors[role];
    this.cursors[role] = (cursor + 1) % pool.length;
    return pool[cursor];
  }
}
