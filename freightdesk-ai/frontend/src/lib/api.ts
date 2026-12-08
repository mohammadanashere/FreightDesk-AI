/**
 * FreightDesk AI API client.
 * All backend calls go through this module.
 */
import type { ApiMessage, HealthStatus } from '../types';

const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';

class ApiError extends Error {
  code: string;
  status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
  }
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  const data = await res.json().catch(() => ({}));

  if (!res.ok) {
    throw new ApiError(
      data?.code ?? 'API_ERROR',
      data?.message ?? data?.detail ?? `HTTP ${res.status}`,
      res.status,
    );
  }

  return data as T;
}

// ── Endpoints ─────────────────────────────────────────────────────────────────

export async function getHealth(): Promise<HealthStatus> {
  return request<HealthStatus>('GET', '/health');
}

export async function createSession(params: {
  userCountry?: string;
  userRole?: string;
  userId?: string;
}): Promise<{ session_id: string; message: string }> {
  return request('POST', '/api/chat/session', {
    user_country: params.userCountry ?? '',
    user_role: params.userRole,
    user_id: params.userId,
  });
}

export async function sendMessage(params: {
  sessionId: string;
  message: string;
}): Promise<ApiMessage> {
  return request<ApiMessage>('POST', '/api/chat/message', {
    session_id: params.sessionId,
    message: params.message,
  });
}

export async function deleteSession(sessionId: string): Promise<void> {
  await request('DELETE', `/api/chat/session/${sessionId}`);
}

export { ApiError };
