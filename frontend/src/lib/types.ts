// The JSON that the backend sends. Mirrors backend/app/schemas.py.

export type Role = 'investigator' | 'admin'
export type CaseStatus = 'open' | 'in_review' | 'closed'

export interface User {
  user_id: number
  name: string
  email: string
  role: Role
  is_active: boolean
  must_change_password: boolean
  created_at: string
  last_login_at: string | null
}

export interface Session {
  access_token: string
  expires_in: number
  user: User
}

export interface Case {
  case_id: number
  case_no: string
  title: string
  case_date: string
  status: CaseStatus
  notes: string
  created_at: string
  owner_id: number
  owner_name: string
  descriptions: number
  sketches: number
  final_sketch_id: number | null
  cover_sketch_id: number | null
  can_edit: boolean
}

export interface TimelineEvent {
  time: string
  kind: 'case' | 'description' | 'sketch' | 'refinement' | 'final' | 'report'
  title: string
  text: string
  sketch_ids: number[]
  attribute_id?: number | null
}

export interface Mark {
  type: string
  position: string | null
}
export type AttributeValue = string | string[] | Mark[] | number | null
export type Attributes = Record<string, AttributeValue>

export interface Feature {
  key: string
  label: string
  kind: 'single' | 'multi' | 'marks'
  section: string
  core: boolean
  question: string
  groups: { label: string; values: string[] }[]
}

export interface RefineFeature {
  key: string
  label: string
  fields: string[]
  example: string
  values: string[]
}

export interface Schema {
  features: Feature[]
  mark_types: string[]
  mark_positions: string[]
  age: { min: number; max: number }
  refine_features: RefineFeature[]
}

export interface OutlineLine {
  feature: string
  width: number
  points: [number, number][]
}
export interface Unclear {
  feature: string | null
  words: string
  message: string
}
export interface Evidence {
  feature: string
  value: string
  start: number
  end: number
  text: string
}

export interface CheckedText {
  attributes: Attributes
  missing: string[]
  unclear: Unclear[]
  unused: string[]
  evidence: Evidence[]
  outline: OutlineLine[]
}

export interface AttributeSet {
  attribute_id: number
  description_id: number
  attributes: Attributes
  missing_fields: string[]
  unclear: Unclear[]
  unused: string[]
  evidence: Evidence[]
  origin: 'extracted' | 'approved' | 'refined'
  created_at: string
  description: { description_id: number; case_id: number; text: string; source: 'free_text' | 'form'; created_at: string }
  prompt: string
  negative_prompt: string
}

export interface Job {
  job_id: number
  case_id: number
  kind: 'generate' | 'seed_reuse' | 'inpaint'
  status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
  progress: number
  message: string
  error: string
  jobs_ahead: number
  wait_seconds: number
  total: number
  sketch_ids: number[]
  parent_sketch_id: number | null
  attribute_id: number
  created_at: string
  seconds: number | null
}

export interface Refinement {
  from_sketch_id: number
  from_version: number
  feature: string
  feature_label: string
  instruction: string
  change: string
}

export interface Sketch {
  sketch_id: number
  case_id: number
  version_no: number
  parent_id: number | null
  attribute_id: number
  attributes: Attributes
  prompt: string
  negative_prompt: string
  seed: number
  steps: number
  guidance: number
  method: 'generate' | 'seed_reuse' | 'inpaint'
  settings: { model: string; size: number; front_face_guide: boolean; job_id: number }
  is_final: boolean
  reviewer_notes: string
  created_at: string
  refinement: Refinement | null
}

export interface Comparison {
  versions: Sketch[]
  attributes: { key: string; label: string; values: string[]; different: boolean }[]
}

export interface Report {
  report_id: number
  case_id: number
  sketch_id: number
  version_no: number
  created_at: string
  prepared_by: string
}

export interface WorkerInfo {
  online: boolean
  device: string
  state: string
  waiting: number
  running: number
}

export interface AuditEntry {
  log_id: number
  time: string
  user_name: string
  user_email: string
  action: string
  action_label: string
  target: string
  details: string
}

export interface ModelSettings {
  image_model: string
  image_size: 512 | 768
  num_variants: number
  steps: number
  guidance: number
  front_face_guide: boolean
  updated_at: string
  models: { id: string; label: string; licence: string; note: string; installed: boolean }[]
  guide_installed: boolean
}

export interface Performance {
  worker: WorkerInfo
  jobs: {
    job_id: number
    kind: Job['kind']
    images: number
    size: number
    steps: number
    model: string
    front_face_guide: boolean
    seconds: number
    finished_at: string
  }[]
}
