"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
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
} from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { voiceOsApi } from "@/lib/voice-os/api";
import type {
  VosAdminCallMonitoringResponse,
  VosSystemHealth,
  VosTenantConfig,
} from "@/lib/voice-os/types";

export default function VoiceOsAdminOverviewPage() {
  const { user } = useVoiceOsAuth();
  const [health, setHealth] = useState<VosSystemHealth | null>(null);
  const [monitoring, setMonitoring] = useState<VosAdminCallMonitoringResponse | null>(null);
  const [tenants, setTenants] = useState<VosTenantConfig[]>([]);
  const [unassignedCount, setUnassignedCount] = useState(0);
  const [pendingHandoffs, setPendingHandoffs] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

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
      setErrMsg(err instanceof Error ? err.message : "Failed to load system metrics");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    if (!user?.is_super_admin) return;
    void loadOverview();
  }, [user, loadOverview]);

  if (user && !user.is_super_admin) {
    return (
      <div className="rounded-2xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-900">
        Super Admin permissions are required to view this page.
      </div>
    );
  }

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
          <h2 className="text-2xl font-bold text-slate-900">Voice OS Platform Overview</h2>
          <p className="text-sm text-slate-600">Real-time health across Supabase, Redis, LiveKit SIP, and tenant fleets.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/voice-os/admin/tenants"
            className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition"
          >
            + Provision Tenant
          </Link>
          <Link
            href="/voice-os/admin/numbers"
            className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
          >
            Manage SIP DIDs ({unassignedCount} free)
          </Link>
          <Link
            href="/voice-os/admin/handoff"
            className="rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 transition"
          >
            Handoff Queue ({pendingHandoffs})
          </Link>
          <Link
            href="/voice-os/admin/audit"
            className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
          >
            Audit Logs
          </Link>
          <Link
            href="/admin"
            className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 transition"
          >
            Main Admin
          </Link>
          <button
            type="button"
            onClick={() => void loadOverview()}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {errMsg && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{errMsg}</div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
            <span>Active Tenants</span>
            <Building2 className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">{activeTenants}</p>
          <p className="text-xs text-slate-500 mt-1">{tenants.length} total provisioned</p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
            <span>Total Minutes Used</span>
            <PhoneCall className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">{totalMinutes.toFixed(1)}</p>
          <p className="text-xs text-slate-500 mt-1">Across open-source SIP trunks</p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
            <span>Est. SIP Cost</span>
            <Activity className="h-4 w-4 text-violet-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">${estimatedSipCostUsd.toFixed(2)}</p>
          <p className="text-xs text-slate-500 mt-1">Computed at $0.012 / min</p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
            <span>Pending Handoffs</span>
            <Headphones className="h-4 w-4 text-rose-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">{pendingHandoffs}</p>
          <p className="text-xs text-slate-500 mt-1">{unassignedCount} unassigned DIDs ready</p>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div className="flex items-center gap-2">
            <Radio className="h-4 w-4 text-emerald-600" />
            <h3 className="text-base font-bold text-slate-900">Service & SIP Trunk Connectivity</h3>
          </div>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
              sipTrunk?.ok ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"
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
              <div key={svc} className="rounded-xl border border-slate-200 p-4 flex items-center justify-between">
                <div>
                  <p className="text-sm font-semibold capitalize text-slate-900">{svc}</p>
                  <p className="text-xs text-slate-500 mt-0.5">{state?.detail || (ok ? "Connected" : "Checking...")}</p>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                    ok ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                  }`}
                >
                  {ok ? "Healthy" : state?.configured ? "Offline" : "Unconfigured"}
                </span>
              </div>
            );
          })}
          <div className="rounded-xl border border-slate-200 p-4 flex items-center justify-between">
            <div>
              <p className="text-sm font-semibold text-slate-900">SIP Trunk (SignalWire)</p>
              <p className="text-xs text-slate-500 mt-0.5">{sipTrunk?.detail || "Checking trunks..."}</p>
            </div>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                sipTrunk?.ok ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"
              }`}
            >
              {sipTrunk?.ok ? "Connected" : sipTrunk ? "Error" : "Checking"}
            </span>
          </div>
        </div>
      </div>

      {/* Basic Call Analytics */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-blue-600" />
          <h3 className="text-base font-bold text-slate-900">Basic Call Analytics</h3>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-4">
            <p className="text-xs font-semibold text-slate-500">Total Calls</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{analytics?.total_calls ?? 0}</p>
            <p className="text-xs text-slate-500 mt-0.5">{analytics?.completed_calls ?? 0} completed</p>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-4">
            <p className="text-xs font-semibold text-slate-500">Average Duration</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{analytics?.avg_duration_seconds ?? 0}s</p>
            <p className="text-xs text-slate-500 mt-0.5">Across completed calls</p>
          </div>
          <div className="rounded-xl border border-emerald-100 bg-emerald-50/60 p-4">
            <p className="text-xs font-semibold text-emerald-700">Success Rate</p>
            <p className="mt-1 text-2xl font-bold text-emerald-900">{analytics?.success_rate_pct ?? 0}%</p>
            <p className="text-xs text-emerald-700 mt-0.5">Completed cleanly</p>
          </div>
          <div className="rounded-xl border border-rose-100 bg-rose-50/60 p-4">
            <p className="text-xs font-semibold text-rose-700">Failed / Missed Rate</p>
            <p className="mt-1 text-2xl font-bold text-rose-900">{analytics?.failed_rate_pct ?? 0}%</p>
            <p className="text-xs text-rose-700 mt-0.5">{analytics?.failed_calls ?? 0} failed or unanswered</p>
          </div>
        </div>
      </div>

      {/* Error & Failed Call Alerts */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-rose-600" />
            <h3 className="text-base font-bold text-slate-900">Error & Failed Call Alerts</h3>
          </div>
          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
            {alerts.length} active alerts
          </span>
        </div>
        {alerts.length === 0 ? (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 text-xs text-emerald-800">
            No SIP 401/404, TTS timeout, or failed call errors recorded.
          </div>
        ) : (
          <div className="divide-y divide-rose-100 rounded-xl border border-rose-200 bg-rose-50/40">
            {alerts.slice(0, 10).map((alert) => (
              <div key={alert.call_id} className="p-3.5 flex flex-wrap items-start justify-between gap-2 text-xs">
                <div className="space-y-0.5">
                  <p className="font-bold text-rose-950">
                    {alert.tenant_name} • {alert.direction} ({alert.caller_e164} → {alert.callee_e164})
                  </p>
                  <p className="text-rose-800">{alert.reason}</p>
                </div>
                <div className="text-right">
                  <span className="rounded-full bg-rose-100 px-2 py-0.5 font-semibold uppercase text-rose-800">
                    {alert.status}
                  </span>
                  <p className="text-[11px] text-slate-500 mt-1">
                    {new Date(alert.started_at).toLocaleString()}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Live Call Logs */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <PhoneCall className="h-4 w-4 text-emerald-600" />
            <h3 className="text-base font-bold text-slate-900">Live Call Logs</h3>
          </div>
          <span className="text-xs text-slate-500">Latest {callLogs.length} calls</span>
        </div>
        {callLogs.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-xs text-slate-500">
            No Voice OS calls recorded yet. Once inbound or outbound calls arrive, direction, duration, status, and transcript previews appear here.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b bg-slate-50 uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2.5">Tenant & Direction</th>
                  <th className="px-3 py-2.5">Caller → Callee</th>
                  <th className="px-3 py-2.5">Duration</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Transcript Preview</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {callLogs.map((call) => (
                  <tr key={call.id}>
                    <td className="px-3 py-2.5">
                      <p className="font-semibold text-slate-900">{call.tenant_name}</p>
                      <p className="text-[11px] text-slate-500">{call.direction}</p>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-slate-700">
                      {call.caller_e164} → {call.callee_e164}
                    </td>
                    <td className="px-3 py-2.5 font-semibold text-slate-800">{call.duration_seconds}s</td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          call.status === "completed"
                            ? "bg-emerald-100 text-emerald-800"
                            : call.status === "failed"
                            ? "bg-rose-100 text-rose-800"
                            : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {call.status}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 max-w-md truncate text-slate-600" title={call.transcript_preview}>
                      {call.transcript_preview}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Tenant Fleet Quick Management */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-bold text-slate-900">Tenant Fleet Quick Controls</h3>
          <Link href="/voice-os/admin/tenants" className="text-xs font-semibold text-emerald-700 hover:underline">
            Manage All Tenants →
          </Link>
        </div>
        {tenants.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center space-y-2">
            <p className="text-xs text-slate-500">No Voice OS tenants provisioned yet.</p>
            <Link
              href="/voice-os/admin/tenants"
              className="inline-flex rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition"
            >
              + Provision First Tenant
            </Link>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {tenants.slice(0, 8).map((t) => (
              <div key={t.tenant_id} className="py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div>
                  <p className="font-bold text-slate-900">{t.business_name}</p>
                  <p className="text-slate-500">
                    {t.plan_tier.toUpperCase()} • {t.active_mode.replace("_", " ")} • {Number(t.minutes_used || 0).toFixed(1)}/{t.monthly_minute_limit} mins
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                      t.status === "active" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {t.status}
                  </span>
                  <Link
                    href={`/voice-os/admin/tenants?id=${t.tenant_id}`}
                    className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    Manage
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
