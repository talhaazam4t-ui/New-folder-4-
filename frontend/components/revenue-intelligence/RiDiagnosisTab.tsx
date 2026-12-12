"use client";

import React, { useState } from "react";
import { Globe, MailCheck, RefreshCw, ShieldCheck } from "lucide-react";
import {
  RiLead,
  RiMxResult,
  formatShortTimestamp,
  getMxBadgeMeta,
} from "./types";

interface Props {
  selectedLead: RiLead | null;
  selectedLeadId: string;
  diagnosisData: any;
  evidenceList: any[];
  busy: string | null;
  lastCrawlResult: any;
  adhocMxResult: RiMxResult | null;
  onCrawlLead: (leadId: string, forceRefresh: boolean) => void;
  onCheckLeadMx: (leadId: string) => void;
  onCheckAdhocMx: (emailOrDomain: string) => void;
  shopperPhone: string;
  setShopperPhone: (v: string) => void;
  shopperBasis: string;
  setShopperBasis: (v: string) => void;
  shopperOutcome: string;
  setShopperOutcome: (v: string) => void;
  onLogSecretShopper: () => void;
  calcCalls: number;
  setCalcCalls: (v: number) => void;
  calcUnans: number;
  setCalcUnans: (v: number) => void;
  calcConv: number;
  setCalcConv: (v: number) => void;
  calcValue: number;
  setCalcValue: (v: number) => void;
  calcResult: any;
  onRunCalculator: () => void;
}

export function RiDiagnosisTab({
  selectedLead,
  selectedLeadId,
  diagnosisData,
  evidenceList,
  busy,
  lastCrawlResult,
  adhocMxResult,
  onCrawlLead,
  onCheckLeadMx,
  onCheckAdhocMx,
  shopperPhone,
  setShopperPhone,
  shopperBasis,
  setShopperBasis,
  shopperOutcome,
  setShopperOutcome,
  onLogSecretShopper,
  calcCalls,
  setCalcCalls,
  calcUnans,
  setCalcUnans,
  calcConv,
  setCalcConv,
  calcValue,
  setCalcValue,
  calcResult,
  onRunCalculator,
}: Props) {
  const [adhocTarget, setAdhocTarget] = useState("");

  const crawlSummary =
    lastCrawlResult && lastCrawlResult.lead_id === selectedLeadId
      ? lastCrawlResult
      : selectedLead?.metadata?.crawl_summary || null;
  const mxStatus = crawlSummary?.email_mx_status || "unchecked";
  const mxHosts: string[] = crawlSummary?.email_mx_hosts || [];
  const mxMeta = getMxBadgeMeta(mxStatus);

  return (
    <div className="space-y-6">
      {/* Website Crawl, /sitemap.xml & 24h Cache Telemetry Card + Cloudflare DoH MX Card */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <Globe className="w-4 h-4 text-cyan-400" />
              <span>Website Crawl &amp; /sitemap.xml Telemetry</span>
            </h3>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={!selectedLeadId || !selectedLead?.website || busy !== null}
                title={!selectedLead?.website ? "Add a website URL to crawl" : "Crawl using 24h cache"}
                onClick={() => onCrawlLead(selectedLeadId, false)}
                className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-xs font-semibold text-cyan-300"
              >
                {busy === `crawl_${selectedLeadId}` ? "Crawling..." : "Crawl (Use 24h Cache)"}
              </button>
              <button
                type="button"
                disabled={!selectedLeadId || !selectedLead?.website || busy !== null}
                title={!selectedLead?.website ? "Add a website URL to crawl" : "Force fresh website crawl"}
                onClick={() => onCrawlLead(selectedLeadId, true)}
                className="px-2.5 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-xs font-bold text-white inline-flex items-center gap-1"
              >
                <RefreshCw className={`w-3 h-3 ${busy === `crawl_${selectedLeadId}` ? "animate-spin" : ""}`} />
                <span>Force Re-Crawl</span>
              </button>
            </div>
          </div>

          {!selectedLead ? (
            <p className="text-xs text-slate-400">Select a prospect above to inspect crawl telemetry.</p>
          ) : crawlSummary ? (
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <div className="p-2.5 rounded bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Pages Crawled</div>
                  <div className="text-sm font-bold text-white mt-0.5">
                    {crawlSummary.pages_crawled?.length ?? 0}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-400">/sitemap.xml URLs</div>
                  <div className="text-sm font-bold text-cyan-300 mt-0.5">
                    {crawlSummary.sitemap_urls_discovered ?? 0}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Robots Status</div>
                  <div className="text-[11px] font-semibold text-emerald-300 mt-0.5 truncate" title={crawlSummary.robots_status}>
                    {crawlSummary.robots_status || "unchecked"}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Cache State</div>
                  <div className="text-[11px] font-semibold text-slate-200 mt-0.5">
                    {crawlSummary.cached ? "24h Cache Hit" : "Live Crawl"}{" "}
                    <span className="block text-[10px] text-slate-400">
                      {formatShortTimestamp(crawlSummary.crawled_at)}
                    </span>
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                <span className="text-slate-400 font-semibold">Booking Systems:</span>
                {(crawlSummary.booking_systems || []).length > 0 ? (
                  crawlSummary.booking_systems.map((b: string) => (
                    <span key={b} className="px-2 py-0.5 rounded bg-emerald-950/60 border border-emerald-700 text-emerald-300 text-[11px]">
                      {b}
                    </span>
                  ))
                ) : (
                  <span className="text-amber-300">None detected (booking friction)</span>
                )}
              </div>

              <div className="flex flex-wrap gap-2">
                <span className="text-slate-400 font-semibold">Support Channels:</span>
                {(crawlSummary.support_channels || []).length > 0 ? (
                  crawlSummary.support_channels.map((ch: string) => (
                    <span key={ch} className="px-2 py-0.5 rounded bg-blue-950/60 border border-blue-700 text-blue-300 text-[11px]">
                      {ch}
                    </span>
                  ))
                ) : (
                  <span className="text-slate-400">None detected</span>
                )}
              </div>
            </div>
          ) : !selectedLead.website ? (
            <p className="text-xs text-amber-300">
              Add a website URL to crawl &mdash; this prospect currently has no website on file.
            </p>
          ) : (
            <p className="text-xs text-slate-400">
              Website not crawled yet ({selectedLead.website}). Click Crawl above to fetch `/sitemap.xml` &amp; public subpages.
            </p>
          )}
        </div>

        {/* Cloudflare DoH Email MX Check Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <MailCheck className="w-4 h-4 text-emerald-400" />
              <span>Cloudflare DoH Email MX Check</span>
            </h3>
            <button
              type="button"
              disabled={!selectedLeadId || busy !== null}
              onClick={() => onCheckLeadMx(selectedLeadId)}
              className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-bold text-white"
            >
              {busy === `mx_${selectedLeadId}` ? "Checking MX..." : "Check Lead Email MX"}
            </button>
          </div>

          <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-slate-300">
                Target: <b>{selectedLead?.email || selectedLead?.website || "None"}</b>
              </span>
              <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${mxMeta.cls}`}>
                {mxMeta.label}
              </span>
            </div>
            <div className="text-slate-400">
              MX Hosts:{" "}
              <span className="font-mono text-slate-200">
                {mxHosts.length > 0 ? mxHosts.join(", ") : "None recorded"}
              </span>
            </div>
            <div className="flex items-center gap-1.5 text-[11px] text-amber-300">
              <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
              <span>
                verified: false — DNS MX lookup confirms domain mail routing only, never SMTP mailbox deliverability.
              </span>
            </div>
          </div>

          {/* Ad-Hoc Domain / Email MX Lookup */}
          <div className="space-y-2 pt-2 border-t border-slate-800/80">
            <label className="text-xs text-slate-400 block">Ad-Hoc Domain / Email MX Lookup</label>
            <div className="flex gap-2">
              <input
                value={adhocTarget}
                onChange={(e) => setAdhocTarget(e.target.value)}
                placeholder="e.g. info@clinic.com or https://example.com"
                className="flex-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white"
              />
              <button
                type="button"
                disabled={!adhocTarget.trim() || busy !== null}
                onClick={() => onCheckAdhocMx(adhocTarget.trim())}
                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-xs font-semibold text-white"
              >
                {busy === "mx_adhoc" ? "Looking up..." : "Lookup MX"}
              </button>
            </div>
            {adhocMxResult && (
              <div className="p-2.5 rounded bg-slate-950 border border-slate-800 text-xs flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-mono text-white">{adhocMxResult.domain || "—"}</span>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    Hosts: {adhocMxResult.mx_hosts?.length ? adhocMxResult.mx_hosts.join(", ") : "None"} • verified:{" "}
                    {String(adhocMxResult.verified)}
                  </div>
                </div>
                <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${getMxBadgeMeta(adhocMxResult.mx_status).cls}`}>
                  {adhocMxResult.mx_status}
                </span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Missed-Call Score & Signals */}
      {diagnosisData && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-xs px-2.5 py-1 rounded bg-amber-950 text-amber-300 border border-amber-700 font-semibold">
                {diagnosisData.audit_label}
              </span>
              <h3 className="text-lg font-bold text-white mt-2">
                Missed-Call Revenue-Loss Score: {diagnosisData.score}/100{" "}
                {diagnosisData.qualified ? "(QUALIFIED 70+)" : "(Below 70 Threshold)"}
              </h3>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {(diagnosisData.missed_call_signals || []).map((sig: any, idx: number) => (
              <div key={idx} className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                <div className="text-xs font-bold text-amber-400">
                  [{sig.severity?.toUpperCase()} - {sig.kind}] {sig.title}
                </div>
                <div className="text-xs text-slate-300 mt-1">{sig.detail}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Evidence Ledger (Fact vs Observation vs Inference) */}
      {evidenceList.length > 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
          <h3 className="text-sm font-bold text-white">
            Verifiable Evidence Ledger (Facts, Observations &amp; Inferences Separated)
          </h3>
          <div className="space-y-2 max-h-60 overflow-y-auto">
            {evidenceList.map((ev) => (
              <div key={ev.id} className="p-2.5 rounded bg-slate-950 border border-slate-800 text-xs flex justify-between gap-3">
                <div>
                  <span className="uppercase font-bold text-emerald-400 mr-2">[{ev.kind}]</span>
                  <b className="text-white">{ev.field}:</b> <span className="text-slate-300">{ev.value}</span>
                </div>
                <span className="text-slate-500 shrink-0">
                  {ev.source_type} ({Math.round((ev.confidence || 0.8) * 100)}%)
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Authorized Secret Shopper Call Audit Form */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <h3 className="text-base font-bold text-white">
          Authorized Secret Shopper Call Audit (Never Auto-Calls Prospects)
        </h3>
        <p className="text-xs text-slate-400">
          Log results from a tenant-owned, sandbox, or explicitly authorized test line to upgrade the prospect&apos;s report from &ldquo;Public Website Audit&rdquo; to &ldquo;Verified Call Test&rdquo;.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <label className="text-xs text-slate-400">Authorized Line (E.164)</label>
            <input
              value={shopperPhone}
              onChange={(e) => setShopperPhone(e.target.value)}
              placeholder="+1 212-555-0199"
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="text-xs text-slate-400">Authorization Basis</label>
            <select
              value={shopperBasis}
              onChange={(e) => setShopperBasis(e.target.value)}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            >
              <option value="sandbox_test_line">Sandbox Test Line</option>
              <option value="tenant_owned_number">Tenant-Owned Number</option>
              <option value="written_client_authorization">Written Client Authorization</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-400">Call Outcome</label>
            <select
              value={shopperOutcome}
              onChange={(e) => setShopperOutcome(e.target.value)}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            >
              <option value="voicemail">Went to Voicemail</option>
              <option value="no_answer">No Answer / Rang Out</option>
              <option value="busy">Line Busy</option>
              <option value="answered">Answered Live</option>
              <option value="human_handoff">Human Handoff Verified</option>
            </select>
          </div>
          <div className="flex items-end">
            <button
              type="button"
              disabled={!selectedLeadId || busy !== null}
              onClick={onLogSecretShopper}
              className="w-full bg-amber-600 hover:bg-amber-500 disabled:opacity-50 rounded-lg px-3 py-2 text-xs font-bold text-white"
            >
              Record Authorized Call Audit
            </button>
          </div>
        </div>
      </div>

      {/* Transparent Revenue-Loss Scenario Calculator */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <h3 className="text-base font-bold text-white">
          Transparent Revenue-Loss Scenario Calculator (Low / Medium / High Assumptions)
        </h3>
        <p className="text-xs text-amber-300">
          All inputs below are explicitly labeled as assumptions. Results represent illustrative mathematical scenarios, never actual historical lost revenue.
        </p>
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <div>
            <label className="text-xs text-slate-400">Assumed Calls/Day</label>
            <input
              type="number"
              value={calcCalls}
              onChange={(e) => setCalcCalls(Number(e.target.value))}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="text-xs text-slate-400">Assumed Unanswered (0-1)</label>
            <input
              type="number"
              step="0.02"
              value={calcUnans}
              onChange={(e) => setCalcUnans(Number(e.target.value))}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="text-xs text-slate-400">Assumed Conversion (0-1)</label>
            <input
              type="number"
              step="0.02"
              value={calcConv}
              onChange={(e) => setCalcConv(Number(e.target.value))}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="text-xs text-slate-400">Assumed Client Value (USD)</label>
            <input
              type="number"
              value={calcValue}
              onChange={(e) => setCalcValue(Number(e.target.value))}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>
          <div className="flex items-end">
            <button
              type="button"
              disabled={busy !== null}
              onClick={onRunCalculator}
              className="w-full bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 rounded-lg px-3 py-2 text-xs font-bold text-white"
            >
              Calculate Scenarios
            </button>
          </div>
        </div>
        {calcResult && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-3">
            {Object.values(calcResult.scenarios || {}).map((sc: any, i: number) => (
              <div key={i} className="p-4 rounded-lg bg-slate-950 border border-slate-800">
                <div className="text-xs font-bold text-emerald-400">{sc.scenario}</div>
                <div className="text-lg font-bold text-white mt-1">
                  ${Number(sc.potential_monthly_revenue_opportunity_usd || 0).toLocaleString()} / mo
                </div>
                <div className="text-xs text-slate-400 mt-1">
                  Missed Calls/Mo: {sc.potential_missed_enquiries_per_month} | Lost Clients/Mo:{" "}
                  {sc.potential_lost_customers_per_month}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
