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

/** 2D → 3D conversion contract (real local converter, not simulated).
 * Vector sources (dxf/svg) are measured directly; raster sources are measured
 * only from the numbers supplied in the dimension spec. */
export type ConversionSourceFormat = string
export type ConversionOperation = 'extrude' | 'revolve'
export type ConversionUnitOverride = 'mm' | 'cm' | 'm' | 'in' | 'ft'

export interface ConversionDownloads {
  obj: string
  glb: string
  stl: string
}

export interface ConversionResult {
  id: string
  name: string
  source_filename: string
  source_format: ConversionSourceFormat
  operation: ConversionOperation
  status: 'completed'
  source_units: string
  unit_scale_to_mm: number
  source_dimensions_mm: number[]
  output_bbox_mm: [number, number, number]
  declared_dimensions_mm: number[]
  measurement_error_mm: number | null
  depth_mm: number
  profile_count: number
  hole_count: number
  vertex_count: number
  face_count: number
  watertight: boolean
  volume_mm3: number
  warnings: string[]
  created_at: string
  downloads: ConversionDownloads
  /** Inline base64 artifacts for serverless deployments. */
  artifacts_base64?: Record<string, string> | null
}

export interface ConversionLocalConverter {
  status: string
  formats: string[]
  operations: string[]
  exports: string[]
  description: string
}

export interface ConversionProvider {
  key: string
  name: string
  status: string
  kind: string
  description: string
}

export interface ConversionCapabilities {
  local_vector_converter: ConversionLocalConverter
  providers: ConversionProvider[]
}

export interface HandReconstructionResult {
  status: string
  watertight: boolean
  faces: number
  vertices: number
  cleanup?: {
    engine?: string
    watertight?: boolean
    faces?: number
    vertices?: number
    error?: string
  } | null
  hand: {
    engine: string
    detail: string
    sub?: number
    landmarks: number
    handedness: string
    detections: number
    input_images: number
    watertight: boolean
    faces: number
    target_length_mm: number
    forearm_mm?: number
    forearm_max_mm?: number
    forearm_source?: 'photo' | 'estimated' | 'not_visible'
    forearm_cap_ignored?: boolean
    subject?: 'hand' | 'forearm' | string
    body_segment?: string
    age_band?: string
    segment_surface_percent?: number
    hands_excluded?: number
    scale_source?: string
    geometry_fallback?: string | null
    thickness_mm?: number
    silhouette_outline_points?: number
    silhouette_area_px?: number
    visible_side?: 'front' | 'back' | 'both' | 'unknown'
    side_pair?: string
    side_confidence?: string
    opposite_side?: string
    side_note?: string
    nail_votes?: number
    background_masked?: boolean
    paired_views?: boolean
    hidden_side?: 'second-view' | 'untextured-white' | 'not-applicable'
    hidden_uv_bbox?: [number, number, number, number] | null
    pair_note?: string | null
    analysis_mode?: 'manual'
    burn_colour?: {
      severity: 'none' | 'mild' | 'moderate' | 'severe'
      degree_impression?: 'none' | 'first' | 'second' | 'third' | 'indeterminate'
      degree_basis?: string
      dark_neutral_share?: number
      pale_blister_share?: number
      severity_basis: string
      skin_rgb?: number[]
      skin_hsv?: number[]
      flagged_rgb?: number[]
      flagged_hsv?: number[]
      redness_delta?: number
      value_ratio?: number
      saturation_ratio?: number
      hue_shift?: number
      severity_deviation_p85?: number
      severity_core_deviation?: number
      core_delta_e?: number
      erythema_index_core?: number
      erythema_index_skin?: number
      core_rgb?: number[]
      flagged_pixels?: number
    }
    textured?: boolean
    texture_source?: string
    texture_preserves_source_pixels?: boolean
    injury_pixel_ratio?: number
    injury_vertex_ratio?: number
    injury_roi_ratio?: number
    injury_flag?: 'none' | 'possible'
    injury_basis?: string
    injury_confidence?: string
    injury_area_cm2?: number
    injury_visible_area_cm2?: number
    injury_surface_ratio?: number
    observed_surface_fraction?: number
    estimated_surface_fraction?: number
    texture_coverage?: number
    hand_detection_score?: number
    accuracy_percent?: number
    accuracy_basis?: string
    tbsa_illustrative_percent?: number
    tbsa_note?: string
    source_image?: number
    source?: string
    source_format?: string
    unit_scale_mm?: number
    extents_mm?: number[]
    volume_mm3?: number
    texture_size?: [number, number]
    uv_padding_px?: number
    panorama?: {
      tiles_scanned: number
      tile_offset_px: number
      tile_size_px: number[]
      detection_score: number
    }
    video_frames_analysed?: number
    video_hand_detections?: number
    sweep_best_frame_area?: number
  }
  artifacts_base64: { glb: string }
}

export interface BurnAiStatus {
  configured: boolean
  mode: 'ai'
  provider: string
  model: string | null
  base_url: string
  basis: string
  note?: string | null
}

export interface BurnAiResult {
  status?: string
  available?: boolean
  reason?: string | null
  renderer?: string
  views?: string[]
  mode: 'ai'
  provider: string
  model: string | null
  severity: 'none' | 'mild' | 'moderate' | 'severe'
  burn_degree: 'first' | 'second' | 'third' | 'indeterminate'
  confidence: number
  findings: string
  notable_colours: string[]
  agreement: 'agrees' | 'higher' | 'lower' | 'no-manual-result'
  manual_severity?: string | null
  basis: string
}

export interface PhotogrammetryJobAccepted {
  id: string
  status: string
  poll_url: string
}

export interface PhotogrammetryJobStatus {
  id: string
  status: string
  progress: number
  message: string
  error: string | null
  result: PhotogrammetryResult | null
}

export interface PhotogrammetryResult {
  status: string
  watertight: boolean
  faces: number
  vertices: number
  extents_mm: number[]
  volume_mm3: number
  artifacts_base64: { glb: string }
  detail?: {
    quality: string
    resolution: number
    target_faces: number | null
    image_max_dim: number
    cpu_count: number
    memory_gb: number
    elapsed_seconds: number
    source_images: number
  }
  cleanup?: {
    engine: string
    watertight?: boolean
    faces?: number
    vertices?: number
    error?: string
  } | null
  object?: {
    engine: string
    subject: string
    detail: string
    watertight: boolean
    faces: number
    vertices: number
    target_length_mm: number
    scale_source: string
    depth_source: string
    silhouette_area_px: number
    volume_resolution: number[]
    thickness_mm: number
    input_images: number
    source_image: number
    visible_side?: string
    side_confidence?: string
    opposite_side?: string
    side_note?: string
    textured?: boolean
    texture_source?: string
    texture_preserves_source_pixels?: boolean
    background_masked?: boolean
    injury_flag?: string
    injury_area_cm2?: number
    injury_visible_area_cm2?: number
    accuracy_percent?: number
    accuracy_basis?: string
  }
}

export interface TracePreview {
  outer: number[][]
  holes: number[][][]
  warnings: string[]
}

export interface ConversionJobAccepted {
  id: string
  status: string
  poll_url: string
  result?: ConversionResult | null
}

export interface ConversionJobStatus {
  id: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  error: string | null
  result: ConversionResult | null
  progress: number
  stage: string
  message: string
}

export interface ConvertDrawingRequest {
  file: File
  operation: ConversionOperation
  depth_mm: number
  unit_override?: ConversionUnitOverride | ''
  name?: string
  /** JSON dimension spec for raster images; ignored for DXF/SVG. */
  spec?: string
  /** Trace the real outline from raster pixels instead of using a spec polygon. */
  trace?: boolean
  /** Overall drawing dimensions read from the image; required with trace. */
  width_mm?: number
  height_mm?: number
  /** Use image pixels as mm when no printed dimensions are available. */
  auto_scale?: boolean
  /** Use Gemini Vision to read the outline instead of local tracing. */
  vision?: boolean
  /** Optional crop box in percent of the image: x, y, width, height. */
  crop?: { x: number; y: number; width: number; height: number }
  /** Regions to whiten before tracing, in percent: x, y, width, height. */
  eraseBoxes?: Array<{ x: number; y: number; width: number; height: number }>
}
