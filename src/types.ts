export type Evidence={kind:string;id:string;title:string;text:string}
export type InputAlert={level:'high'|'medium'|'info';category:string;detail:string;sample:string}
export type RuleAlert={level:'high'|'medium'|'info';rule:string;kind:string;clause:string;heading:string;detail:string;quote:string}
export type AuditMeta={model?:string;prompt_hash?:string;config_version?:string}
export type ContractSkill={id:string;name:string;short:string;version:string;kind:string;default_role:string;description:string;keywords:string[];required_clauses:string[];redlines:string[];draft_guidance:string;sample_prompt:string}
export type SkillUsed={id:string;name:string;short:string;version:string;kind:string;route_mode:'manual'|'auto'|'kind';matched_keywords:string[];required_clauses:string[];redlines:string[]}
export type SourceFileMeta={id:string;name:string;digest:string}
export type Retained={policy_sources?:PolicySource[];clause:string;issue:string;reason:string}
export type PolicySource={id:number;title:string;version:string;section:string;body:string;applicability?:string}
export type Role = 'owner' | 'reviewer' | 'approver' | 'operator'
export type OwnerSection = 'review' | 'progress' | 'signing'
export type WorkItem = {id:string; contract:string; version:number; stage:string; label:string}
export interface Clause {id: string; heading: string; text: string}
export interface Version {return_job?:string;exceptions?:ApprovalIssue[];rule_alerts?:RuleAlert[];business_facts?:(Evidence & {labels:string[]})[];number: number; clauses: Clause[]; attachments: Clause[]; actor: Role; at: string; intake_missing?:string[]}
export type ApprovalIssue = {policy_sources?:PolicySource[];clause:string; issue:string; kind:string}
export interface Review {checks?:Record<string,{state:string;user:string;at:string}>;sources?:Evidence[];target_kind?:string;id: string; version: number; clause: string; text: string; source?:string}
export interface Run {
  job?:string;
  id: string; version: number; clause: string; mode: string; status: string; purpose?: string;
  proposal: string; error: string; session?: string;
  evidence: {kind: string; id: string; title: string; text: string}[];
  events: {tool: string; outcome: string}[];
}
export interface Obligation {
  id: string; kind: string; clause: string; source: string; status: string; display_status?: string;
  due: string; deadline?: string; amount?: string; amount_source?:string; after: string; needs_dependency?: boolean; offset: number|null; proof: string;
  receipt_terms?:boolean;mode?:string;next_due?:string;service_end?:string;additional_parents?:string[];
  source_kind?:string; dependency_kind?:string; proof_id?:string;
  history: {period?:string; minutes?:number;received?:string;responded?:string;proof_id?:string;event: string; proof: string; at: string; old_due?:string; new_due?:string}[];
}
export interface Contract {
  online_signing?:{parties:{name:string;at?:string}[]};
  voided?:{reason:string;user:string;at:string;from_status?:string};
  id: string; title: string; party: string; kind: string; our_role?: string; deal_context?: string; skill_id?: string; skill_name?: string; source_file?: SourceFileMeta | null; input_alerts?: InputAlert[]; config: string; demo: boolean;
  created?: string;
  participants?: Partial<Record<Role,string>>;
  status: string; submitted: number|null; rev: number; versions: Version[]; reviews: Review[];
  return_batches?: {id:string;version:number;reviews:string[];owner_edit?:boolean;attachment?:string;retained?:Retained[]}[];
  review_conclusions?: {version:number;at:string;text:string;method?:string;decision?:string;retained?:Retained[]}[];
  empty_plan?:{version:number;at:string;user:string};
  approvals: {accepted_exceptions?:ApprovalIssue[];version: number; at: string; decision?:string; text?:string;name?:string;user?:string}[]; signature: {version: number; proof: string; proof_id?:string; at?:string; method?:string}|null;
  runs: Run[]; obligations: Obligation[]; custom_checks: string[];
  excluded_obligations?:{id:string;kind:string;reason:string}[]; manual_plan_checked?:boolean; agent_intake?:boolean; agent_obligations_imported?:boolean;
  events: {reason?:string;role: Role; event: string; version?: number; at: string; name?:string}[];
}
export interface Analysis {
  config: string; version: number;
  fields: {name:string; clause:string|null; value:string|null}[];
  items: {check: string; version: number; status: string; sources: {id: string; heading: string; excerpt: string}[]}[];
}

export type Job = {id:string; contract:string; version:number; kind:string; status:string; attempts:number; error:string|null;
  result: {audit_meta?:AuditMeta;rule_alerts?:RuleAlert[];rechecks?:Record<string,{assessment:string;quote:string}>;summary_kind?:"excerpt"|"model";summary_sources?:Evidence[];summary_unverified?:boolean;business_facts?:(Evidence & {labels:string[]})[];batch?:string;policy_checked?:boolean;changes?:{manual?:boolean;clause:string;text:string;reviews:string[];sources?:Evidence[];target_kind?:string;policy_sources?:PolicySource[]}[];summary:string; target?:string; proposal?:string; evidence:{id:string; kind:string; title:string; text:string}[];
    issues:{needs_check?:boolean;source?:Evidence;id?:string;issue:string;impact:string;advice:string;clause?:string}[]; calls:{tool:string;outcome:string}[];
    unresolved?:number; extracted?:{source_kind?:string;clause:string;kind:string;quote:string}[]|null; obligations:{id:string;kind:string;clause:string;source:string}[]} | null}
