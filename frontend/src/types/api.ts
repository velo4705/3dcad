/** Wire types mirrored from the FastAPI backend. All content is synthetic demo data. */

export interface HealthResponse {
  status: string
  app: string
  version: string
  mode: string
}

export interface ActivityItem {
  id: string
  type: string
  title: string
  timestamp: string
}

export interface StatusCount {
  status: string
  count: number
}

export interface RecentRun {
  id: string
  query: string
  asset_id: string | null
  created_at: string
  status: string
}

export interface DashboardResponse {
  total_assets: number
  assets_needing_attention: number
  open_work_orders: number
  indexed_documents: number
  recent_activity: ActivityItem[]
  status_breakdown: StatusCount[]
  recent_runs: RecentRun[]
}

export interface Asset {
  id: string
  name: string
  category: string
  plant: string
  location: string
  manufacturer: string
  model: string
  serial_number: string
  criticality: string
  status: string
  description: string
  created_at: string
}

export interface Component {
  id: string
  asset_id: string
  name: string
  type: string
  description: string
  parent_id: string | null
  bom_part_number: string
  supplier: string
  criticality: string
  maintenance_notes: string
  model_node_id: string
}

export interface KnowledgeDocument {
  id: string
  title: string
  doc_type: string
  asset_applicability: string[]
  upload_date: string
  ingestion_status: string
  source_name: string
  chunk_count: number
}

export interface SearchResult {
  document_id: string
  document_title: string
  chunk_id: string
  text: string
  page: number | null
  section: string | null
  score: number
  source_ref: string
}

export interface AgentStep {
  id: string
  run_id: string
  agent_name: string
  status: string
  input_summary: string
  output_summary: string
  sources: string[]
  duration_ms: number
  duration_is_simulated: boolean
}

export interface Citation {
  chunk_id: string
  document_title: string
  page: number | null
  section: string | null
  quote: string
}

export interface AnswerTypeBreakdown {
  sourced_facts: string[]
  diagnostic_hypotheses: string[]
  suggested_actions: string[]
}

export interface CopilotResponse {
  run_id: string
  answer: string
  mode: 'local-demo' | 'azure'
  context: {
    asset: Asset | null
    component: Component | null
    sources: SearchResult[]
  }
  citations: Citation[]
  suggested_followups: string[]
  steps: AgentStep[]
  answer_type_breakdown: AnswerTypeBreakdown
}

export interface WorkOrderHistory {
  id: string
  action: string
  comment: string
  actor: string
  timestamp: string
}

export interface WorkOrder {
  id: string
  title: string
  description: string
  asset_id: string
  component_id: string | null
  priority: string
  requested_date: string
  status: string
  evidence_refs: string[]
  created_at: string
  updated_at: string
  history: WorkOrderHistory[]
}

export type AssetJobStatus =
  | 'Submitted'
  | 'Preparing'
  | 'Awaiting Review'
  | 'Reviewed'
  | 'Failed'

export interface AssetJob {
  id: string
  asset_name: string
  asset_type: string
  plant: string
  description: string
  source_notes: string
  status: AssetJobStatus
  created_at: string
  image_names: string[]
  task_prompt: string
}

export type IntegrationStatus =
  | 'mock_connected'
  | 'configured'
  | 'not_configured'
  | 'local'

export type IntegrationKind = 'mock' | 'real' | 'optional' | 'local'

export interface Integration {
  key: string
  name: string
  status: IntegrationStatus
  kind: IntegrationKind
  description: string
  details: Record<string, unknown>
}

/** Request payloads (kept here so hooks and pages share one vocabulary). */
export interface CopilotChatRequest {
  message: string
  asset_id: string | null
  component_id: string | null
  include_workflow: boolean
}

export interface KnowledgeSearchRequest {
  query: string
  asset_id: string | null
  top_k: number
}

export interface CreateWorkOrderRequest {
  title: string
  description: string
  asset_id: string
  component_id: string | null
  priority: string
  requested_date: string
  evidence_refs: string[]
}
