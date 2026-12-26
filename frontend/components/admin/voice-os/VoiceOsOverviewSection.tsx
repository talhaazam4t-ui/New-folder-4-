"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Building2,
  CheckCircle2,
  Headphones,
  PhoneCall,
  Radio,
  RefreshCw,
  X,
} from "lucide-react";
import { voiceOsApi } from "@/lib/voice-os/api";
import type {
  VosAdminCallLog,
  VosAdminCallMonitoringResponse,
  VosSystemHealth,
  VosTenantConfig,
} from "@/lib/voice-os/types";

export type VoiceOsSection = "overview" | "tenants" | "prompt_boxes" | "numbers" | "handoff" | "lead_data" | "dialer_qa" | "audit";

export function VoiceOsOverviewSection({
  onNavigateSection,
}: {
  onNavigateSection: (section: VoiceOsSection) => void;
}) {
  const [health, setHealth] = useState<VosSystemHealth | null>(null);
  const [monitoring, setMonitoring] = useState<VosAdminCallMonitoringResponse | null>(null);
  const [tenants, setTenants] = useState<VosTenantConfig[]>([]);
  const [unassignedCount, setUnassignedCount] = useState(0);
  const [pendingHandoffs, setPendingHandoffs] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [selectedCall, setSelectedCall] = useState<VosAdminCallLog | null>(null);

  const loadOverview = useCallback(async () => {
    setRefreshing(true);
    setErrMsg(null);
    try {
      const [h, m, t, n, q] = await Promise.all([
        voiceOsApi.admin.systemHealth(),
        voiceOsApi.admin.callMonitoring(50),
        voiceOsApi.admin.listTenants(),
        voiceOsApi.admin.listNumbers(),
        voiceOsApi.handoff.queue(),
      ]);
      setHealth(h);
      setMonitoring(m);
      setTenants(t.items);
      setUnassignedCount(n.items.filter((num) => !num.tenant_id).length);
      setPendingHandoffs(q.items.filter((item) => item.status === "pending").length);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Failed to load Voice OS metrics");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  const activeTenants = tenants.filter((t) => t.status === "active").length;
  const totalMinutes = tenants.reduce((acc, t) => acc + Number(t.minutes_used || 0), 0);
  const estimatedSipCostUsd = totalMinutes * 0.012;
  const sipTrunk = monitoring?.sip_trunk || health?.sip_trunk;
  const analytics = monitoring?.analytics;
  const alerts = monitoring?.alerts || [];
  const callLogs = monitoring?.calls || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-lg font-bold text-white">Voice OS Live Operations &amp; Call Monitoring</h3>
          <p className="text-xs text-slate-400">
            Real-time health across Supabase, Redis, LiveKit SIP, SignalWire trunk, and tenant fleets.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onNavigateSection("tenants")}
            className="rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition"
          >
            + Provision Tenant
          </button>
          <button
            type="button"
            onClick={() => onNavigateSection("numbers")}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 transition"
          >
            Manage SIP DIDs ({unassignedCount} free)
          </button>
          <button
            type="button"
            onClick={() => onNavigateSection("handoff")}
            className="rounded-lg border border-amber-500/30 bg-amber-500/15 px-3.5 py-2 text-xs font-semibold text-amber-200 hover:bg-amber-500/25 transition"
          >
            Handoff Queue ({pendingHandoffs})
          </button>
          <button
            type="button"
            onClick={() => void loadOverview()}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-60 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {errMsg && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200">
          {errMsg}
        </div>
      )}

      {/* KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-950 p-4">
          <div className="flex items-center justify-between text-slate-400 text-xs font-semibold">
            <span>Active Voice Tenants</span>
            <Building2 className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-white">{activeTenants}</p>
          <p className="text-xs text-slate-500 mt-1">{tenants.length} total provisioned</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950 p-4">
          <div className="flex items-center justify-between text-slate-400 text-xs font-semibold">
            <span>Total Minutes Used</span>
            <PhoneCall className="h-4 w-4 text-blue-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-white">{totalMinutes.toFixed(1)}</p>
          <p className="text-xs text-slate-500 mt-1">Across open-source SIP &amp; WebRTC</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950 p-4">
          <div className="flex items-center justify-between text-slate-400 text-xs font-semibold">
            <span>Est. SIP Cost</span>
            <Activity className="h-4 w-4 text-violet-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-white">${estimatedSipCostUsd.toFixed(2)}</p>
          <p className="text-xs text-slate-500 mt-1">Computed at $0.012 / min</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950 p-4">
          <div className="flex items-center justify-between text-slate-400 text-xs font-semibold">
            <span>Pending Handoffs</span>
            <Headphones className="h-4 w-4 text-rose-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-white">{pendingHandoffs}</p>
          <p className="text-xs text-slate-500 mt-1">{unassignedCount} unassigned DIDs ready</p>
        </div>
      </div>

      {/* Service & SIP Trunk Connectivity */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div className="flex items-center gap-2">
            <Radio className="h-4 w-4 text-emerald-400" />
            <h4 className="text-sm font-bold text-white">Service &amp; SIP Trunk Connectivity</h4>
          </div>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold border ${
              sipTrunk?.ok
                ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                : "bg-rose-500/15 text-rose-300 border-rose-500/30"
            }`}
          >
            {sipTrunk?.ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
            SIP Trunk: {sipTrunk?.ok ? "Connected" : sipTrunk ? "Error" : "Checking..."}
          </span>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {(["supabase", "redis", "livekit"] as const).map((svc) => {
            const state = health?.[svc];
            const ok = Boolean(state?.ok);
            return (
              <div
                key={svc}
                className="rounded-xl border border-slate-800 bg-slate-900/70 p-3.5 flex items-center justify-between gap-2"
              >
                <div className="min-w-0">
                  <p className="text-xs font-bold capitalize text-white">{svc}</p>
                  <p className="text-[11px] text-slate-400 truncate mt-0.5">
                    {state?.detail || (ok ? "Connected" : "Checking...")}
                  </p>
                </div>
                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                    ok ? "bg-emerald-500/20 text-emerald-300" : "bg-amber-500/20 text-amber-300"
                  }`}
                >
                  {ok ? "Healthy" : state?.configured ? "Offline" : "Unconfigured"}
                </span>
              </div>
            );
          })}
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3.5 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-xs font-bold text-white">SIP Trunk (SignalWire)</p>
              <p className="text-[11px] text-slate-400 truncate mt-0.5">
                {sipTrunk?.detail || "Checking trunks..."}
              </p>
            </div>
            <span
              className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                sipTrunk?.ok ? "bg-emerald-500/20 text-emerald-300" : "bg-rose-500/20 text-rose-300"
              }`}
            >
              {sipTrunk?.ok ? "Connected" : sipTrunk ? "Error" : "Checking"}
            </span>
          </div>
        </div>
      </div>

      {/* Call Analytics */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-4">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-blue-400" />
          <h4 className="text-sm font-bold text-white">Call Analytics</h4>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <p className="text-xs font-semibold text-slate-400">Total Calls</p>
            <p className="mt-1 text-2xl font-bold text-white">{analytics?.total_calls ?? 0}</p>
            <p className="text-[11px] text-slate-500 mt-0.5">{analytics?.completed_calls ?? 0} completed</p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <p className="text-xs font-semibold text-slate-400">Average Duration</p>
            <p className="mt-1 text-2xl font-bold text-white">{analytics?.avg_duration_seconds ?? 0}s</p>
            <p className="text-[11px] text-slate-500 mt-0.5">Across completed calls</p>
          </div>
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
            <p className="text-xs font-semibold text-emerald-300">Success Rate</p>
            <p className="mt-1 text-2xl font-bold text-white">{analytics?.success_rate_pct ?? 0}%</p>
            <p className="text-[11px] text-emerald-300/80 mt-0.5">Completed cleanly</p>
          </div>
          <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4">
            <p className="text-xs font-semibold text-rose-300">Failed / Missed Rate</p>
            <p className="mt-1 text-2xl font-bold text-white">{analytics?.failed_rate_pct ?? 0}%</p>
            <p className="text-[11px] text-rose-300/80 mt-0.5">{analytics?.failed_calls ?? 0} failed or unanswered</p>
          </div>
        </div>
      </div>

      {/* Error & Failed Call Alerts */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-rose-400" />
            <h4 className="text-sm font-bold text-white">Error &amp; Failed Call Alerts</h4>
          </div>
          <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs font-semibold text-slate-300">
            {alerts.length} active alerts
          </span>
        </div>
        {alerts.length === 0 ? (
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-xs text-emerald-200">
            No SIP 401/404, TTS timeout, or failed call errors recorded.
          </div>
        ) : (
          <div className="divide-y divide-rose-500/20 rounded-xl border border-rose-500/30 bg-rose-500/5">
            {alerts.slice(0, 10).map((alert) => (
              <div key={alert.call_id} className="p-3.5 flex flex-wrap items-start justify-between gap-2 text-xs">
                <div className="space-y-0.5">
                  <p className="font-bold text-rose-200">
                    {alert.tenant_name} • {alert.direction} ({alert.caller_e164} &rarr; {alert.callee_e164})
                  </p>
                  <p className="text-rose-300/90">{alert.reason}</p>
                </div>
                <div className="text-right">
                  <span className="rounded-full bg-rose-500/20 px-2 py-0.5 font-semibold uppercase text-rose-300">
                    {alert.status}
                  </span>
                  <p className="text-[11px] text-slate-400 mt-1">
                    {new Date(alert.started_at).toLocaleString()}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Live Call Logs */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <PhoneCall className="h-4 w-4 text-emerald-400" />
            <h4 className="text-sm font-bold text-white">Live Call Logs</h4>
          </div>
          <span className="text-xs text-slate-400">Latest {callLogs.length} calls</span>
        </div>
        {callLogs.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-400">
            No Voice OS calls recorded yet. Once inbound or outbound calls arrive, direction, duration, status, and transcript previews appear here.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-900/70 uppercase text-slate-400">
                <tr>
                  <th className="px-3 py-2.5">Tenant &amp; Direction</th>
                  <th className="px-3 py-2.5">Caller &rarr; Callee</th>
                  <th className="px-3 py-2.5">Duration</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Transcript Preview</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {callLogs.map((call) => (
                  <tr key={call.id} onClick={() => setSelectedCall(call)} className="hover:bg-slate-900/60 cursor-pointer transition">
                    <td className="px-3 py-2.5">
                      <p className="font-semibold text-white">{call.tenant_name}</p>
                      <p className="text-[11px] text-slate-400">{call.direction}</p>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-slate-300">
                      {call.caller_e164} &rarr; {call.callee_e164}
                    </td>
                    <td className="px-3 py-2.5 font-semibold text-slate-200">{call.duration_seconds}s</td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          call.status === "completed"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : call.status === "failed"
                            ? "bg-rose-500/20 text-rose-300"
                            : "bg-slate-800 text-slate-300"
                        }`}
                      >
                        {call.status}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 max-w-md truncate text-slate-400" title={call.transcript_preview}>
                      {call.transcript_preview}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Tenant Fleet Quick Controls */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h4 className="text-sm font-bold text-white">Tenant Fleet Quick Controls</h4>
          <button
            type="button"
            onClick={() => onNavigateSection("tenants")}
            className="text-xs font-semibold text-emerald-400 hover:underline"
          >
            Manage All Tenants &rarr;
          </button>
        </div>
        {tenants.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center space-y-2">
            <p className="text-xs text-slate-400">No Voice OS tenants provisioned yet.</p>
            <button
              type="button"
              onClick={() => onNavigateSection("tenants")}
              className="inline-flex rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition"
            >
              + Provision First Tenant
            </button>
          </div>
        ) : (
          <div className="divide-y divide-slate-800/70">
            {tenants.slice(0, 8).map((t) => (
              <div key={t.tenant_id} className="py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div>
                  <p className="font-bold text-white">{t.business_name}</p>
                  <p className="text-slate-400">
                    {t.plan_tier.toUpperCase()} • {t.active_mode.replace("_", " ")} • {Number(t.minutes_used || 0).toFixed(1)}/{t.monthly_minute_limit} mins
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                      t.status === "active" ? "bg-emerald-500/20 text-emerald-300" : "bg-amber-500/20 text-amber-300"
                    }`}
                  >
                    {t.status}
                  </span>
                  <button
                    type="button"
                    onClick={() => onNavigateSection("tenants")}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 font-semibold text-slate-200 hover:bg-slate-800"
                  >
                    Manage
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
      {selectedCall && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
          onClick={() => setSelectedCall(null)}
        >
          <div
            className="w-full max-w-2xl rounded-2xl border border-slate-800 bg-slate-950 p-5 space-y-4 max-h-[80vh] flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div>
                <h4 className="text-sm font-bold text-white">
                  {selectedCall.tenant_name} ? {selectedCall.caller_e164} &rarr; {selectedCall.callee_e164}
                </h4>
                <p className="text-xs text-slate-400">
                  {selectedCall.status.toUpperCase()} ? {selectedCall.duration_seconds}s
                  {selectedCall.amd_result ? ` ? AMD: ${selectedCall.amd_result}` : ""}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedCall(null)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="overflow-y-auto space-y-2.5 pr-1 text-xs">
              {(selectedCall.transcript || []).length === 0 ? (
                <p className="text-slate-400">No transcript turns recorded for this call.</p>
              ) : (
                selectedCall.transcript.map((turn, idx) => (
                  <div
                    key={idx}
                    className={`rounded-xl p-3 ${
                      turn.role === "assistant"
                        ? "bg-emerald-500/10 border border-emerald-500/20 text-emerald-100"
                        : "bg-slate-900 border border-slate-800 text-slate-200"
                    }`}
                  >
                    <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400 mb-1">
                      {turn.role}
                    </p>
                    <p>{turn.content}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
