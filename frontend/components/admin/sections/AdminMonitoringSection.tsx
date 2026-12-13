"use client";

import React from "react";
import { Activity, ShieldAlert } from "lucide-react";

export function AdminMonitoringSection({ ops }: { ops: any }) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-white flex items-center gap-2">
            <Activity className="h-4 w-4 text-emerald-400" />
            AI Model Usage &amp; Token Cost Telemetry
          </h2>
          <span className="font-mono text-xs text-emerald-400">
            Total: ${(ops?.ai_agents?.total_ai_cost_usd || 0).toFixed(4)}
          </span>
        </div>
        <div className="space-y-2 max-h-[28rem] overflow-y-auto">
          {(ops?.monitoring?.usage_records || []).length === 0 ? (
            <p className="text-xs text-slate-500 italic py-4">No model consumption recorded yet.</p>
          ) : (
            (ops?.monitoring?.usage_records || []).map((u: any) => (
              <div
                key={u.id}
                className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900 p-3 text-xs"
              >
                <div>
                  <p className="font-mono font-bold text-white">{u.model}</p>
                  <p className="text-[10px] text-slate-400">
                    In: {u.input_tokens} • Out: {u.output_tokens} tokens
                  </p>
                </div>
                <span className="font-mono text-emerald-400">${u.estimated_cost?.toFixed(6) || "0.000000"}</span>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-white flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-emerald-400" />
            Immutable Platform Audit Logs
          </h2>
          <span className="text-xs text-slate-400 font-mono">
            {ops?.monitoring?.audit_logs?.length || 0} Events
          </span>
        </div>
        <div className="space-y-2 max-h-[28rem] overflow-y-auto">
          {(ops?.monitoring?.audit_logs || []).length === 0 ? (
            <p className="text-xs text-slate-500 italic py-4">No audit events recorded yet.</p>
          ) : (
            (ops?.monitoring?.audit_logs || []).map((al: any) => {
              const isActivation = al.action.includes("activated") || al.action.includes("approved");
              const isSuspension = al.action.includes("suspended") || al.action.includes("revoked");
              return (
                <div
                  key={al.id}
                  className="flex items-start justify-between rounded-lg border border-slate-800 bg-slate-900 p-3 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase font-mono ${
                          isActivation
                            ? "bg-emerald-500/20 text-emerald-300"
                            : isSuspension
                            ? "bg-red-500/20 text-red-300"
                            : "bg-slate-800 text-slate-300"
                        }`}
                      >
                        {al.action}
                      </span>
                      <span className="text-[10px] text-slate-400">by {al.actor_type}</span>
                    </div>
                    <p className="text-[10px] text-slate-400 font-mono">
                      Resource: {al.resource_type}
                      {al.metadata ? ` • ${JSON.stringify(al.metadata)}` : ""}
                    </p>
                  </div>
                  <span className="text-[10px] text-slate-500 whitespace-nowrap ml-2">
                    {al.created_at ? new Date(al.created_at).toLocaleString() : ""}
                  </span>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
