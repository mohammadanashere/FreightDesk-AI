/**
 * Top status bar showing connection state, office, and controls.
 */
import { useEffect, useState } from 'react';
import { getHealth } from '../../lib/api';
import type { HealthStatus, SessionInfo } from '../../types';

interface StatusBarProps {
  session: SessionInfo | null;
  onNewSession: () => void;
}

export function StatusBar({ session, onNewSession }: StatusBarProps) {
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
    // Refresh every 60 seconds
    const id = setInterval(() => {
      getHealth()
        .then(setHealth)
        .catch(() => setHealth(null));
    }, 60_000);
    return () => clearInterval(id);
  }, []);

  const dbStatus = health?.db_enabled
    ? health.db_connected
      ? { text: 'DB Connected', color: 'bg-green-500' }
      : { text: 'DB Error', color: 'bg-red-500' }
    : { text: 'DB Offline (Demo)', color: 'bg-amber-400' };

  const llmStatus = health?.llm_available
    ? { text: health.llm_provider.split('/')[0], color: 'bg-green-500' }
    : { text: 'AI Unavailable', color: 'bg-red-500' };

  return (
    <header className="bg-slate-800 text-white px-4 py-2 flex items-center justify-between gap-4 flex-shrink-0">
      {/* Brand */}
      <div className="flex items-center gap-2 min-w-0">
        <div className="w-7 h-7 rounded-lg bg-blue-500 flex items-center justify-center flex-shrink-0">
          <span className="text-xs font-bold">FD</span>
        </div>
        <span className="font-semibold text-sm truncate">FreightDesk AI</span>
        {session && (
          <span className="text-slate-400 text-xs hidden sm:inline truncate">
            · {session.userCountry} · {session.userRole}
          </span>
        )}
      </div>

      {/* Status indicators */}
      {health && (
        <div className="flex items-center gap-3 flex-shrink-0">
          <span className="hidden md:flex items-center gap-1.5 text-xs text-slate-300">
            <span className={`w-2 h-2 rounded-full ${dbStatus.color}`} />
            {dbStatus.text}
          </span>
          <span className="hidden md:flex items-center gap-1.5 text-xs text-slate-300">
            <span className={`w-2 h-2 rounded-full ${llmStatus.color}`} />
            {llmStatus.text}
          </span>
        </div>
      )}

      {/* Controls */}
      {session && (
        <button
          onClick={onNewSession}
          className="flex-shrink-0 text-xs text-slate-400 hover:text-white bg-slate-700 hover:bg-slate-600 rounded-lg px-3 py-1 transition-colors"
        >
          New Session
        </button>
      )}
    </header>
  );
}
