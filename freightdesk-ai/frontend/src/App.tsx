/**
 * Root application component.
 * Manages the session lifecycle: setup screen → chat window.
 */
import { ChatPanel } from './components/chat/ChatPanel';
import { SessionSetup } from './components/chat/SessionSetup';
import { StatusBar } from './components/chat/StatusBar';
import { useChat } from './hooks/useChat';

export default function App() {
  const { session, messages, isConnecting, isSending, error, startSession, send, clearSession } =
    useChat();

  return (
    <div className="flex flex-col h-screen bg-slate-50">
      {/* Top bar — always visible */}
      <StatusBar session={session} onNewSession={clearSession} />

      {/* Main content */}
      <main className="flex-1 overflow-hidden">
        {!session ? (
          // ── Setup screen ──────────────────────────────────────────────────
          <SessionSetup onStart={startSession} isConnecting={isConnecting} />
        ) : (
          // ── Chat window ───────────────────────────────────────────────────
          <div className="h-full max-w-4xl mx-auto w-full flex flex-col border-x border-slate-200 bg-white shadow-sm">
            <ChatPanel
              messages={messages}
              onSend={send}
              isSending={isSending}
              error={error}
            />
          </div>
        )}
      </main>
    </div>
  );
}
