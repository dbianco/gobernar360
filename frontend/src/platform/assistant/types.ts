export type ReportState = 'none' | 'generating' | 'ready' | 'failed'

export interface Report {
  state: ReportState
  day: string
  diagnosis: string
  generated_at: string | null
  regenerations_left: number
  regenerations_cap: number
  // The municipality changed its prompt after the report was made.
  outdated: boolean
  dashboards: string[]
  // A reason code when the report failed.
  error: string
}

export interface AssistantStatus {
  available: boolean
}

export interface Message {
  id: string
  role: 'user' | 'assistant'
  text: string
  state: 'pending' | 'ready' | 'failed'
  created_at: string
}

export interface Conversation {
  id: string
  title: string
  // The report it is about was replaced or is of another day: it can be read, not written.
  outdated: boolean
  messages: Message[]
}

export interface ConversationItem {
  id: string
  title: string
  created_at: string
  outdated: boolean
  messages: number
}

/** What a municipality's administrators set of the assistant. */
export interface AiSettings {
  // A token is loaded, the operator allows it and it is switched on.
  available: boolean
  enabled: boolean
  allowed: boolean
  token_loaded: boolean
  prompt: string
  prompt_version: number
}

export const PROMPT_MAX = 5000
export const CAP_MAX = 1000

export interface AiInstallation {
  token_loaded: boolean
  model: string
  regenerations_per_day: number
  messages_per_user_day: number
  messages_per_municipality_day: number
}

export interface AiUsage {
  reports: number
  messages: number
  input_tokens: number
  output_tokens: number
}

/** What the operator decides for one municipality: null is the installation's value. */
export interface AiMunicipality {
  allowed: boolean
  regenerations_per_day: number | null
  messages_per_user_day: number | null
  messages_per_municipality_day: number | null
  usage: AiUsage
}
