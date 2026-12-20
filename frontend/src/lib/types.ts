export interface Model {
  name: string
  size: number
  family: string
  parameters: string
}

export interface Options {
  temperature: number
  top_p: number
  num_predict: number
  num_ctx: number
  repeat_penalty: number
  seed: number | null
}

export interface Settings {
  fileTools: boolean
  emailTools: boolean
  driveTools: boolean
  mcpTools: boolean
  endpoint: string
  model: string
  system: string
  history: number
  options: Options
  theme: 'dark' | 'light'
  enterSends: boolean
  showTrace: boolean
  animate: boolean
}

export const defaults: Settings = {
  fileTools: true,
  emailTools: true,
  driveTools: true,
  mcpTools: true,
  endpoint: 'http://127.0.0.1:11434',
  model: 'gpt-oss:20b',
  system: 'You are a helpful assistant. Give clear, accurate and practical answers.',
  history: 10,
  options: { temperature: 0.7, top_p: 0.9, num_predict: 2048, num_ctx: 4096, repeat_penalty: 1.1, seed: null },
  theme: 'dark',
  enterSends: true,
  showTrace: false,
  animate: true,
}

export interface Usage {
  first_token_ms: number
  input_tokens: number | null
  output_tokens: number | null
  tokens_per_second: number | null
  finish_reason: string
}

export interface StoredFile {
  name: string
  size: number
  modified: number
  version: string
}

export interface FileSearch {
  query: string
  direct: boolean
  start: number
  end?: number
  total?: number
  files?: StoredFile[]
}

export interface EmailSummary {
  id: string
  thread_id: string
  sender: string
  subject: string
  date: string
  snippet: string
  unread: boolean
}

export interface EmailDetail extends EmailSummary {
  to: string
  body: string
  truncated: boolean
}

export interface EmailSearch {
  query: string
  direct: boolean
  mode?: 'search' | 'summarize'
  start: number
  end?: number
  total?: number
  emails?: EmailSummary[]
}

export interface EmailDraft {
  to: string
  subject: string
  body: string
  status: 'pending' | 'drafted' | 'sent' | 'discarded'
  draftId?: string
  messageId?: string
}

export interface EmailActionResult {
  id: string
  status: string
  to: string
  subject: string
}

export interface DriveFileCardItem {
  id: string
  name: string
  version: string
  modifiedTime: string
  size: string
}

export interface DriveSearch {
  query: string
  direct: boolean
  mode?: 'search' | 'read'
  start: number
  end?: number
  total?: number
  files?: DriveFileCardItem[]
}

export interface McpToolRun {
  server: string
  tool: string
  label: string
  start: number
  end?: number
  preview?: string
  ok?: boolean
}

export type StreamEvent = { elapsed_ms: number } & (
  | { type: 'accepted'; run_id: string }
  | { type: 'generating' }
  | { type: 'tool_start'; name: 'find_files' | 'find_emails' | 'summarize_emails' | 'draft_email' | 'find_drive_files' | 'read_drive_file' | 'mcp_tool'; query: string; direct: boolean }
  | { type: 'tool_result'; files?: StoredFile[]; drive_files?: DriveFileCardItem[]; emails?: EmailSummary[]; draft?: EmailDraft; mcp_result?: { server: string; tool: string; preview: string; ok: boolean }; total: number }
  | { type: 'delta'; content: string }
  | ({ type: 'done' } & Usage)
  | { type: 'error'; message: string }
)

export interface Attachment { name: string; text: string }
export type Status = 'pending' | 'accepted' | 'generating' | 'streaming' | 'done' | 'stopped' | 'error'

export interface Turn {
  search?: FileSearch
  driveSearch?: DriveSearch
  emailSearch?: EmailSearch
  emailDraft?: EmailDraft
  mcpRun?: McpToolRun
  id: string
  question: string
  file?: Attachment
  answer: string
  model: string
  started: number
  status: Status
  elapsed: number
  historyCount: number
  options: Options
  system?: string
  superseded?: boolean
  runId?: string
  error?: string
  firstToken?: number
  usage?: Usage
}

export interface Conversation { id: string; title: string; turns: Turn[] }
export type Panel = 'config' | 'trace' | null
export type Dialog = 'alerts' | 'integrations' | 'settings' | 'search' | 'history' | 'prompts' | 'system' | 'files' | null
