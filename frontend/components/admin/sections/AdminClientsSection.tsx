"use client";

import React, { useState } from "react";
import {
  Ban,
  Building2,
  CheckCircle,
  CheckCircle2,
  Clock,
  PhoneCall,
  Search,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { AdminSlideOverDrawer } from "@/components/admin/ui/AdminSlideOverDrawer";
import { AdminEnterpriseGovernancePanel } from "@/components/admin/AdminEnterpriseGovernancePanel";

export function AdminClientsSection({
  tenants,
  selectedTenantId,
  availableIndustries,
  provisioningVoiceTenantId,
  onSelectClient,
  onOpenProvisionModal,
  onAssignIndustry,
  onUpdateTenantStatus,
  onProvisionVoice,
  onJumpToLeads,
  onStatusMessage,
  onRefreshParent,
}: {
  tenants: any[];
  selectedTenantId: string;
  availableIndustries: string[];
  provisioningVoiceTenantId: string | null;
  onSelectClient: (tenantId: string) => void;
  onOpenProvisionModal: () => void;
  onAssignIndustry: (tenantId: string, industry: string) => void;
  onUpdateTenantStatus: (tenantId: string, status: string) => void;
  onProvisionVoice: (tenantId: string, tenantName: string) => void;
  onJumpToLeads: (tenant: any) => void;
  onStatusMessage: (msg: string, isError?: boolean) => void;
  onRefreshParent: () => void;
}) {
  const [query, setQuery] = useState("");
  const [drawerTenantId, setDrawerTenantId] = useState<string | null>(null);

  const filtered = tenants.filter((t: any) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      String(t.name || "").toLowerCase().includes(q) ||
      String(t.slug || "").toLowerCase().includes(q) ||
      String(t.industry || "").toLowerCase().includes(q)
    );
  });

  const drawerTenant = tenants.find((t: any) => t.id === drawerTenantId) || null;

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <Building2 className="h-4 w-4 text-emerald-400" />
              Registered Clients &amp; Workspaces ({tenants.length})
            </h2>
            <p className="text-xs text-slate-400">
              Click <strong>Manage</strong> on any client to open its settings, 7-service module toggles, and quotas in a clean side drawer.
            </p>
          </div>
          <button
            type="button"
            onClick={onOpenProvisionModal}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-500 transition shadow-sm"
          >
            + Add Client Workspace
          </button>
        </div>

        <div className="relative">
          <Search className="h-4 w-4 text-slate-500 absolute left-3 top-2.5" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search client name, slug, or industry..."
            className="w-full rounded-lg border border-slate-800 bg-slate-900 pl-9 pr-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
          />
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 uppercase font-semibold">
                <th className="py-3 px-3">Client / Workspace</th>
                <th className="py-3 px-3">Industry</th>
                <th className="py-3 px-3">Plan &amp; Spend</th>
                <th className="py-3 px-3">Integrations</th>
                <th className="py-3 px-3">Status</th>
                <th className="py-3 px-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-900 text-slate-300">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-500">
                    No matching clients found.
                  </td>
                </tr>
              ) : (
                filtered.map((t: any) => {
                  const isSelected = t.id === selectedTenantId;
                  const activeSubs = t.active_subscriptions || [];
                  const hasActiveSub = activeSubs.length > 0;
                  const subName = hasActiveSub
                    ? activeSubs[0].service_name
                    : t.selected_service_name || "Business Automation Suite";
                  const planTier = hasActiveSub
                    ? activeSubs[0].plan_name
                    : t.selected_package_tier || "growth";

                  return (
                    <tr
                      key={t.id}
                      onClick={() => onSelectClient(t.id)}
                      className={`transition cursor-pointer ${
                        isSelected ? "bg-emerald-950/20 border-l-2 border-emerald-500" : "hover:bg-slate-900/50"
                      }`}
                    >
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-1.5">
                          <span className="font-bold text-white">{t.name}</span>
                          {isSelected && (
                            <span className="rounded bg-emerald-500/20 text-emerald-300 text-[9px] px-1.5 py-0.5 font-mono uppercase">
                              Active
                            </span>
                          )}
                        </div>
                        <p className="text-[10px] font-mono text-slate-500">
                          /{t.slug} • {t.members_count || 1} seat(s)
                        </p>
                      </td>
                      <td className="py-3 px-3 text-slate-300">{t.industry || "General"}</td>
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-1.5">
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold uppercase text-emerald-300 border border-slate-700">
                            {planTier}
                          </span>
                          <span className="font-mono font-bold text-emerald-400">
                            ${t.monthly_spend?.toFixed(2) || "0.00"}/mo
                          </span>
                        </div>
                        <p className="text-[10px] text-slate-500 truncate max-w-[160px]">{subName}</p>
                      </td>
                      <td className="py-3 px-3">
                        {t.integrations_connected > 0 ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-2 py-0.5 text-[10px] font-semibold text-emerald-400">
                            <CheckCircle2 className="h-3 w-3" />
                            {t.integrations_connected} connected
                          </span>
                        ) : t.integrations_pending > 0 ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/10 border border-amber-500/20 px-2 py-0.5 text-[10px] font-semibold text-amber-300">
                            <Clock className="h-3 w-3" />
                            {t.integrations_pending} pending
                          </span>
                        ) : (
                          <span className="text-[10px] text-slate-500">Not connected</span>
                        )}
                      </td>
                      <td className="py-3 px-3">
                        {t.status === "active" ? (
                          <span className="rounded-full bg-emerald-500/20 text-emerald-400 px-2.5 py-0.5 text-[10px] font-bold uppercase inline-flex items-center gap-1">
                            <CheckCircle className="h-3 w-3" /> Active
                          </span>
                        ) : t.status === "pending_approval" ? (
                          <span className="rounded-full bg-amber-500/20 text-amber-300 px-2.5 py-0.5 text-[10px] font-bold uppercase inline-flex items-center gap-1">
                            <Clock className="h-3 w-3" /> Pending
                          </span>
                        ) : (
                          <span className="rounded-full bg-red-500/20 text-red-400 px-2.5 py-0.5 text-[10px] font-bold uppercase inline-flex items-center gap-1">
                            <Ban className="h-3 w-3" /> Suspended
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-3 text-right" onClick={(e) => e.stopPropagation()}>
                        <div className="inline-flex items-center gap-1.5">
                          {t.status === "pending_approval" && (
                            <button
                              type="button"
                              onClick={() => onUpdateTenantStatus(t.id, "active")}
                              className="rounded-lg bg-emerald-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-500"
                            >
                              Confirm &amp; Activate
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              onSelectClient(t.id);
                              setDrawerTenantId(t.id);
                            }}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-slate-800"
                          >
                            <SlidersHorizontal className="h-3 w-3 text-emerald-400" />
                            Manage
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Clean Slide-Over Client Management Drawer */}
      <AdminSlideOverDrawer
        open={Boolean(drawerTenant)}
        title={drawerTenant?.name || "Client Workspace"}
        subtitle={`/${drawerTenant?.slug || ""} • ID: ${drawerTenant?.id || ""}`}
        onClose={() => setDrawerTenantId(null)}
      >
        {drawerTenant && (
          <div className="space-y-5">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <label className="text-xs font-semibold text-slate-300">Industry Assignment</label>
                <select
                  value={drawerTenant.industry}
                  onChange={(e) => onAssignIndustry(drawerTenant.id, e.target.value)}
                  className="rounded-lg bg-slate-950 border border-slate-700 px-3 py-1.5 text-xs text-white focus:border-emerald-500 focus:outline-none"
                >
                  {availableIndustries.map((ind) => (
                    <option key={ind} value={ind}>
                      {ind}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => {
                    setDrawerTenantId(null);
                    onJumpToLeads(drawerTenant);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600/20 text-indigo-300 border border-indigo-500/30 px-3 py-1.5 text-xs font-semibold hover:bg-indigo-600/30"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Find &amp; Score Leads
                </button>
                <button
                  type="button"
                  onClick={() => onProvisionVoice(drawerTenant.id, drawerTenant.name)}
                  disabled={provisioningVoiceTenantId === drawerTenant.id}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600/20 text-emerald-300 border border-emerald-500/30 px-3 py-1.5 text-xs font-semibold hover:bg-emerald-600/30 disabled:opacity-50"
                >
                  <PhoneCall className="h-3.5 w-3.5" />
                  {provisioningVoiceTenantId === drawerTenant.id ? "Syncing..." : "Sync Voice AI"}
                </button>
                {drawerTenant.status === "pending_approval" ? (
                  <button
                    type="button"
                    onClick={() => onUpdateTenantStatus(drawerTenant.id, "active")}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    <CheckCircle className="h-3.5 w-3.5" />
                    Confirm Payment &amp; Activate
                  </button>
                ) : drawerTenant.status === "active" ? (
                  <button
                    type="button"
                    onClick={() => onUpdateTenantStatus(drawerTenant.id, "suspended")}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-red-500/15 text-red-300 border border-red-500/30 px-3 py-1.5 text-xs font-semibold hover:bg-red-500/25"
                  >
                    <Ban className="h-3.5 w-3.5" />
                    Suspend Client
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => onUpdateTenantStatus(drawerTenant.id, "active")}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 px-3 py-1.5 text-xs font-semibold hover:bg-emerald-500/25"
                  >
                    <CheckCircle className="h-3.5 w-3.5" />
                    Reactivate Client
                  </button>
                )}
              </div>
            </div>

            {/* Per-Client 7-Service Module Toggles & Tier Quotas */}
            <AdminEnterpriseGovernancePanel
              tenants={tenants}
              selectedTenantId={drawerTenant.id}
              selectedTenantName={drawerTenant.name}
              onSelectClient={onSelectClient}
              onStatusMessage={onStatusMessage}
              onRefreshParent={onRefreshParent}
            />
          </div>
        )}
      </AdminSlideOverDrawer>
    </div>
  );
}
