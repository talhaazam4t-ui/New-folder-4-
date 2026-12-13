"use client";

import React from "react";
import { ExternalLink, MapPin, Megaphone, Sparkles, Target } from "lucide-react";

export function AdminLeadHubSection({
  tenants,
  availableIndustries,
  selectedTenantForLeadGen,
  leadGenIndustry,
  leadGenLocation,
  filteredLeads,
  onChangeTenant,
  onChangeIndustry,
  onChangeLocation,
  onSubmitGenerateLeads,
  onQualifyLead,
}: {
  tenants: any[];
  availableIndustries: string[];
  selectedTenantForLeadGen: string;
  leadGenIndustry: string;
  leadGenLocation: string;
  filteredLeads: any[];
  onChangeTenant: (tenantId: string) => void;
  onChangeIndustry: (industry: string) => void;
  onChangeLocation: (location: string) => void;
  onSubmitGenerateLeads: (e: React.FormEvent) => void;
  onQualifyLead: (tenantId: string, leadId: string, leadName: string) => void;
}) {
  return (
    <div className="space-y-6">
      {/* Unified Lead Finder & Growth Launchers */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <a
          href="/lead-hunter"
          className="rounded-xl border border-emerald-500/30 bg-slate-950 p-5 hover:border-emerald-500/60 transition flex items-start justify-between gap-3"
        >
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <Target className="h-4 w-4 text-emerald-400" />
              <span className="text-sm font-bold text-white">Lead Hunter (Intl &amp; USA Hot Clients)</span>
            </div>
            <p className="text-xs text-slate-400">
              Find USA hot prospects via OpenStreetMap, draft personalized Voice OS closing scripts, and approve before calling.
            </p>
          </div>
          <ExternalLink className="h-4 w-4 text-emerald-400 shrink-0" />
        </a>

        <a
          href="/revenue-intelligence"
          className="rounded-xl border border-indigo-500/30 bg-slate-950 p-5 hover:border-indigo-500/60 transition flex items-start justify-between gap-3"
        >
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-400" />
              <span className="text-sm font-bold text-white">Revenue Intel &amp; 15-Agent Demo Studio</span>
            </div>
            <p className="text-xs text-slate-400">
              Generate Competitor SWOT, PDF Proposals, and MP4 Video Demos with 1-click prospect workflows.
            </p>
          </div>
          <ExternalLink className="h-4 w-4 text-indigo-400 shrink-0" />
        </a>
      </div>

      {/* Maps Lead Generation Form */}
      <div className="rounded-xl border border-emerald-500/30 bg-slate-950 p-6 space-y-4">
        <div className="flex items-center gap-2">
          <MapPin className="h-4 w-4 text-emerald-400" />
          <div>
            <h2 className="text-base font-bold text-white">
              Live Maps Lead Generator &amp; AI Qualification (Admin-Only)
            </h2>
            <p className="text-xs text-slate-400">
              Discover prospects worldwide via OpenStreetMap Nominatim for any client workspace and score them with AI.
            </p>
          </div>
        </div>

        <form onSubmit={onSubmitGenerateLeads} className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">
              Client Workspace
            </label>
            <select
              value={selectedTenantForLeadGen}
              onChange={(e) => onChangeTenant(e.target.value)}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
            >
              {tenants.map((t: any) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">
              Industry Niche
            </label>
            <select
              value={leadGenIndustry}
              onChange={(e) => onChangeIndustry(e.target.value)}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
            >
              {availableIndustries.map((ind) => (
                <option key={ind} value={ind}>
                  {ind}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">
              Target Location (City / Country)
            </label>
            <input
              type="text"
              value={leadGenLocation}
              onChange={(e) => onChangeLocation(e.target.value)}
              placeholder="e.g. Austin TX, Dubai, London"
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
              required
            />
          </div>

          <div className="flex items-end">
            <button
              type="submit"
              className="w-full rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition flex items-center justify-center gap-1.5"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>Generate &amp; Qualify Leads</span>
            </button>
          </div>
        </form>
      </div>

      {/* Qualified Leads Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-center gap-2">
            <Megaphone className="h-4 w-4 text-emerald-400" />
            <h3 className="text-base font-bold text-white">
              Captured &amp; Qualified Leads ({filteredLeads.length})
            </h3>
          </div>
          <select
            value={selectedTenantForLeadGen || "all"}
            onChange={(e) => onChangeTenant(e.target.value)}
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-xs text-white focus:border-emerald-500 focus:outline-none"
          >
            <option value="all">All Tenants</option>
            {tenants.map((t: any) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 uppercase font-semibold">
                <th className="py-2.5 px-3">Lead Name</th>
                <th className="py-2.5 px-3">Client</th>
                <th className="py-2.5 px-3">Contact</th>
                <th className="py-2.5 px-3">Location &amp; Industry</th>
                <th className="py-2.5 px-3">Score</th>
                <th className="py-2.5 px-3">Status</th>
                <th className="py-2.5 px-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-900 text-slate-300">
              {filteredLeads.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-slate-500 italic">
                    No leads captured for this selection yet.
                  </td>
                </tr>
              ) : (
                filteredLeads.map((l: any) => {
                  const meta = l.metadata || {};
                  const leadTenant = tenants.find((t: any) => t.id === l.tenant_id);
                  return (
                    <tr key={l.id} className="hover:bg-slate-900/50">
                      <td className="py-2.5 px-3 font-semibold text-white">{l.name}</td>
                      <td className="py-2.5 px-3 text-slate-400">{leadTenant?.name || l.tenant_id}</td>
                      <td className="py-2.5 px-3 text-slate-400">{l.email || l.phone || "N/A"}</td>
                      <td className="py-2.5 px-3 text-slate-400">
                        <span>{meta.location || "Global"}</span>
                        <span className="text-[10px] text-slate-500 block">{meta.industry || "General"}</span>
                      </td>
                      <td className="py-2.5 px-3 font-mono font-bold text-emerald-400">
                        {l.qualification_score}%
                      </td>
                      <td className="py-2.5 px-3">
                        <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase font-bold text-slate-300 border border-slate-700">
                          {l.status}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <button
                          type="button"
                          onClick={() => onQualifyLead(l.tenant_id, l.id, l.name)}
                          className="inline-flex items-center gap-1 rounded bg-emerald-600/20 text-emerald-300 border border-emerald-500/30 px-2.5 py-1 text-[11px] font-semibold hover:bg-emerald-600/30 transition"
                        >
                          <Sparkles className="h-3 w-3" />
                          <span>{Number(l.qualification_score || 0) > 0 ? "Re-Score AI" : "AI Score"}</span>
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
