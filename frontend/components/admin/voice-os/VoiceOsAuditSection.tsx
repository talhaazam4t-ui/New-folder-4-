"use client";

import React, { useEffect, useState } from "react";
import { Shield } from "lucide-react";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosAuditLog } from "@/lib/voice-os/types";

export function VoiceOsAuditSection() {
  const [logs, setLogs] = useState<VosAuditLog[]>([]);
  const [actionFilter, setActionFilter] = useState("");

  useEffect(() => {
    void voiceOsApi.admin
      .listAuditLogs()
      .then((res) => setLogs(res.items))
      .catch(() => undefined);
  }, []);

  const filtered = logs.filter(
    (l) =>
      l.action.toLowerCase().includes(actionFilter.toLowerCase()) ||
      l.target_table.toLowerCase().includes(actionFilter.toLowerCase())
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Shield className="h-5 w-5 text-emerald-400" />
          <h3 className="text-lg font-bold text-white">Voice OS Immutable Audit Logs</h3>
        </div>
        <input
          type="text"
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter action or table..."
          className="rounded-lg border border-slate-800 bg-slate-950 text-white px-3 py-2 text-xs placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
        />
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-950 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-900/70 border-b border-slate-800 text-slate-400 uppercase">
            <tr>
              <th className="px-4 py-3">Timestamp</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Target Table</th>
              <th className="px-4 py-3">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                  No Voice OS audit events recorded yet.
                </td>
              </tr>
            ) : (
              filtered.map((item) => (
                <tr key={item.id} className="hover:bg-slate-900/40">
                  <td className="px-4 py-2.5 text-slate-400 whitespace-nowrap">
                    {new Date(item.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2.5 font-mono font-semibold text-emerald-300">{item.action}</td>
                  <td className="px-4 py-2.5 font-mono text-slate-300">{item.target_table}</td>
                  <td className="px-4 py-2.5 font-mono text-slate-400 max-w-md truncate">
                    {JSON.stringify(item.details)}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
