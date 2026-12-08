/**
 * Initial session setup screen.
 * Collects office/country and optional role before starting the chat.
 * In production this will be replaced by ERP auth token extraction.
 */
import { useState } from 'react';

const OFFICES = [
  { label: 'India (HQ)', value: 'India' },
  { label: 'Chennai', value: 'Chennai' },
  { label: 'Sri Lanka', value: 'Sri Lanka' },
  { label: 'United States', value: 'United States' },
];

const ROLES = [
  'Operations Executive',
  'Booking Executive',
  'Documentation Executive',
  'Sales Executive',
  'Accounts & Finance',
  'Customer Service',
  'Branch Manager',
  'Management',
  'Administrator',
];

interface SessionSetupProps {
  onStart: (country: string, role: string) => void;
  isConnecting: boolean;
}

export function SessionSetup({ onStart, isConnecting }: SessionSetupProps) {
  const [country, setCountry] = useState('India');
  const [role, setRole] = useState('Operations Executive');

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-blue-950 to-slate-900 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md p-8">
        {/* Header */}
        <div className="flex items-center gap-3 mb-6">
          <div className="w-12 h-12 rounded-xl bg-blue-700 flex items-center justify-center shadow">
            <span className="text-white text-xl font-bold">FD</span>
          </div>
          <div>
            <h1 className="text-xl font-semibold text-slate-900">FreightDesk AI</h1>
            <p className="text-sm text-slate-500">ERP Intelligence Assistant</p>
          </div>
        </div>

        <p className="text-sm text-slate-600 mb-6 leading-relaxed">
          Ask questions about bookings, shipments, containers, bills, and customers
          in plain language. Select your office and role to get started.
        </p>

        {/* Office selector */}
        <div className="mb-4">
          <label className="block text-sm font-medium text-slate-700 mb-1.5">
            Office / Country
          </label>
          <select
            value={country}
            onChange={(e) => setCountry(e.target.value)}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm text-slate-900 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          >
            {OFFICES.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>

        {/* Role selector */}
        <div className="mb-6">
          <label className="block text-sm font-medium text-slate-700 mb-1.5">
            Your Role
          </label>
          <select
            value={role}
            onChange={(e) => setRole(e.target.value)}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm text-slate-900 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          >
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>

        {/* Start button */}
        <button
          onClick={() => onStart(country, role)}
          disabled={isConnecting}
          className="w-full bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white font-medium text-sm rounded-xl py-3 transition-colors shadow-sm"
        >
          {isConnecting ? 'Connecting…' : 'Start Conversation'}
        </button>

        <p className="text-xs text-slate-400 text-center mt-4">
          Role-based access is enforced by the system.
          <br />
          Only your authorized data will be shown.
        </p>
      </div>
    </div>
  );
}
