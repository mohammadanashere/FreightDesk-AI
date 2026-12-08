/**
 * Main chat window.
 * Contains the message list and input bar.
 * Auto-scrolls to the latest message.
 */
import { useEffect, useRef } from 'react';
import type { ChatMessage } from '../../types';
import { ChatInput } from './ChatInput';
import { MessageBubble } from './MessageBubble';

interface ChatPanelProps {
  messages: ChatMessage[];
  onSend: (text: string) => void;
  isSending: boolean;
  error: string | null;
}

const EXAMPLE_QUESTIONS = [
  { icon: '📦', label: 'Booking', text: 'What is the current status of a booking?' },
  { icon: '🚢', label: 'Job', text: 'Show all information related to a job.' },
  { icon: '📋', label: 'Container', text: 'What containers are on booking BK001234?' },
  { icon: '💰', label: 'Sales', text: 'What are the total sales for this month?' },
  { icon: '⏳', label: 'Outstanding', text: 'Which customers have outstanding payments?' },
  { icon: '📄', label: 'Documents', text: 'Which shipments have missing HBL or MBL?' },
];

function EmptyState({ onSend }: { onSend: (text: string) => void }) {
  return (
    <div className="flex flex-col items-center justify-center h-full text-center px-6 py-8">
      <div className="w-16 h-16 rounded-2xl bg-blue-700 flex items-center justify-center mb-4 shadow-lg">
        <span className="text-white text-2xl font-bold">FD</span>
      </div>
      <h2 className="text-xl font-semibold text-slate-800 mb-1">FreightDesk AI</h2>
      <p className="text-sm text-slate-500 max-w-sm leading-relaxed mb-6">
        Ask me anything about your bookings, shipments, containers, bills, or customers.
      </p>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 w-full max-w-lg">
        {EXAMPLE_QUESTIONS.map((q) => (
          <button
            key={q.text}
            onClick={() => onSend(q.text)}
            className="text-left bg-white border border-slate-200 hover:border-blue-300 hover:bg-blue-50 rounded-xl p-3 transition-colors shadow-sm group"
          >
            <span className="text-lg block mb-1">{q.icon}</span>
            <span className="text-xs font-medium text-blue-700 block mb-0.5">{q.label}</span>
            <span className="text-xs text-slate-600 leading-snug">{q.text}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

export function ChatPanel({ messages, onSend, isSending, error }: ChatPanelProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const hasMessages = messages.length > 0;

  return (
    <div className="flex flex-col h-full">
      {/* Message list */}
      <div className="flex-1 overflow-y-auto scrollbar-thin px-4 py-4">
        {hasMessages ? (
          <>
            {messages.map((msg) => (
              <MessageBubble key={msg.id} message={msg} onChipClick={onSend} />
            ))}
            {error && !isSending && (
              <p className="text-xs text-red-500 text-center mt-2 mb-1">{error}</p>
            )}
          </>
        ) : (
          <EmptyState onSend={onSend} />
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <ChatInput onSend={onSend} disabled={isSending} />
    </div>
  );
}
