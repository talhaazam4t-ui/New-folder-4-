"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, Building2, Headphones, PhoneCall, Radio } from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosSystemHealth, VosTenantConfig } from "@/lib/voice-os/types";

export default function VoiceOsAdminOverviewPage() {
  const { user } = useVoiceOsAuth();
  const [health, setHealth] = useState<VosSystemHealth | null>(null);
  const [tenants, setTenants] = useState<VosTenantConfig[]>([]);
  const [unassignedCount, setUnassignedCount] = useState(0);
  const [pendingHandoffs, setPendingHandoffs] = useState(0);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!user?.is_super_admin) return;
    let active = true;
    (async () => {
      try {
        const [h, t, n, q] = await Promise.all([
          voiceOsApi.admin.systemHealth(),
          voiceOsApi.admin.listTenants(),
          voiceOsApi.admin.listNumbers(),
          voiceOsApi.handoff.queue(),
        ]);
        if (!active) return;
        setHealth(h);
        setTenants(t.items);
        setUnassignedCount(n.items.filter((num) => !num.tenant_id).length);
        setPendingHandoffs(q.items.filter((item) => item.status === "pending").length);
      } catch (err) {
        if (active) setErrMsg(err instanceof Error ? err.message : "Failed to load system metrics");
      }
    })();
    return () => {
      active = false;
    };
  }, [user]);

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
        <div className="flex items-center gap-2 mb-4">
          <Radio className="h-4 w-4 text-emerald-600" />
          <h3 className="text-base font-bold text-slate-900">Service Connectivity</h3>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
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
        </div>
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
