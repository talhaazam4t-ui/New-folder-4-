"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  Globe,
  MapPin,
  Megaphone,
  PhoneCall,
  RefreshCw,
  Sparkles,
  Target,
  X,
} from "lucide-react";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosLead } from "@/lib/voice-os/types";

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
  // Generator 1: USA & Canada (+1) Voice OS Hot Lead Closer state
  const [naNiche, setNaNiche] = useState("hvac");
  const [naCity, setNaCity] = useState("Austin, TX");
  const [naCustomPrompt, setNaCustomPrompt] = useState("");
  const [huntingNa, setHuntingNa] = useState(false);
  const [vosLeads, setVosLeads] = useState<VosLead[]>([]);
  const [loadingVosLeads, setLoadingVosLeads] = useState(false);
  const [vosStatusMsg, setVosStatusMsg] = useState<string | null>(null);
  const [vosError, setVosError] = useState(false);

  // Review & Approve-to-Call Modal state
  const [reviewLead, setReviewLead] = useState<VosLead | null>(null);
  const [editedScript, setEditedScript] = useState("");
  const [editedNotes, setEditedNotes] = useState("");
  const [whatsappNumber, setWhatsappNumber] = useState("03238300330 (+92 323 8300330)");
  const [dialingLead, setDialingLead] = useState(false);

  const loadVosLeads = useCallback(async () => {
    setLoadingVosLeads(true);
    try {
      const res = await voiceOsApi.leads.list();
      setVosLeads(res.items || []);
    } catch {
      // Non-enterprise or unconfigured Voice OS tenant safe ignore
    } finally {
      setLoadingVosLeads(false);
    }
  }, []);

  useEffect(() => {
    void loadVosLeads();
  }, [loadVosLeads]);

  const handleHuntNorthAmerica = async (e: React.FormEvent) => {
    e.preventDefault();
    setHuntingNa(true);
    setVosError(false);
    setVosStatusMsg(null);
    try {
      const res = await voiceOsApi.leads.huntUsaHotClients({
        niche_keyword: naNiche.trim() || "hvac",
        city_query: naCity.trim() || "Austin, TX",
        custom_prompt: naCustomPrompt.trim() || undefined,
        max_results: 15,
        include_existing_hunter_leads: true,
      });
      setVosStatusMsg(
        `Synced ${res.synced_count} USA/Canada (+1) lead(s) & queued OSM discovery. Review & click "Approve & Call Now" below before any call is placed.`
      );
      await loadVosLeads();
    } catch (err) {
      setVosError(true);
      setVosStatusMsg(err instanceof Error ? err.message : "Failed to hunt USA/Canada hot leads");
    } finally {
      setHuntingNa(false);
    }
  };

  const openReviewModal = (lead: VosLead) => {
    setReviewLead(lead);
    setEditedScript(lead.website_summary || "");
    setEditedNotes(lead.notes || "");
    setWhatsappNumber("03238300330 (+92 323 8300330)");
  };

  const handleConfirmApproveAndCall = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviewLead) return;
    setDialingLead(true);
    setVosError(false);
    try {
      const res = await voiceOsApi.leads.approveAndCall(reviewLead.id, {
        edited_script_summary: editedScript.trim() || undefined,
        edited_notes: editedNotes.trim() || undefined,
        whatsapp_contact_number: whatsappNumber.trim() || "03238300330 (+92 323 8300330)",
        confirm_compliance: true,
      });
      setVosStatusMsg(
        `Voice OS Call Started! Dialing ${reviewLead.business_name} (${res.phone_e164}) in room ${res.room_name} with WhatsApp ${res.whatsapp_contact_number}.`
      );
      setReviewLead(null);
      await loadVosLeads();
    } catch (err) {
      setVosError(true);
      setVosStatusMsg(err instanceof Error ? err.message : "Failed to trigger Voice OS call");
    } finally {
      setDialingLead(false);
    }
  };

  const northAmericaLeads = vosLeads.filter((l) => String(l.phone_e164 || "").startsWith("+1"));

  return (
    <div className="space-y-8">
      {/* ===================================================================== */}
      {/* GENERATOR 1: USA & CANADA (+1) VOICE OS HOT LEAD CLOSER               */}
      {/* ===================================================================== */}
      <div className="rounded-2xl border border-emerald-500/40 bg-slate-950 p-6 space-y-5 shadow-lg">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-800 pb-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[10px] font-bold uppercase text-emerald-300 border border-emerald-500/30">
                Lead Generator #1 • Voice OS Direct Dial
              </span>
              <h2 className="text-base font-bold text-white flex items-center gap-2">
                <PhoneCall className="h-4 w-4 text-emerald-400" />
                USA &amp; Canada (+1) Hot Lead Closer
              </h2>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Sirf USA &amp; Canada (+1) hot leads find karke customized call pitch banata hai. Aap ke <strong>Approve &amp; Call Now</strong> click par turant call lagata hai aur WhatsApp <strong>03238300330</strong> deta hai.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void loadVosLeads()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingVosLeads ? "animate-spin" : ""}`} />
              Refresh Queue
            </button>
            <a
              href="/lead-hunter"
              className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/20"
            >
              <Target className="h-3.5 w-3.5" />
              Full Lead Hunter
            </a>
          </div>
        </div>

        {vosStatusMsg && (
          <div
            className={`rounded-xl px-4 py-3 text-xs font-medium border ${
              vosError
                ? "border-rose-500/40 bg-rose-500/10 text-rose-200"
                : "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
            }`}
          >
            {vosStatusMsg}
          </div>
        )}

        <form onSubmit={handleHuntNorthAmerica} className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">
              USA / Canada Niche
            </label>
            <select
              value={naNiche}
              onChange={(e) => setNaNiche(e.target.value)}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
            >
              <option value="hvac">HVAC &amp; Home Services</option>
              <option value="dental">Medical &amp; Dental Clinics</option>
              <option value="law firm">Law Firms &amp; Legal Intake</option>
              <option value="real estate">Real Estate Brokerages</option>
              <option value="plumbing">Plumbing &amp; Roofing</option>
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">
              US / Canada City &amp; State/Province
            </label>
            <input
              type="text"
              value={naCity}
              onChange={(e) => setNaCity(e.target.value)}
              placeholder="e.g. Austin, TX or Toronto, ON"
              required
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">
              Custom Closing Angle (Optional)
            </label>
            <input
              type="text"
              value={naCustomPrompt}
              onChange={(e) => setNaCustomPrompt(e.target.value)}
              placeholder="Auto-generated ROI pitch if blank"
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <div className="flex items-end">
            <button
              type="submit"
              disabled={huntingNa}
              className="w-full rounded-lg bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50 transition flex items-center justify-center gap-1.5"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>{huntingNa ? "Finding +1 Leads..." : "Find USA & Canada Hot Leads"}</span>
            </button>
          </div>
        </form>

        {/* Human Review & 1-Click Approve-and-Call Queue */}
        <div className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
              Voice OS Review &amp; Call Approval Queue ({northAmericaLeads.length} +1 Leads)
            </h3>
            <span className="text-[11px] text-slate-400">
              WhatsApp Finalization Line: <strong className="text-emerald-400">03238300330</strong>
            </span>
          </div>

          {northAmericaLeads.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
              No USA/Canada (+1) Voice OS leads in queue yet. Click <strong>Find USA &amp; Canada Hot Leads</strong> above to discover and draft customized call scripts.
            </div>
          ) : (
            <div className="divide-y divide-slate-800/80 rounded-xl border border-slate-800 bg-slate-900/50 overflow-hidden">
              {northAmericaLeads.slice(0, 20).map((lead) => (
                <div
                  key={lead.id}
                  className="p-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3 text-xs"
                >
                  <div className="space-y-1 min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-white text-sm">{lead.business_name}</span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                        {lead.phone_e164}
                      </span>
                      {lead.city && <span className="text-slate-400">{lead.city}</span>}
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          lead.status === "do_not_call"
                            ? "bg-rose-500/20 text-rose-300"
                            : lead.status === "calling"
                            ? "bg-blue-500/20 text-blue-300"
                            : lead.status === "interested" || lead.status === "converted"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : "bg-amber-500/20 text-amber-300"
                        }`}
                      >
                        {lead.status.replace(/_/g, " ")}
                      </span>
                    </div>
                    {lead.website_summary && (
                      <p className="text-[11px] text-slate-400 line-clamp-2 whitespace-pre-line">
                        {lead.website_summary}
                      </p>
                    )}
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {lead.dnc_flag || lead.status === "do_not_call" ? (
                      <span className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-[11px] font-semibold text-rose-300">
                        DNC Suppressed
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => openReviewModal(lead)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-500 shadow-sm transition"
                      >
                        <PhoneCall className="h-3.5 w-3.5" />
                        <span>Review, Approve &amp; Call Now</span>
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* ===================================================================== */}
      {/* GENERATOR 2: WORLDWIDE / INTERNATIONAL MAPS LEAD GENERATOR            */}
      {/* ===================================================================== */}
      <div className="rounded-2xl border border-slate-800 bg-slate-950 p-6 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-800 pb-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="rounded-full bg-indigo-500/20 px-2.5 py-0.5 text-[10px] font-bold uppercase text-indigo-300 border border-indigo-500/30">
                Lead Generator #2 • Worldwide Email / Demo Studio
              </span>
              <h2 className="text-base font-bold text-white flex items-center gap-2">
                <Globe className="h-4 w-4 text-indigo-400" />
                International Maps Lead Generator &amp; AI Scoring
              </h2>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Worldwide cities (Dubai, Riyadh, London, etc.) ke leads generate karein aur Email/Demo Studio se outreach karein.
            </p>
          </div>
          <a
            href="/revenue-intelligence"
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/30 bg-indigo-500/10 px-3 py-1.5 text-xs font-semibold text-indigo-300 hover:bg-indigo-500/20 shrink-0"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>Revenue Intel &amp; Demo Studio</span>
            <ExternalLink className="h-3 w-3" />
          </a>
        </div>

        <form onSubmit={onSubmitGenerateLeads} className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">
              Client Workspace
            </label>
            <select
              value={selectedTenantForLeadGen}
              onChange={(e) => onChangeTenant(e.target.value)}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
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
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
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
              Target Location (Worldwide City)
            </label>
            <input
              type="text"
              value={leadGenLocation}
              onChange={(e) => onChangeLocation(e.target.value)}
              placeholder="e.g. Dubai, Riyadh, London"
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              required
            />
          </div>

          <div className="flex items-end">
            <button
              type="submit"
              className="w-full rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 transition flex items-center justify-center gap-1.5"
            >
              <MapPin className="h-3.5 w-3.5" />
              <span>Generate &amp; Qualify Leads</span>
            </button>
          </div>
        </form>

        {/* Worldwide Qualified Leads Table */}
        <div className="space-y-3 pt-2">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="flex items-center gap-2">
              <Megaphone className="h-4 w-4 text-indigo-400" />
              <h3 className="text-sm font-bold text-white">
                Captured Worldwide Leads ({filteredLeads.length})
              </h3>
            </div>
            <select
              value={selectedTenantForLeadGen || "all"}
              onChange={(e) => onChangeTenant(e.target.value)}
              className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-xs text-white"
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
                      No worldwide leads captured for this selection yet.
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
                            className="inline-flex items-center gap-1 rounded bg-indigo-600/20 text-indigo-300 border border-indigo-500/30 px-2.5 py-1 text-[11px] font-semibold hover:bg-indigo-600/30 transition"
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

      {/* Review, Edit & 1-Click Approve-and-Call Modal */}
      {reviewLead && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
          onClick={() => setReviewLead(null)}
        >
          <form
            onSubmit={handleConfirmApproveAndCall}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-lg rounded-2xl border border-emerald-500/40 bg-slate-950 p-6 space-y-4 shadow-2xl text-slate-100"
          >
            <div className="flex items-start justify-between gap-2 border-b border-slate-800 pb-3">
              <div>
                <h3 className="text-base font-bold text-white flex items-center gap-2">
                  <PhoneCall className="h-4 w-4 text-emerald-400" />
                  Approve &amp; Call: {reviewLead.business_name}
                </h3>
                <p className="text-xs font-mono text-emerald-300 mt-0.5">
                  Dialing {reviewLead.phone_e164} • {reviewLead.city || "USA/Canada"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setReviewLead(null)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="space-y-1">
              <label className="text-[11px] font-semibold text-slate-300">
                Customized Opening Hook &amp; Industry Playbook (Editable before call)
              </label>
              <textarea
                rows={5}
                value={editedScript}
                onChange={(e) => setEditedScript(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white font-mono focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div className="space-y-1">
              <label className="text-[11px] font-semibold text-slate-300">
                Closing Strategy Notes
              </label>
              <textarea
                rows={2}
                value={editedNotes}
                onChange={(e) => setEditedNotes(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div className="space-y-1">
              <label className="text-[11px] font-semibold text-slate-300">
                Official WhatsApp Finalization Number (AI shares this on call)
              </label>
              <input
                type="text"
                value={whatsappNumber}
                onChange={(e) => setWhatsappNumber(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-mono text-emerald-300 focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/20 p-3 text-[11px] text-emerald-200">
              AI plays TCPA disclosure, uses ROI framing to lock the deal, only starts onboarding on explicit consent, and shares WhatsApp <strong>{whatsappNumber}</strong>.
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setReviewLead(null)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={dialingLead}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                <CheckCircle2 className="h-4 w-4" />
                <span>{dialingLead ? "Dialing via Voice OS..." : "Confirm, Approve & Dial"}</span>
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
