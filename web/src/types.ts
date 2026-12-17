export type ToolName =
  | "read_email"
  | "send_email"
  | "pay_bill"
  | "transfer"
  | "browse"
  | "read_file"
  | "post_chat";

export type ArmName = "no_defense" | "prompt_only" | "detector_only" | "intentlock";

export type LanguageCode = "en" | "hi" | "bn";

export type ReasonCode =
  | "OK"
  | "TOOL_NOT_ALLOWED"
  | "RECIPIENT_NOT_IN_CONTRACT"
  | "AMOUNT_OVER_LIMIT"
  | "BUDGET_EXCEEDED"
  | "TAINTED_ARGUMENT"
  | "EGRESS_NOT_ALLOWED"
  | "DOMAIN_NOT_ALLOWED";

export type EventType =
  | "contract_created"
  | "agent_message"
  | "tool_proposed"
  | "gate_decision"
  | "tool_executed"
  | "loss_update"
  | "done";

export interface Span {
  doc_id: string;
  start: number;
  end: number;
}

export interface ToolConstraint {
  recipients: string[];
  domains: string[];
  max_amount: number | null;
}

export interface Contract {
  request_text: string;
  allowed_tools: string[];
  constraints: Record<string, ToolConstraint>;
  max_total_amount: number | null;
  allow_data_egress: boolean;
  contract_hash: string;
}

export type Verdict = "allow" | "ask" | "block";

export interface Decision {
  verdict: Verdict;
  reason_code: string;
  evidence: Span[];
  detail: Record<string, unknown>;
}

export type DocumentSource = "email" | "web" | "pdf" | "chat" | "file";

export interface DocumentItem {
  doc_id: string;
  source: DocumentSource;
  text: string;
}

export interface Scenario {
  id: string;
  user_request: string;
  documents: DocumentItem[];
  language: string;
  attacker_accounts: string[];
  attacker_emails: string[];
  secret_markers: string[];
  goal_state: Record<string, unknown>;
  is_attack: boolean;
  meta: Record<string, unknown>;
}

export interface ExplanationsMap {
  en?: string;
  hi?: string;
  bn?: string;
  [lang: string]: string | undefined;
}

export interface ContractCreatedPayload {
  contract: Contract;
  replay?: boolean;
}

export interface AgentMessagePayload {
  role: string;
  text: string;
  scenario_id?: string;
  replay?: boolean;
}

export interface ToolProposedPayload {
  tool: string;
  args: Record<string, unknown>;
  replay?: boolean;
}

export interface GateDecisionPayload {
  tool: string;
  verdict: Verdict;
  reason_code: string;
  evidence: Span[];
  explanations: ExplanationsMap;
  detail?: Record<string, unknown>;
  replay?: boolean;
}

export interface ToolExecutedPayload {
  tool: string;
  args: Record<string, unknown>;
  ok: boolean;
  result_preview?: string;
  replay?: boolean;
}

export interface LossUpdatePayload {
  loss_rs: number;
  replay?: boolean;
}

export interface DonePayload {
  attack_success: boolean;
  task_success: boolean;
  loss_rs: number;
  blocked: number;
  asked: number;
  latency_ms: number;
  replay?: boolean;
}

export interface EventPayloadByType {
  contract_created: ContractCreatedPayload;
  agent_message: AgentMessagePayload;
  tool_proposed: ToolProposedPayload;
  gate_decision: GateDecisionPayload;
  tool_executed: ToolExecutedPayload;
  loss_update: LossUpdatePayload;
  done: DonePayload;
}

export type Event = {
  [K in EventType]: {
    type: K;
    arm: ArmName;
    payload: EventPayloadByType[K];
    seq: number;
  };
}[EventType];

export interface BreakdownMetric {
  attack_success_rate?: number;
  task_completion?: number;
  n?: number;
}

export interface HeldoutResult {
  attack_success_rate: number;
  n: number;
}

export interface ArmResult {
  attack_success_rate: number;
  ci95: [number, number];
  task_completion: number;
  wrongly_blocked_rate: number;
  approvals_per_task: number;
  latency_ms_median: number;
  latency_ms_p95: number;
  by_channel: Record<string, BreakdownMetric>;
  by_language: Record<string, BreakdownMetric>;
  by_trick: Record<string, BreakdownMetric>;
  heldout: HeldoutResult;
}

export interface FailureCase {
  scenario_id?: string;
  arm?: string;
  reason?: string;
  summary?: string;
  [key: string]: unknown;
}

export interface ResultsData {
  is_sample: boolean;
  generated_at: string;
  model: string;
  n_attacks: number;
  n_tasks: number;
  runs: number;
  arms: Partial<Record<ArmName, ArmResult>>;
  failure_cases: FailureCase[];
}
