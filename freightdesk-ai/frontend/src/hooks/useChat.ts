/**
 * Core chat hook.
 * Manages session lifecycle, message history, and API calls.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { createSession, deleteSession, sendMessage } from '../lib/api';
import type { ChatMessage, SessionInfo } from '../types';

function generateId() {
  return `msg-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function loadingMessage(): ChatMessage {
  return {
    id: generateId(),
    role: 'assistant',
    text: '',
    isLoading: true,
    timestamp: new Date(),
  };
}

export function useChat(initialCountry = '') {
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isConnecting, setIsConnecting] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sessionRef = useRef<SessionInfo | null>(null);

  // Keep ref in sync with state for use inside callbacks
  useEffect(() => {
    sessionRef.current = session;
  }, [session]);

  const startSession = useCallback(
    async (country: string = initialCountry, role?: string) => {
      setIsConnecting(true);
      setError(null);
      try {
        const res = await createSession({ userCountry: country, userRole: role });
        const info: SessionInfo = {
          sessionId: res.session_id,
          userCountry: country,
          userRole: role,
        };
        setSession(info);
        setMessages([
          {
            id: generateId(),
            role: 'assistant',
            text: res.message,
            type: 'narrative',
            timestamp: new Date(),
          },
        ]);
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : 'Failed to connect.');
      } finally {
        setIsConnecting(false);
      }
    },
    [initialCountry],
  );

  const send = useCallback(async (text: string) => {
    const currentSession = sessionRef.current;
    if (!currentSession || isSending) return;

    const userMessage: ChatMessage = {
      id: generateId(),
      role: 'user',
      text,
      timestamp: new Date(),
    };

    const placeholder = loadingMessage();

    setMessages((prev) => [...prev, userMessage, placeholder]);
    setIsSending(true);
    setError(null);

    try {
      const response = await sendMessage({
        sessionId: currentSession.sessionId,
        message: text,
      });

      const assistantMessage: ChatMessage = {
        id: generateId(),
        role: 'assistant',
        text: response.text,
        type: response.type,
        table: response.table,
        metadata: response.metadata,
        snapshot_note: response.snapshot_note,
        timestamp: new Date(),
      };

      setMessages((prev) =>
        prev.map((m) => (m.id === placeholder.id ? assistantMessage : m)),
      );
    } catch (err: unknown) {
      const errorText =
        err instanceof Error ? err.message : 'An error occurred. Please try again.';
      setError(errorText);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === placeholder.id
            ? { ...m, isLoading: false, text: errorText, type: 'error' as const }
            : m,
        ),
      );
    } finally {
      setIsSending(false);
    }
  }, [isSending]);

  const clearSession = useCallback(async () => {
    if (sessionRef.current) {
      try {
        await deleteSession(sessionRef.current.sessionId);
      } catch {
        // Ignore cleanup errors
      }
    }
    setSession(null);
    setMessages([]);
    setError(null);
  }, []);

  return {
    session,
    messages,
    isConnecting,
    isSending,
    error,
    startSession,
    send,
    clearSession,
  };
}
