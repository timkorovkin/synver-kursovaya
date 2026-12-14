export interface User { id: number; email: string; role: string; max_running: number }
export interface ModelBrief { id: number; version: number; is_template: boolean; created_at: string }
export interface Project { id: number; name: string; description: string; models: ModelBrief[] }
export interface ModelVersion { id: number; project_id: number; version: number; is_template: boolean; source_text: string }
export interface Step {
  step: number;
  proc: string | null;
  action: string | null;
  vars: Record<string, number | boolean>;
  pc: Record<string, string>;
}
export interface Counterexample { kind: "trace" | "lasso"; prefix: Step[]; loop: Step[] }
export interface SpecResult {
  spec_name: string;
  formula: string;
  verdict: "holds" | "violated" | "unknown";
  reason?: string;
  counterexample?: Counterexample | null;
}
export interface Solution { holes: Record<string, string>; score: number; source: string }
export interface Synthesis { outcome: string; solutions: Solution[]; report: Record<string, number> }
export interface Run {
  id: number;
  model_id: number;
  kind: "verify" | "synthesize";
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  stats: Record<string, number | string>;
  error: string;
  started_at: string;
  results: SpecResult[];
  synthesis?: Synthesis | null;
}
export interface Example { id: string; title: string; kind: string; description: string; source: string }
export interface SourceError { line: number; col: number; message: string }
