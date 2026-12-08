// Core API types — mirrors the backend Pydantic models

export type MessageType =
  | 'table'
  | 'summary'
  | 'single_value'
  | 'narrative'
  | 'clarification'
  | 'error';

export interface TablePayload {
  columns: string[];
  rows: Record<string, unknown>[];
}

export interface MessageMetadata {
  entity?: string;
  intent?: string;
  row_count?: number;
  truncated?: boolean;
  execution_ms?: number;
  data_note?: string;
}

export interface ApiMessage {
  type: MessageType;
  text: string;
  table?: TablePayload | null;
  metadata?: MessageMetadata;
  snapshot_note?: string;
  session_id: string;
}

// Local UI state types
export type SenderRole = 'user' | 'assistant' | 'system';

export interface ChatMessage {
  id: string;
  role: SenderRole;
  text: string;
  type?: MessageType;
  table?: TablePayload | null;
  metadata?: MessageMetadata;
  snapshot_note?: string;
  timestamp: Date;
  isLoading?: boolean;
}

export interface SessionInfo {
  sessionId: string;
  userCountry: string;
  userRole?: string;
}

export interface HealthStatus {
  status: string;
  environment: string;
  db_enabled: boolean;
  db_connected: boolean;
  llm_provider: string;
  llm_available: boolean;
  entities_loaded: number;
  approved_views: number;
  active_sessions: number;
}
