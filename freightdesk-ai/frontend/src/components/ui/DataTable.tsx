/**
 * Responsive data table for query results.
 * - Horizontal scroll for wide tables
 * - Copy as CSV button
 * - Row count header
 */
import { useState } from 'react';
import type { TablePayload } from '../../types';

interface DataTableProps {
  data: TablePayload;
}

function formatCell(value: unknown): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'object') return JSON.stringify(value);
  const str = String(value);
  if (/^\d{4}-\d{2}-\d{2}T/.test(str)) {
    try { return new Date(str).toLocaleString(); } catch { return str; }
  }
  return str;
}

function rowsToCsv(columns: string[], rows: Record<string, unknown>[]): string {
  const escape = (v: unknown) => {
    const s = formatCell(v).replace(/"/g, '""');
    return s.includes(',') || s.includes('"') || s.includes('\n') ? `"${s}"` : s;
  };
  const header = columns.map(escape).join(',');
  const body = rows.map(r => columns.map(c => escape(r[c])).join(',')).join('\n');
  return header + '\n' + body;
}

export function DataTable({ data }: DataTableProps) {
  const [copied, setCopied] = useState(false);

  if (!data.rows.length) {
    return <p className="text-sm text-slate-500 italic mt-2">No records to display.</p>;
  }

  async function handleCopy() {
    const csv = rowsToCsv(data.columns, data.rows);
    await navigator.clipboard.writeText(csv);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className="mt-3">
      {/* Toolbar */}
      <div className="flex items-center justify-between mb-1 px-1">
        <span className="text-xs text-slate-500">
          {data.rows.length} record{data.rows.length !== 1 ? 's' : ''}
        </span>
        <button
          onClick={handleCopy}
          className="text-xs text-slate-500 hover:text-blue-600 border border-slate-200 hover:border-blue-300 rounded px-2 py-0.5 transition-colors"
        >
          {copied ? '✓ Copied' : 'Copy CSV'}
        </button>
      </div>

      {/* Table */}
      <div className="overflow-x-auto rounded-lg border border-slate-200 scrollbar-thin">
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr className="bg-slate-700 text-white">
              {data.columns.map((col) => (
                <th
                  key={col}
                  className="px-3 py-2 text-left font-medium whitespace-nowrap text-xs uppercase tracking-wide"
                >
                  {col.replace(/([A-Z])/g, ' $1').trim()}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row, i) => (
              <tr
                key={i}
                className={`border-t border-slate-100 hover:bg-blue-50 transition-colors ${
                  i % 2 === 0 ? 'bg-white' : 'bg-slate-50'
                }`}
              >
                {data.columns.map((col) => (
                  <td
                    key={col}
                    className="px-3 py-2 whitespace-nowrap text-slate-700 max-w-xs overflow-hidden text-ellipsis"
                    title={formatCell(row[col])}
                  >
                    {formatCell(row[col])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
