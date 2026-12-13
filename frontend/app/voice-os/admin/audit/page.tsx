"use client";

import React, { useEffect, useState } from "react";
import { Shield } from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosAuditLog } from "@/lib/voice-os/types";

export default function VoiceOsAdminAuditPage() {
  const { user } = useVoiceOsAuth();
  const [logs, setLogs] = useState<VosAuditLog[]>([]);
  const [actionFilter, setActionFilter] = useState("");

  useEffect(() => {
    if (!user?.is_super_admin) return;
    void voiceOsApi.admin.listAuditLogs().then((res) => setLogs(res.items)).catch(() => undefined);
  }, [user]);

  const filtered = logs.filter((l) =>
    l.action.toLowerCase().includes(actionFilter.toLowerCase()) ||
    l.target_table.toLowerCase().includes(actionFilter.toLowerCase())
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Shield className="h-5 w-5 text-slate-700" />
          <h2 className="text-2xl font-bold text-slate-900">Immutable Audit Logs</h2>
        </div>
        <input
          type="text"
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter action or table..."
          className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
        />
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b text-slate-500 uppercase">
            <tr>
              <th className="px-4 py-3">Timestamp</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Target Table</th>
              <th className="px-4 py-3">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                  No audit events recorded yet.
                </td>
              </tr>
            ) : (
              filtered.map((item) => (
                <tr key={item.id}>
                  <td className="px-4 py-2.5 text-slate-500 whitespace-nowrap">
                    {new Date(item.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2.5 font-mono font-semibold text-slate-900">{item.action}</td>
                  <td className="px-4 py-2.5 font-mono text-slate-600">{item.target_table}</td>
                  <td className="px-4 py-2.5 font-mono text-slate-600 max-w-md truncate">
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
