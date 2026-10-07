import fs from "node:fs";
import path from "node:path";
import { parse } from "csv-parse/sync";
import { optionalEnv } from "../config/env.js";
import type { SessionPlan, SimulationContext } from "./types.js";

interface CrmSeed {
  customers: Record<string, unknown>[];
}

interface PersonasFile {
  personas: Record<string, unknown>[];
}

interface ProductsFile {
  products: Record<string, unknown>[];
}

export interface LoadContextOptions {
  repoRoot?: string;
  dataRoot?: string;
}

export function loadSimulationContext(
  sessionId: string,
  options: LoadContextOptions = {}
): SimulationContext {
  const repoRoot = options.repoRoot ?? process.cwd();
  const dataRoot = options.dataRoot ?? optionalEnv("SIM_DATA_ROOT", "BTC-Data-Vong1-TEAMS");
  const baseDir = path.resolve(repoRoot, dataRoot);

  const sessions = readCustomerJourney(baseDir);
  const session = sessions.find((row) => row.session_id === sessionId);
  if (!session) {
    throw new Error(`Cannot find session_id=${sessionId} in ${dataRoot}/data/customer_journey.csv`);
  }

  const crm = readJson<CrmSeed>(baseDir, "catalog/crm_seed.json");
  const personas = readJson<PersonasFile>(baseDir, "simulator/personas.json");
  const products = readJson<ProductsFile>(baseDir, "catalog/products.json");

  return {
    session,
    journeySessions: sessions.filter((row) => row.journey_id === session.journey_id),
    generationFacts: parseGenerationFacts(session),
    customer: crm.customers.find((customer) => customer.customer_id === session.customer_id),
    persona: personas.personas.find((persona) => persona.persona_id === session.persona_id),
    product: products.products.find((product) => product.sku === session.target_sku),
    sourceFacts: {
      promotions: readJson(baseDir, "catalog/promotions.json"),
      inventoryTimeline: readJson(baseDir, "catalog/inventory_timeline.json")
    }
  };
}

function readCustomerJourney(baseDir: string): SessionPlan[] {
  const csvPath = path.join(baseDir, "data/customer_journey.csv");
  const csv = fs.readFileSync(csvPath, "utf8");
  return parse(csv, {
    columns: true,
    skip_empty_lines: true
  }) as SessionPlan[];
}

function readJson<T = unknown>(baseDir: string, relativePath: string): T {
  const filePath = path.join(baseDir, relativePath);
  return JSON.parse(fs.readFileSync(filePath, "utf8")) as T;
}

function parseGenerationFacts(session: SessionPlan): Record<string, unknown> {
  if (!session.generation_facts_json) return {};

  try {
    return JSON.parse(session.generation_facts_json) as Record<string, unknown>;
  } catch (error) {
    throw new Error(
      `Invalid generation_facts_json for ${session.session_id}: ${(error as Error).message}`
    );
  }
}
