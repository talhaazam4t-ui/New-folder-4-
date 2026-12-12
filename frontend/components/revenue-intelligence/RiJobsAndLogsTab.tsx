"use client";

import React, { useState } from "react";
import { ChevronDown, ChevronUp, RotateCcw, XCircle } from "lucide-react";
import { formatShortTimestamp } from "./types";

interface Props {
  jobs: any[];
  agentLogs: any[];
  busy: string | null;
  onCancelJob: (jobId: string) => void;
  onRetryJob: (jobId: string) => void;
}

export function RiJobsAndLogsTab({
  jobs,
  agentLogs,
  busy,
  onCancelJob,
  onRetryJob,
}: Props) {
  const [expandedLogId, setExpandedLogId] = useState<string | null>(null);

  return (
    <div className="space-y-6">
      {/* Background Jobs Queue */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
        <h3 className="text-sm font-bold text-white">
          15-Agent Pipeline Background Jobs ({jobs.length})
        </h3>
        {jobs.length === 0 ? (
          <p className="text-xs text-slate-400">No pipeline jobs recorded yet.</p>
        ) : (
          <div className="divide-y divide-slate-800 text-xs">
            {jobs.map((j) => {
              const canCancel = j.status === "queued" || j.status === "running";
              const canRetry = j.status === "failed" || j.status === "cancelled" || j.status === "completed";
              return (
                <div key={j.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                  <div className="space-y-1 min-w-[240px] flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-white">{j.job_type}</span>
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                          j.status === "completed"
                            ? "bg-emerald-950 text-emerald-300 border border-emerald-700"
                            : j.status === "failed" || j.status === "cancelled"
                            ? "bg-rose-950 text-rose-300 border border-rose-700"
                            : "bg-blue-950 text-blue-300 border border-blue-700"
                        }`}
                      >
                        {j.status}
                      </span>
                      <span className="text-slate-400 font-mono">{j.progress ?? 0}%</span>
                      {j.params?.business_name && (
                        <span className="text-emerald-300 font-semibold">{j.params.business_name}</span>
                      )}
                    </div>
                    <div className="w-full max-w-md h-1.5 rounded bg-slate-800 overflow-hidden">
                      <div
                        className="h-full bg-emerald-500 transition-all"
                        style={{ width: `${Math.min(100, Math.max(0, Number(j.progress || 0)))}%` }}
                      />
                    </div>
                    <div className="text-[11px] text-slate-500">
                      Started: {formatShortTimestamp(j.started_at)} | Finished:{" "}
                      {formatShortTimestamp(j.finished_at)}
                    </div>
                    {j.error && (
                      <div className="text-[11px] text-rose-300 bg-rose-950/40 border border-rose-800/60 rounded px-2 py-1">
                        Error: {j.error}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    {canCancel && (
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => onCancelJob(j.id)}
                        className="px-2.5 py-1 rounded bg-rose-800 hover:bg-rose-700 disabled:opacity-50 text-xs font-bold text-white inline-flex items-center gap-1"
                      >
                        <XCircle className="w-3 h-3" />
                        <span>{busy === `job_cancel_${j.id}` ? "Cancelling..." : "Cancel"}</span>
                      </button>
                    )}
                    {canRetry && (
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => onRetryJob(j.id)}
                        className="px-2.5 py-1 rounded bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-bold text-white inline-flex items-center gap-1"
                      >
                        <RotateCcw className="w-3 h-3" />
                        <span>{busy === `job_retry_${j.id}` ? "Retrying..." : "Retry"}</span>
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Expandable 15-Agent Execution Telemetry Logs */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
        <h3 className="text-sm font-bold text-white">
          15-Agent Execution Telemetry Logs ({agentLogs.length})
        </h3>
        {agentLogs.length === 0 ? (
          <p className="text-xs text-slate-400">No agent telemetry logs recorded yet.</p>
        ) : (
          <div className="max-h-[480px] overflow-y-auto divide-y divide-slate-800 text-xs">
            {agentLogs.map((l) => {
              const isOpen = expandedLogId === l.id;
              return (
                <div key={l.id} className="py-2.5 space-y-2">
                  <button
                    type="button"
                    onClick={() => setExpandedLogId(isOpen ? null : l.id)}
                    className="w-full flex items-center justify-between text-left hover:bg-slate-800/30 rounded px-1 py-0.5"
                  >
                    <div className="flex items-center gap-2">
                      {isOpen ? (
                        <ChevronUp className="w-3.5 h-3.5 text-slate-400" />
                      ) : (
                        <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
                      )}
                      <span className="font-bold text-emerald-400">{l.agent}</span>
                      <span className="text-slate-300">&mdash; {l.status}</span>
                      <span className="text-slate-500">
                        (attempts: {l.attempts}, {l.duration_ms}ms)
                      </span>
                    </div>
                    <span className="text-slate-500">{formatShortTimestamp(l.created_at)}</span>
                  </button>

                  {isOpen && (
                    <div className="ml-5 p-3 rounded bg-slate-950 border border-slate-800 space-y-2 text-[11px]">
                      <div className="text-slate-400">
                        Tokens: <b className="text-slate-200">{l.ai_tokens ?? 0}</b> | Cost:{" "}
                        <b className="text-slate-200">${l.ai_cost_usd ?? 0}</b> | Storage:{" "}
                        <b className="text-slate-200">{l.storage_bytes ?? 0} bytes</b>
                      </div>
                      {l.error && (
                        <div className="text-rose-300 bg-rose-950/40 border border-rose-800/60 p-2 rounded">
                          <b>Error:</b> {l.error}
                        </div>
                      )}
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                        <div>
                          <div className="font-bold text-cyan-300 mb-1">Input Summary</div>
                          <pre className="p-2 rounded bg-slate-900 border border-slate-800 overflow-x-auto text-slate-300">
                            {JSON.stringify(l.input_summary || {}, null, 2)}
                          </pre>
                        </div>
                        <div>
                          <div className="font-bold text-emerald-300 mb-1">Output Summary</div>
                          <pre className="p-2 rounded bg-slate-900 border border-slate-800 overflow-x-auto text-slate-300">
                            {JSON.stringify(l.output_summary || {}, null, 2)}
                          </pre>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
