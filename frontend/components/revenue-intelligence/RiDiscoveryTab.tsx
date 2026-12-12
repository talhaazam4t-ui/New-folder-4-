"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Globe,
  Play,
  Radar,
  RefreshCw,
  Search,
  Upload,
} from "lucide-react";
import {
  RiLead,
  RiSource,
  formatShortTimestamp,
  getMxBadgeMeta,
} from "./types";

interface Props {
  country: string;
  setCountry: (v: string) => void;
  city: string;
  setCity: (v: string) => void;
  category: string;
  setCategory: (v: string) => void;
  specialty: string;
  setSpecialty: (v: string) => void;
  neighborhood: string;
  setNeighborhood: (v: string) => void;
  keywords: string;
  setKeywords: (v: string) => void;
  requireWebsite: boolean;
  setRequireWebsite: (v: boolean) => void;
  requirePhone: boolean;
  setRequirePhone: (v: boolean) => void;
  crawlWebsites: boolean;
  setCrawlWebsites: (v: boolean) => void;
  userUrlsText: string;
  setUserUrlsText: (v: string) => void;
  maxResults: number;
  setMaxResults: (v: number) => void;
  busy: string | null;
  leads: RiLead[];
  selectedLeadId: string;
  onDiscover: () => void;
  onImportApolloCsv: (csvText: string) => Promise<void>;
  onSelectAndRunPipeline: (leadId: string) => void;
  onCrawlLead: (leadId: string, forceRefresh: boolean) => void;
  filteredSources: RiSource[];
  sourceRegionFilter: string;
  setSourceRegionFilter: (v: string) => void;
  sourceVerticalFilter: string;
  setSourceVerticalFilter: (v: string) => void;
  onProbeSource: (sourceKey: string) => void;
}

export function RiDiscoveryTab({
  country,
  setCountry,
  city,
  setCity,
  category,
  setCategory,
  specialty,
  setSpecialty,
  neighborhood,
  setNeighborhood,
  keywords,
  setKeywords,
  requireWebsite,
  setRequireWebsite,
  requirePhone,
  setRequirePhone,
  crawlWebsites,
  setCrawlWebsites,
  userUrlsText,
  setUserUrlsText,
  maxResults,
  setMaxResults,
  busy,
  leads,
  selectedLeadId,
  onDiscover,
  onImportApolloCsv,
  onSelectAndRunPipeline,
  onCrawlLead,
  filteredSources,
  sourceRegionFilter,
  setSourceRegionFilter,
  sourceVerticalFilter,
  setSourceVerticalFilter,
  onProbeSource,
}: Props) {
  const [showUserUrls, setShowUserUrls] = useState(false);

  const handleCsvFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      await onImportApolloCsv(text);
    } finally {
      e.target.value = "";
    }
  };

  return (
    <div className="space-y-6">
      {/* Multi-Source Discovery Panel */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold text-white">
            Native Multi-Source Client Discovery (OpenStreetMap + CMS NPI Public Registry + User URLs)
          </h2>
          <Link
            href="/lead-hunter"
            className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/40 bg-blue-950/40 hover:bg-blue-900/50 px-3 py-1.5 text-xs font-semibold text-blue-300"
          >
            <span>Full Lead Hunter &amp; Apollo Bridge</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <div>
            <label className="text-xs text-slate-400">Country</label>
            <select
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            >
              {["USA", "UK", "Pakistan", "UAE", "Canada", "Australia", "Singapore"].map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-400">City</label>
            <input
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="New York, London, Lahore, Dubai..."
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="text-xs text-slate-400">Industry / Category</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            >
              {[
                "Dental Clinic",
                "Dental Implants",
                "Dermatology Clinic",
                "Cosmetic Surgery",
                "Fertility Center",
                "Orthopedics",
                "Medical Clinic",
                "Law Firm",
                "Personal Injury Law",
                "Family Law",
                "Real Estate Agency",
                "Accounting & CPA",
              ].map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-400">Specialty (Optional)</label>
            <input
              value={specialty}
              onChange={(e) => setSpecialty(e.target.value)}
              placeholder="e.g. Invisalign, IVF, Immigration"
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="text-xs text-slate-400">Max Prospects</label>
            <div className="flex gap-2 mt-1">
              <input
                type="number"
                min={1}
                max={50}
                value={maxResults}
                onChange={(e) => setMaxResults(Number(e.target.value))}
                className="w-20 bg-slate-950 border border-slate-700 rounded-lg px-2 py-2 text-sm text-white"
              />
              <button
                type="button"
                disabled={busy !== null}
                onClick={onDiscover}
                className="flex-1 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 rounded-lg px-3 py-2 text-xs font-bold flex items-center justify-center gap-1 text-white"
              >
                <Search className="w-3.5 h-3.5" />
                <span>{busy === "discover" ? "Discovering..." : "Discover"}</span>
              </button>
            </div>
          </div>
        </div>

        {/* Discovery Filters Row */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 pt-2 border-t border-slate-800/80">
          <div>
            <label className="text-xs text-slate-400">Neighborhood / District (Optional)</label>
            <input
              value={neighborhood}
              onChange={(e) => setNeighborhood(e.target.value)}
              placeholder="e.g. Midtown, Gulberg, Downtown"
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white"
            />
          </div>
          <div>
            <label className="text-xs text-slate-400">Keywords Filter (Optional)</label>
            <input
              value={keywords}
              onChange={(e) => setKeywords(e.target.value)}
              placeholder="e.g. 24/7, implant, family"
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white"
            />
          </div>
          <div className="md:col-span-2 flex flex-wrap items-end gap-4 pb-1 text-xs text-slate-300">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={requireWebsite}
                onChange={(e) => setRequireWebsite(e.target.checked)}
                className="rounded border-slate-700 bg-slate-950"
              />
              <span>Require Website</span>
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={requirePhone}
                onChange={(e) => setRequirePhone(e.target.checked)}
                className="rounded border-slate-700 bg-slate-950"
              />
              <span>Require Phone</span>
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={crawlWebsites}
                onChange={(e) => setCrawlWebsites(e.target.checked)}
                className="rounded border-slate-700 bg-slate-950"
              />
              <span>Auto-Crawl Websites</span>
            </label>
          </div>
        </div>

        {/* Collapsible User-Supplied URLs / Business List */}
        <div className="border-t border-slate-800/80 pt-3">
          <button
            type="button"
            onClick={() => setShowUserUrls((prev) => !prev)}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-400 hover:text-emerald-300"
          >
            {showUserUrls ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            <span>User-Supplied URLs / Business List ({userUrlsText.trim() ? "Configured" : "Optional"})</span>
          </button>
          {showUserUrls && (
            <div className="mt-2 space-y-2">
              <p className="text-[11px] text-slate-400">
                Enter one business per line as <code className="text-emerald-300">Business Name | https://example.com</code> or plain URLs (<code className="text-emerald-300">https://example.com</code>). When provided, Discovery ingests and crawls these targets first.
              </p>
              <textarea
                rows={4}
                value={userUrlsText}
                onChange={(e) => setUserUrlsText(e.target.value)}
                placeholder={"Bright Smile Dental | https://brightsmiledental.com\nhttps://downtownlawclinic.com"}
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-slate-200 font-mono"
              />
            </div>
          )}
        </div>
      </div>

      {/* Apollo CSV Import Bridge */}
      <div className="bg-slate-900 border border-blue-500/30 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="text-xs">
          <div className="font-bold text-blue-300">
            Apollo Free CSV Import Bridge (75 Free Web Credits/Mo)
          </div>
          <p className="text-slate-400 mt-0.5">
            Upload an Apollo.io CSV export directly into the Revenue Intelligence CRM &amp; AI Website Scanner using the country, city, and category selected above.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <a
            href="https://app.apollo.io/#/people"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 hover:border-blue-500 px-3 py-2 text-xs font-semibold text-blue-300"
          >
            <ExternalLink className="w-3.5 h-3.5" />
            <span>Apollo Free Web UI</span>
          </a>
          <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 px-3.5 py-2 text-xs font-bold text-white">
            <Upload className="w-3.5 h-3.5" />
            <span>{busy === "apollo_csv" ? "Importing CSV..." : "Import Apollo CSV (.csv)"}</span>
            <input
              type="file"
              accept=".csv,text/csv"
              disabled={busy !== null}
              onChange={handleCsvFileChange}
              className="hidden"
            />
          </label>
        </div>
      </div>

      {/* Discovered Prospects Table */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-white">
              Discovered Prospects in CRM ({leads.length})
            </h3>
            <p className="text-xs text-slate-400">
              Review source provenance, DNS MX health, website crawl cache, and trigger the 15-Agent Pipeline directly.
            </p>
          </div>
        </div>
        {leads.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-400 border border-slate-800 rounded-lg bg-slate-950">
            No prospects discovered yet. Run Discovery above or import an Apollo CSV.
          </div>
        ) : (
          <div className="max-h-96 overflow-auto border border-slate-800 rounded-lg">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950 text-slate-400 sticky top-0">
                <tr>
                  <th className="p-2.5">Business</th>
                  <th className="p-2.5">Source</th>
                  <th className="p-2.5">Phone</th>
                  <th className="p-2.5">Email &amp; MX</th>
                  <th className="p-2.5">Website &amp; Crawl Cache</th>
                  <th className="p-2.5">Score</th>
                  <th className="p-2.5 text-right">Quick Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {leads.map((l) => {
                  const cs = l.metadata?.crawl_summary;
                  const mxMeta = getMxBadgeMeta(cs?.email_mx_status);
                  const mxTitle = (cs?.email_mx_hosts || []).join(", ") || "No MX hosts checked yet";
                  const isSelected = l.id === selectedLeadId;
                  return (
                    <tr
                      key={l.id}
                      className={`hover:bg-slate-800/40 ${isSelected ? "bg-emerald-950/20" : ""}`}
                    >
                      <td className="p-2.5">
                        <div className="font-semibold text-white">{l.business_name}</div>
                        <div className="text-[11px] text-slate-400">
                          {l.category} • {l.city}, {l.country}
                        </div>
                      </td>
                      <td className="p-2.5">
                        <span className="px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-[10px] font-semibold text-slate-300">
                          {l.lead_source || "openstreetmap_live"}
                        </span>
                      </td>
                      <td className="p-2.5 font-mono text-[11px] text-slate-300">
                        {l.phone || <span className="text-slate-500">No phone</span>}
                      </td>
                      <td className="p-2.5">
                        <div className="text-slate-200 truncate max-w-[170px]">
                          {l.email || <span className="text-slate-500">No email</span>}
                        </div>
                        <span
                          title={mxTitle}
                          className={`inline-block mt-1 px-1.5 py-0.5 rounded text-[10px] font-semibold ${mxMeta.cls}`}
                        >
                          {mxMeta.label}
                        </span>
                      </td>
                      <td className="p-2.5">
                        {l.website ? (
                          <div className="space-y-1">
                            <a
                              href={l.website.startsWith("http") ? l.website : `https://${l.website}`}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-blue-400 hover:underline truncate max-w-[160px]"
                            >
                              <Globe className="w-3 h-3 shrink-0" />
                              <span className="truncate">{l.website.replace(/^https?:\/\//, "")}</span>
                            </a>
                            <div>
                              <span
                                className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-medium ${
                                  cs?.crawled_at
                                    ? "bg-cyan-950/70 text-cyan-300 border border-cyan-800"
                                    : "bg-slate-800 text-slate-400"
                                }`}
                              >
                                {cs?.crawled_at
                                  ? `Crawled (${cs.pages_crawled?.length || 0}p)`
                                  : "Not crawled"}
                              </span>
                            </div>
                          </div>
                        ) : (
                          <span className="text-slate-500">No website</span>
                        )}
                      </td>
                      <td className="p-2.5 font-mono font-bold text-emerald-400">
                        {l.interest_score ?? 0}/100
                      </td>
                      <td className="p-2.5 text-right">
                        <div className="inline-flex flex-wrap justify-end gap-1.5">
                          <button
                            type="button"
                            disabled={busy !== null || !l.website}
                            onClick={() => onCrawlLead(l.id, false)}
                            className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-[11px] font-semibold text-cyan-300"
                          >
                            {busy === `crawl_${l.id}` ? "Crawling..." : "Crawl"}
                          </button>
                          <button
                            type="button"
                            disabled={busy !== null}
                            onClick={() => onSelectAndRunPipeline(l.id)}
                            className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-[11px] font-bold text-white inline-flex items-center gap-1"
                          >
                            <Play className="w-3 h-3" />
                            <span>Select &amp; Run 15 Agents</span>
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Configurable Source Registry */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-white">
              Configurable Directory &amp; Public Registry Source Catalog ({filteredSources.length} Sources)
            </h3>
            <p className="text-xs text-slate-400">
              Tracks access method, robots.txt status, and ToS/anti-bot restrictions. Never bypasses CAPTCHAs or paywalls.
            </p>
          </div>
          <div className="flex gap-2">
            <input
              value={sourceRegionFilter}
              onChange={(e) => setSourceRegionFilter(e.target.value)}
              placeholder="Filter Region (Pakistan, UK, North America...)"
              className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white"
            />
            <select
              value={sourceVerticalFilter}
              onChange={(e) => setSourceVerticalFilter(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white"
            >
              <option value="">All Verticals</option>
              <option value="healthcare">Healthcare</option>
              <option value="legal">Legal</option>
              <option value="general">General B2B</option>
            </select>
          </div>
        </div>
        <div className="max-h-96 overflow-y-auto border border-slate-800 rounded-lg">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950 text-slate-400 sticky top-0">
              <tr>
                <th className="p-2.5">Source Name</th>
                <th className="p-2.5">Region</th>
                <th className="p-2.5">Vertical</th>
                <th className="p-2.5">Access Method</th>
                <th className="p-2.5">Availability / Compliance</th>
                <th className="p-2.5">Robots / Checked</th>
                <th className="p-2.5">Limitations</th>
                <th className="p-2.5 text-right">Probe</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {filteredSources.map((s) => (
                <tr key={s.key} className="hover:bg-slate-800/40">
                  <td className="p-2.5 font-semibold text-white">{s.name}</td>
                  <td className="p-2.5 text-slate-300">{s.region}</td>
                  <td className="p-2.5 uppercase text-slate-400">{s.vertical}</td>
                  <td className="p-2.5 text-slate-300">{s.access_method}</td>
                  <td className="p-2.5">
                    <span
                      className={`px-2 py-0.5 rounded text-[11px] font-medium ${
                        s.availability === "active_api" || s.availability === "permitted_public_web"
                          ? "bg-emerald-950 text-emerald-300 border border-emerald-700"
                          : s.availability.includes("restricted") || s.availability.includes("unavailable")
                          ? "bg-amber-950 text-amber-300 border border-amber-700"
                          : "bg-slate-800 text-slate-300"
                      }`}
                    >
                      {s.availability}
                    </span>
                  </td>
                  <td className="p-2.5">
                    <div className="text-[11px] text-slate-200 font-mono">
                      {s.robots_status || "unchecked"}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      {formatShortTimestamp(s.last_checked_at)}
                    </div>
                  </td>
                  <td className="p-2.5 text-slate-400">{s.extraction_limitations}</td>
                  <td className="p-2.5 text-right">
                    <button
                      type="button"
                      disabled={busy !== null}
                      onClick={() => onProbeSource(s.key)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-[11px] font-semibold text-emerald-300"
                    >
                      {busy === `probe_${s.key}` ? (
                        <RefreshCw className="w-3 h-3 animate-spin" />
                      ) : (
                        <Radar className="w-3 h-3" />
                      )}
                      <span>{busy === `probe_${s.key}` ? "Probing..." : "Probe"}</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
