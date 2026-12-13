"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Ban, CheckSquare, Plus, Search, Sparkles, Upload, X } from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { TierLockedCard } from "@/components/voice-os/modals/TierLockedCard";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosCampaign, VosDiscoveryJob, VosDncEntry, VosLead } from "@/lib/voice-os/types";

const NICHE_PRESETS = ["hvac", "plumber", "roofing", "dentist", "medical clinic", "real estate", "auto repair"];

export default function VoiceOsLeadsPage() {
  const { tenantConfig } = useVoiceOsAuth();
  const { pushToast } = useVosToast();
  const [tab, setTab] = useState<"leads" | "dnc">("leads");
  const [leads, setLeads] = useState<VosLead[]>([]);
  const [jobs, setJobs] = useState<VosDiscoveryJob[]>([]);
  const [campaigns, setCampaigns] = useState<VosCampaign[]>([]);
  const [dncEntries, setDncEntries] = useState<VosDncEntry[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [targetCampaignId, setTargetCampaignId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  // Discovery form state
  const [niche, setNiche] = useState("hvac");
  const [location, setLocation] = useState("Austin, TX");
  const [radiusMeters, setRadiusMeters] = useState(5000);
  const [maxResults, setMaxResults] = useState(50);
  const [enrichWeb, setEnrichWeb] = useState(true);

  // 1-Click USA Hot Client Hunter state
  const [usaPrompt, setUsaPrompt] = useState("");
  const [huntingUsa, setHuntingUsa] = useState(false);
  const [lastStrategy, setLastStrategy] = useState<string | null>(null);

  // Manual lead + DNC modals
  const [showManual, setShowManual] = useState(false);
  const [manualName, setManualName] = useState("");
  const [manualPhone, setManualPhone] = useState("");
  const [dncPhone, setDncPhone] = useState("");
  const [dncReason, setDncReason] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [l, j, c, d] = await Promise.all([
        voiceOsApi.leads.list(statusFilter ? { status: statusFilter } : undefined),
        voiceOsApi.leads.discoveryJobs(),
        voiceOsApi.campaigns.list(),
        voiceOsApi.leads.listDnc(),
      ]);
      setLeads(l.items);
      setJobs(j.items);
      setCampaigns(c.items);
      setDncEntries(d.items);
    } catch {
      // Handled by tier card
    }
  }, [statusFilter]);

  useEffect(() => {
    if (tenantConfig?.lead_gen_enabled) void loadAll();
  }, [loadAll, tenantConfig?.lead_gen_enabled]);

  if (tenantConfig && !tenantConfig.lead_gen_enabled) {
    return (
      <TierLockedCard
        requiredTier="Enterprise"
        featureName="Open-Source OSM Lead Discovery & DNC"
        description="Discover local B2B prospects via OpenStreetMap Overpass, enrich public contacts ethically, approve calls manually, and enforce global/tenant DNC suppression."
      />
    );
  }

  const handleDiscover = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await voiceOsApi.leads.discover({
        niche_keyword: niche,
        location_query: location,
        radius_meters: radiusMeters,
        max_results: maxResults,
        enrich_websites: enrichWeb,
        campaign_id: targetCampaignId || undefined,
      });
      pushToast({ kind: "success", title: "OSM discovery job queued" });
      await loadAll();
    } catch (err) {
      pushToast({ kind: "error", title: "Discovery failed", message: err instanceof Error ? err.message : undefined });
    }
  };

  const handleHuntUsaHotClients = async () => {
    setHuntingUsa(true);
    try {
      const res = await voiceOsApi.leads.huntUsaHotClients({
        niche_keyword: niche,
        city_query: location,
        custom_prompt: usaPrompt.trim() || undefined,
        max_results: Math.min(maxResults, 50),
        campaign_id: targetCampaignId || undefined,
        include_existing_hunter_leads: true,
      });
      setLastStrategy(res.strategy_prompt);
      pushToast({
        kind: "success",
        title: `USA Hot Leads Ready (${res.synced_count} synced + discovery queued)`,
        message: "Review each personalized script & closing idea below before approving any call.",
      });
      await loadAll();
    } catch (err) {
      pushToast({ kind: "error", title: "USA Hot Client hunt failed", message: err instanceof Error ? err.message : undefined });
    } finally {
      setHuntingUsa(false);
    }
  };

  const handleBulkApprove = async () => {
    if (selectedIds.length === 0) return;
    try {
      const res = await voiceOsApi.leads.bulkApprove(selectedIds, targetCampaignId || undefined);
      pushToast({
        kind: "success",
        title: `Approved ${res.approved_count} leads for calling`,
        message: res.skipped_dnc.length ? `${res.skipped_dnc.length} DNC numbers skipped` : undefined,
      });
      setSelectedIds([]);
      await loadAll();
    } catch (err) {
      pushToast({ kind: "error", title: "Approve failed", message: err instanceof Error ? err.message : undefined });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Enterprise Lead Discovery & DNC</h2>
          <p className="text-sm text-slate-600">100% free OpenStreetMap Overpass discovery + ethical robots.txt enrichment. Leads never dial until approved.</p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setTab("leads")}
            className={`rounded-xl px-4 py-2 text-xs font-semibold ${tab === "leads" ? "bg-slate-900 text-white" : "bg-white border"}`}
          >
            Leads ({leads.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("dnc")}
            className={`rounded-xl px-4 py-2 text-xs font-semibold ${tab === "dnc" ? "bg-rose-600 text-white" : "bg-white border"}`}
          >
            DNC Registry ({dncEntries.length})
          </button>
        </div>
      </div>

      {tab === "leads" ? (
        <>
          <div className="rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50/70 via-white to-white p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-emerald-600" />
                  1-Click USA Hot Client Hunter → Voice OS (Human Approval Required)
                </h3>
                <p className="text-xs text-slate-600 mt-0.5">
                  Auto-writes a high-converting USA B2B prompt (or uses yours), drafts personalized opening hooks &amp; closing strategies per lead, and holds every lead as <span className="font-semibold">Pending Approval</span> — Voice OS never dials without your review.
                </p>
              </div>
              <button
                type="button"
                disabled={huntingUsa}
                onClick={() => void handleHuntUsaHotClients()}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 transition"
              >
                <Sparkles className="h-3.5 w-3.5" />
                <span>{huntingUsa ? "Hunting USA Clients..." : "Find USA Hot Clients & Draft Pitches"}</span>
              </button>
            </div>
            <textarea
              rows={2}
              value={usaPrompt}
              onChange={(e) => setUsaPrompt(e.target.value)}
              placeholder="Optional custom strategy prompt (leave blank to auto-write a USA missed-call ROI hook + consent-first onboarding strategy)..."
              className="w-full rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs text-slate-800"
            />
            {lastStrategy && (
              <p className="text-[11px] text-emerald-800 bg-emerald-100/60 rounded-lg px-3 py-2">
                <span className="font-bold">Active Strategy Prompt:</span> {lastStrategy}
              </p>
            )}
          </div>

          <form onSubmit={handleDiscover} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Search className="h-4 w-4 text-emerald-600" />
              OpenStreetMap Free Lead Discovery
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {NICHE_PRESETS.map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => setNiche(preset)}
                  className={`rounded-full px-3 py-1 text-xs font-semibold capitalize ${
                    niche === preset ? "bg-emerald-600 text-white" : "bg-slate-100 text-slate-700"
                  }`}
                >
                  {preset}
                </button>
              ))}
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <input
                type="text"
                required
                value={niche}
                onChange={(e) => setNiche(e.target.value)}
                placeholder="Niche keyword"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="text"
                required
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="City, State"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="number"
                min={500}
                max={50000}
                value={radiusMeters}
                onChange={(e) => setRadiusMeters(Number(e.target.value))}
                placeholder="Radius (m)"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="number"
                min={1}
                max={500}
                value={maxResults}
                onChange={(e) => setMaxResults(Number(e.target.value))}
                placeholder="Max results"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
                <input type="checkbox" checked={enrichWeb} onChange={(e) => setEnrichWeb(e.target.checked)} />
                Enrich public websites (strictly honoring robots.txt)
              </label>
              <button type="submit" className="rounded-xl bg-emerald-600 px-5 py-2 text-xs font-semibold text-white">
                Discover Free Leads
              </button>
            </div>
          </form>

          {jobs.length > 0 && (
            <div className="rounded-2xl border border-slate-200 bg-white p-4 text-xs flex flex-wrap items-center justify-between gap-2">
              <span>
                Latest Discovery: <span className="font-semibold">{jobs[0].niche_keyword}</span> in{" "}
                <span className="font-semibold">{jobs[0].location_query}</span> —{" "}
                <span className="uppercase font-bold">{jobs[0].status}</span>
              </span>
              <span className="text-slate-600">
                Found: {jobs[0].leads_found_count} • With Phone: {jobs[0].leads_with_phone_count} • Skipped:{" "}
                {jobs[0].duplicates_skipped_count}
              </span>
            </div>
          )}

          {/* Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs"
              >
                <option value="">All Statuses</option>
                <option value="new">New (Unapproved)</option>
                <option value="approved_for_call">Approved for Call</option>
                <option value="do_not_call">Do Not Call</option>
              </select>
              <select
                value={targetCampaignId}
                onChange={(e) => setTargetCampaignId(e.target.value)}
                className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs"
              >
                <option value="">Attach to campaign (optional)</option>
                {campaigns.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={selectedIds.length === 0}
                onClick={() => void handleBulkApprove()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white disabled:opacity-40"
              >
                <CheckSquare className="h-3.5 w-3.5" />
                Approve Selected ({selectedIds.length})
              </button>
            </div>

            <div className="flex items-center gap-2">
              <label className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold cursor-pointer">
                <Upload className="h-3.5 w-3.5" />
                CSV Import
                <input
                  type="file"
                  accept=".csv"
                  className="hidden"
                  onChange={async (e) => {
                    const file = e.target.files?.[0];
                    if (!file) return;
                    const res = await voiceOsApi.leads.importCsv(file, targetCampaignId || undefined);
                    pushToast({ kind: "success", title: `Imported ${res.imported} leads (${res.skipped} skipped)` });
                    await loadAll();
                  }}
                />
              </label>
              <button
                type="button"
                onClick={() => setShowManual(true)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold"
              >
                <Plus className="h-3.5 w-3.5" />
                Manual Add
              </button>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Select</th>
                  <th className="px-4 py-3">Business</th>
                  <th className="px-4 py-3">Phone (E.164)</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Score</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {leads.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                      No leads found yet.
                    </td>
                  </tr>
                ) : (
                  leads.map((lead) => (
                    <tr key={lead.id}>
                      <td className="px-4 py-3">
                        <input
                          type="checkbox"
                          checked={selectedIds.includes(lead.id)}
                          disabled={lead.dnc_flag}
                          onChange={(e) =>
                            setSelectedIds((prev) =>
                              e.target.checked ? [...prev, lead.id] : prev.filter((id) => id !== lead.id)
                            )
                          }
                        />
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900">{lead.business_name}</p>
                        <p className="text-xs text-slate-500">{lead.city || lead.category || lead.source}</p>
                        {(lead.website_summary || lead.notes) && (
                          <details className="mt-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-700">
                            <summary className="cursor-pointer font-semibold text-emerald-700">
                              View Personalized Script &amp; Closing Idea
                            </summary>
                            {lead.website_summary && (
                              <pre className="mt-1.5 whitespace-pre-wrap font-sans text-[11px] text-slate-700">
                                {lead.website_summary}
                              </pre>
                            )}
                            {lead.notes && (
                              <p className="mt-1 font-medium text-slate-800">{lead.notes}</p>
                            )}
                          </details>
                        )}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs">{lead.phone_e164}</td>
                      <td className="px-4 py-3 text-xs font-semibold capitalize">
                        {lead.dnc_flag ? "DO NOT CALL" : lead.status.replace(/_/g, " ")}
                      </td>
                      <td className="px-4 py-3 text-xs">{lead.lead_score}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <div className="space-y-4">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await voiceOsApi.leads.addDnc({ phone_e164: dncPhone.trim(), reason: dncReason.trim() || undefined });
              pushToast({ kind: "info", title: "Number added to DNC suppression list" });
              setDncPhone("");
              setDncReason("");
              await loadAll();
            }}
            className="rounded-2xl border border-slate-200 bg-white p-5 flex flex-wrap gap-3 items-center"
          >
            <input
              type="text"
              required
              value={dncPhone}
              onChange={(e) => setDncPhone(e.target.value)}
              placeholder="+14155550199"
              className="rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
            />
            <input
              type="text"
              value={dncReason}
              onChange={(e) => setDncReason(e.target.value)}
              placeholder="Reason (optional)"
              className="flex-1 min-w-[200px] rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <button type="submit" className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white">
              <Ban className="h-4 w-4" />
              Add DNC Number
            </button>
          </form>

          <div className="rounded-2xl border border-slate-200 bg-white overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Phone</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {dncEntries.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="px-4 py-8 text-center text-slate-500">
                      DNC suppression list is empty.
                    </td>
                  </tr>
                ) : (
                  dncEntries.map((entry) => (
                    <tr key={entry.id}>
                      <td className="px-4 py-3 font-mono text-xs">{entry.phone_e164}</td>
                      <td className="px-4 py-3 text-xs">{entry.source}</td>
                      <td className="px-4 py-3 text-xs text-slate-600">{entry.reason || "—"}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {showManual && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await voiceOsApi.leads.createManual({
                business_name: manualName,
                phone_raw: manualPhone,
                campaign_id: targetCampaignId || undefined,
              });
              pushToast({ kind: "success", title: "Lead added as unapproved ('new')" });
              setShowManual(false);
              setManualName("");
              setManualPhone("");
              await loadAll();
            }}
            className="w-full max-w-md rounded-2xl bg-white p-6 space-y-4"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold">Add Manual Lead</h3>
              <button type="button" onClick={() => setShowManual(false)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <input
              type="text"
              required
              value={manualName}
              onChange={(e) => setManualName(e.target.value)}
              placeholder="Business Name"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              required
              value={manualPhone}
              onChange={(e) => setManualPhone(e.target.value)}
              placeholder="Phone (e.g. +14155550199)"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
            />
            <button type="submit" className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white">
              Save Lead
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
