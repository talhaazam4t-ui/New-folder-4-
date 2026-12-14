"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Globe, Loader2, MapPin, PhoneCall, RefreshCw, Search, ShieldCheck } from "lucide-react";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosLead } from "@/lib/voice-os/types";

export function VoiceOsLeadDataSection() {
  const [niche, setNiche] = useState("Dental Clinics");
  const [city, setCity] = useState("Austin, TX");
  const [countryCode, setCountryCode] = useState("US");
  const [maxResults, setMaxResults] = useState(15);
  const [extractEmails, setExtractEmails] = useState(true);

  const [scraperOnline, setScraperOnline] = useState<boolean | null>(null);
  const [loading, setLoading] = useState(false);
  const [searching, setSearching] = useState(false);
  const [callingId, setCallingId] = useState<string | null>(null);
  const [leads, setLeads] = useState<VosLead[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [healthRes, leadsRes] = await Promise.all([
        voiceOsApi.leads.gmapsHealth().catch(() => ({ reachable: false })),
        voiceOsApi.leads.list().catch(() => ({ items: [], count: 0 })),
      ]);
      setScraperOnline(Boolean(healthRes.reachable));
      setLeads(leadsRes.items || []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleDiscover = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!niche.trim() || !city.trim()) return;
    setSearching(true);
    setErrorMsg(null);
    setStatusMsg("Running gosom/google-maps-scraper (Maps + website email extraction)... this takes 20-60s.");
    try {
      const res = await voiceOsApi.leads.discoverGmaps({
        niche: niche.trim(),
        city: city.trim(),
        country_code: countryCode,
        depth: 1,
        extract_emails: extractEmails,
        max_results: maxResults,
      });
      setStatusMsg(
        `Saved ${res.saved_count} new verified leads (${res.skipped_duplicates} duplicates, ${res.skipped_dnc} DNC skipped). Review & approve below before dialing.`
      );
      await loadData();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Google Maps discovery failed");
      setStatusMsg(null);
    } finally {
      setSearching(false);
    }
  };

  const handleApproveAndCall = async (lead: VosLead) => {
    if (!lead.phone_e164?.startsWith("+1")) {
      setErrorMsg("Direct Voice OS closer currently dials USA/Canada (+1) numbers only.");
      return;
    }
    const ok = window.confirm(
      `Confirm TCPA compliance & dial ${lead.business_name} (${lead.phone_e164}) with SalesGPT 7-Stage Closer + 12 Objection Battlecards?`
    );
    if (!ok) return;
    setCallingId(lead.id);
    setErrorMsg(null);
    try {
      const res = await voiceOsApi.leads.approveAndCall(lead.id, {
        confirm_compliance: true,
        whatsapp_contact_number: "03238300330 (+92 323 8300330)",
      });
      setStatusMsg(`Call dispatched to ${lead.business_name} (${res.phone_e164}) in room ${res.room_name}.`);
      await loadData();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to dispatch call");
    } finally {
      setCallingId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <MapPin className="h-4 w-4 text-emerald-400" />
              <h3 className="text-sm font-bold text-white">All-in-One Google Maps Lead Data Engine</h3>
              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase border ${
                  scraperOnline === true
                    ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                    : scraperOnline === false
                    ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                    : "bg-slate-800 text-slate-400 border-slate-700"
                }`}
              >
                {scraperOnline === true ? "gosom Engine Online" : scraperOnline === false ? "Engine Offline" : "Checking..."}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Powered by self-hosted MIT <code className="text-emerald-300">gosom/google-maps-scraper</code> — pulls real phone numbers, websites, ratings &amp; emails ($0 API cost). Human approval required before dialing.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadData()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:text-white"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>

        <form onSubmit={handleDiscover} className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-4">
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Business Niche</label>
            <input
              value={niche}
              onChange={(e) => setNiche(e.target.value)}
              placeholder="e.g. Dental Clinics, HVAC Repair, Law Firms"
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
              required
            />
          </div>
          <div className="md:col-span-4">
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Target City &amp; State</label>
            <input
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="e.g. Austin, TX or Toronto, ON"
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
              required
            />
          </div>
          <div className="md:col-span-2">
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Region</label>
            <select
              value={countryCode}
              onChange={(e) => setCountryCode(e.target.value)}
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-2 text-xs text-white"
            >
              <option value="US">USA (+1)</option>
              <option value="CA">Canada (+1)</option>
              <option value="GB">UK (+44)</option>
              <option value="AE">UAE (+971)</option>
              <option value="AU">Australia (+61)</option>
            </select>
          </div>
          <div className="md:col-span-2">
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Max Leads</label>
            <input
              type="number"
              min={1}
              max={50}
              value={maxResults}
              onChange={(e) => setMaxResults(Number(e.target.value) || 15)}
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white"
            />
          </div>
          <div className="md:col-span-12 flex flex-wrap items-center justify-between gap-3 pt-1">
            <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={extractEmails}
                onChange={(e) => setExtractEmails(e.target.checked)}
                className="rounded border-slate-700 bg-slate-900 text-emerald-500"
              />
              Auto-extract website emails &amp; attach Niche Pitch Hook
            </label>
            <button
              type="submit"
              disabled={searching}
              className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              {searching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />}
              {searching ? "Scraping Google Maps..." : "Find Verified Leads"}
            </button>
          </div>
        </form>

        {statusMsg && (
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{statusMsg}</span>
          </div>
        )}
        {errorMsg && (
          <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
            {errorMsg}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-950 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            <h4 className="text-xs font-bold text-white uppercase tracking-wider">
              Voice OS Lead Approval Queue ({leads.length})
            </h4>
          </div>
          <span className="text-[11px] text-slate-400">WhatsApp Handoff: 03238300330</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900/80 text-[11px] uppercase text-slate-400 border-b border-slate-800">
              <tr>
                <th className="px-4 py-2.5">Business</th>
                <th className="px-4 py-2.5">Phone &amp; Email</th>
                <th className="px-4 py-2.5">Category &amp; City</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {leads.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                    No leads in queue yet. Run a Google Maps search above to pull real businesses.
                  </td>
                </tr>
              ) : (
                leads.slice(0, 50).map((lead) => (
                  <tr key={lead.id} className="hover:bg-slate-900/40">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-white">{lead.business_name}</div>
                      {lead.website_url && (
                        <a
                          href={lead.website_url.startsWith("http") ? lead.website_url : `https://${lead.website_url}`}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[11px] text-emerald-400 hover:underline mt-0.5"
                        >
                          <Globe className="h-3 w-3" />
                          {lead.website_url.replace(/^https?:\/\//, "").slice(0, 32)}
                        </a>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-200">
                      <div>{lead.phone_e164}</div>
                      {lead.email && <div className="text-slate-400 font-sans">{lead.email}</div>}
                    </td>
                    <td className="px-4 py-3 text-slate-300">
                      <div>{lead.category || "Local Business"}</div>
                      <div className="text-[11px] text-slate-500">{lead.city || "—"}</div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-300">
                        {lead.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        disabled={callingId === lead.id || lead.dnc_flag || !lead.phone_e164?.startsWith("+1")}
                        onClick={() => void handleApproveAndCall(lead)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600/20 border border-emerald-500/40 px-3 py-1.5 text-[11px] font-semibold text-emerald-300 hover:bg-emerald-600 hover:text-white disabled:opacity-40"
                      >
                        {callingId === lead.id ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <PhoneCall className="h-3 w-3" />
                        )}
                        Approve &amp; Call
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
