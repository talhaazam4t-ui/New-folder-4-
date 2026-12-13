"use client";

import React from "react";
import { Layers } from "lucide-react";

export function AdminServicesSection({
  ops,
  onToggleServiceActive,
}: {
  ops: any;
  onToggleServiceActive: (serviceId: string, currentActive: boolean) => void;
}) {
  return (
    <div id="admin-services-section" className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-800 pb-4">
        <div>
          <h2 className="text-base font-bold text-white flex items-center gap-2">
            <Layers className="h-4 w-4 text-emerald-400" />
            7 Canonical Services &amp; Live Performance
          </h2>
          <p className="text-xs text-slate-400">
            Ordered #1–#7 core services with subscriber counts, monthly MRR, provider stack, and active/disabled toggles.
          </p>
        </div>
        {ops?.services_performance && (
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
            <span className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-emerald-300">
              Ready: {ops.services_performance.ready_services}/{ops.services_performance.total_services}
            </span>
            <span className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-slate-200">
              Subs: {ops.services_performance.total_active_subscriptions}
            </span>
            <span className="rounded-lg border border-emerald-500/30 bg-slate-900 px-2.5 py-1 text-emerald-400 font-bold">
              MRR: ${Number(ops.services_performance.total_service_mrr || 0).toFixed(2)}/mo
            </span>
          </div>
        )}
      </div>

      {/* Live Services Performance Overview Table */}
      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-800 bg-slate-900 text-[11px] uppercase tracking-wider text-slate-400">
              <th className="py-2.5 px-3"># / Service Name</th>
              <th className="py-2.5 px-3">Category &amp; Stack</th>
              <th className="py-2.5 px-3 text-right">Subs</th>
              <th className="py-2.5 px-3 text-right">MRR</th>
              <th className="py-2.5 px-3">Activity</th>
              <th className="py-2.5 px-3 text-right">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80">
            {(ops?.services || []).map((srv: any, idx: number) => (
              <tr key={`perf-${srv.id}`} className="hover:bg-slate-900/80 transition">
                <td className="py-2.5 px-3">
                  <div className="flex items-center gap-2">
                    <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-emerald-500/15 border border-emerald-500/30 text-[10px] font-bold text-emerald-300">
                      {srv.tier_number && srv.tier_number < 99 ? srv.tier_number : idx + 1}
                    </span>
                    <div>
                      <p className="font-bold text-white">{srv.name}</p>
                      <p className="text-[10px] font-mono text-slate-500">{srv.slug}</p>
                    </div>
                  </div>
                </td>
                <td className="py-2.5 px-3">
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase font-semibold text-slate-300">
                    {srv.category}
                  </span>
                  <p className="text-[10px] text-slate-400 mt-0.5">{srv.provider_stack || "Managed AI Service"}</p>
                </td>
                <td className="py-2.5 px-3 text-right font-mono font-bold text-white">
                  {srv.active_subscribers ?? 0}
                  <span className="text-[10px] font-normal text-slate-500"> / {srv.total_subscriptions ?? 0}</span>
                </td>
                <td className="py-2.5 px-3 text-right font-mono font-bold text-emerald-400">
                  ${Number(srv.monthly_mrr || 0).toFixed(2)}
                </td>
                <td className="py-2.5 px-3 text-slate-300">{srv.activity_label || "Operational"}</td>
                <td className="py-2.5 px-3 text-right">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                      srv.readiness_status === "ready"
                        ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                        : "bg-amber-500/20 text-amber-300 border border-amber-500/30"
                    }`}
                  >
                    {srv.readiness_status === "ready" ? "Ready" : "Check Keys"}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Arranged Service Catalog Cards (#1 to #7) */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {(ops?.services || []).map((srv: any, idx: number) => {
          const schema = srv.configuration_schema || {};
          const packages = schema.packages || [];
          const tierNum = srv.tier_number && srv.tier_number < 99 ? srv.tier_number : idx + 1;
          return (
            <div key={srv.id} className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-2.5">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-xs font-bold text-emerald-300">
                    #{tierNum}
                  </span>
                  <div>
                    <span className="text-sm font-bold text-white block">{srv.name}</span>
                    <span className="text-[10px] font-mono text-slate-400">
                      {srv.slug} • {srv.category}
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onToggleServiceActive(srv.id, srv.active)}
                  className={`rounded-lg px-2.5 py-1 text-[10px] font-bold uppercase shrink-0 transition ${
                    srv.active
                      ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 hover:bg-emerald-500/30"
                      : "bg-slate-800 text-slate-400 border border-slate-700 hover:bg-slate-700"
                  }`}
                >
                  {srv.active ? "Active" : "Disabled"}
                </button>
              </div>
              <p className="text-xs text-slate-400">{srv.description}</p>
              <div className="flex flex-wrap gap-1.5 text-[10px]">
                {(schema.industries || []).map((ind: string) => (
                  <span key={ind} className="rounded bg-slate-800 px-2 py-0.5 text-emerald-300">
                    {ind}
                  </span>
                ))}
              </div>
              {packages.length > 0 && (
                <div className="flex flex-wrap gap-2 pt-1 text-[11px] font-mono text-slate-300">
                  {packages.map((p: any) => (
                    <span key={p.plan_name} className="rounded bg-slate-950 px-2 py-1 border border-slate-800">
                      {p.display_name || p.plan_name}: ${p.price}/mo
                    </span>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
