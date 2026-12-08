/**
 * Individual chat message bubble.
 * Handles: user messages, AI narratives, tables, clarifications, errors.
 */
import type { ChatMessage } from '../../types';
import { DataTable } from '../ui/DataTable';
import { LoadingDots } from '../ui/LoadingDots';
import { StatusBadge } from '../ui/StatusBadge';

// Quick-reply chips for common clarification scenarios
const CLARIFICATION_CHIPS: Record<string, string[]> = {
  customer: ['By Sales Amount', 'By Number of Bookings', 'By Outstanding Balance'],
  month:    ['This Month', 'Last Month', 'This Year'],
  period:   ['This Month', 'Last Month', 'Last 30 Days'],
  default:  ['This Month', 'Last Month', 'This Year'],
};

function getClarificationChips(text: string): string[] {
  const t = text.toLowerCase();
  if (t.includes('customer') || t.includes('client')) return CLARIFICATION_CHIPS.customer;
  if (t.includes('period') || t.includes('month') || t.includes('year'))
    return CLARIFICATION_CHIPS.period;
  return CLARIFICATION_CHIPS.default;
}

interface MessageBubbleProps {
  message: ChatMessage;
  onChipClick?: (text: string) => void;
}

export function MessageBubble({ message, onChipClick }: MessageBubbleProps) {
  const isUser = message.role === 'user';

  if (isUser) {
    return (
      <div className="flex justify-end mb-4">
        <div className="max-w-[70%] bg-blue-600 text-white rounded-2xl rounded-tr-sm px-4 py-2.5 shadow-sm">
          <p className="text-sm leading-relaxed whitespace-pre-wrap">{message.text}</p>
          <p className="text-xs text-blue-200 mt-1 text-right">
            {message.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
          </p>
        </div>
      </div>
    );
  }

  const type = message.type;
  const hasTable = !!message.table?.columns?.length;
  const isClarification = type === 'clarification';

  return (
    <div className="flex gap-3 mb-4">
      {/* Avatar */}
      <div className="flex-shrink-0 w-8 h-8 rounded-full bg-blue-700 flex items-center justify-center shadow-sm">
        <span className="text-white text-xs font-bold">FD</span>
      </div>

      {/* Content */}
      <div className="flex-1 max-w-[85%]">
        <div
          className={`rounded-2xl rounded-tl-sm px-4 py-3 shadow-sm ${
            type === 'error'
              ? 'bg-red-50 border border-red-200'
              : isClarification
                ? 'bg-amber-50 border border-amber-200'
                : 'bg-white border border-slate-200'
          }`}
        >
          {message.isLoading ? (
            <div className="flex items-center gap-2 py-1">
              <LoadingDots />
              <span className="text-sm text-slate-500">Thinking…</span>
            </div>
          ) : (
            <>
              {/* Text */}
              {message.text && (
                <div
                  className={`prose-response text-sm leading-relaxed ${
                    type === 'error'
                      ? 'text-red-700'
                      : isClarification
                        ? 'text-amber-800'
                        : 'text-slate-800'
                  }`}
                >
                  {isClarification && (
                    <span className="font-medium mr-1">Clarification needed:</span>
                  )}
                  {type === 'error' && <span className="mr-1">⚠️</span>}
                  <span className="whitespace-pre-wrap">{message.text}</span>
                </div>
              )}

              {/* Clarification quick-reply chips */}
              {isClarification && onChipClick && (
                <div className="flex flex-wrap gap-2 mt-3">
                  {getClarificationChips(message.text).map((chip) => (
                    <button
                      key={chip}
                      onClick={() => onChipClick(chip)}
                      className="text-xs bg-white hover:bg-amber-100 text-amber-800 border border-amber-300 hover:border-amber-400 rounded-full px-3 py-1 transition-colors"
                    >
                      {chip}
                    </button>
                  ))}
                </div>
              )}

              {/* Table */}
              {hasTable && message.table && <DataTable data={message.table} />}

              {/* Row count + entity badges */}
              {message.metadata?.row_count !== undefined && (
                <div className="mt-2 flex flex-wrap gap-2 items-center">
                  <StatusBadge type="info">
                    {message.metadata.row_count} row{message.metadata.row_count !== 1 ? 's' : ''}
                    {message.metadata.truncated && ' (truncated)'}
                  </StatusBadge>
                  {message.metadata.execution_ms !== undefined && (
                    <StatusBadge type="info">{message.metadata.execution_ms}ms</StatusBadge>
                  )}
                  {message.metadata.entity && (
                    <StatusBadge type="info">{message.metadata.entity}</StatusBadge>
                  )}
                </div>
              )}

              {/* Data caveat */}
              {message.metadata?.data_note && (
                <p className="mt-2 text-xs text-amber-700 bg-amber-50 border border-amber-100 rounded px-2 py-1">
                  {message.metadata.data_note}
                </p>
              )}

              {/* Snapshot note — always shown for AI responses */}
              {(message as any).snapshot_note && (
                <p className="mt-1 text-xs text-slate-400">
                  🕐 {(message as any).snapshot_note}
                </p>
              )}
            </>
          )}
        </div>

        <p className="text-xs text-slate-400 mt-1 ml-1">
          {message.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
        </p>
      </div>
    </div>
  );
}
