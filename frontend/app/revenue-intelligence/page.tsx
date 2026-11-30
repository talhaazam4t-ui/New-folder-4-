"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminNavbar } from "@/components/admin/AdminNavbar";
import { AdminSidebar } from "@/components/admin/AdminSidebar";
import { Navbar } from "@/components/shared/Navbar";
import { Sidebar } from "@/components/shared/Sidebar";
import { apiRequest } from "@/lib/api";
import { getActiveTenant, getAuthToken, isSuperAdminUser, setActiveTenant } from "@/lib/auth";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Building2,
  CheckCircle2,
  DollarSign,
  Download,
  FileText,
  Globe,
  Layers,
  Play,
  PhoneMissed,
  RefreshCw,
  Search,
  Settings,
  ShieldAlert,
  Sparkles,
  Target,
  Video,
  XCircle,
} from "lucide-react";

type RiTab =
  | "overview"
  | "discovery"
  | "competitors"
  | "diagnosis"
  | "pdf_proposals"
  | "demo_studio"
  | "approvals"
  | "agents_jobs"
  | "settings_cost";

export default function RevenueIntelligencePage() {
  const [activeTab, setActiveTab] = useState<RiTab>("overview");
  const [isAdminView, setIsAdminView] = useState(false);
  const [tenants, setTenants] = useState<any[]>([]);
  const [activeTenantId, setActiveTenantId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const [overview, setOverview] = useState<any>(null);
  const [sources, setSources] = useState<any[]>([]);
  const [leads, setLeads] = useState<any[]>([]);
  const [selectedLeadId, setSelectedLeadId] = useState<string>("");
  const [diagnosisData, setDiagnosisData] = useState<any>(null);
  const [competitorData, setCompetitorData] = useState<any>(null);
  const [evidenceList, setEvidenceList] = useState<any[]>([]);
  const [marketReport, setMarketReport] = useState<any>(null);
  const [demos, setDemos] = useState<any[]>([]);
  const [assets, setAssets] = useState<any[]>([]);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [suppressions, setSuppressions] = useState<any[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [agentLogs, setAgentLogs] = useState<any[]>([]);
  const [riSettings, setRiSettings] = useState<any>(null);
  const [calcResult, setCalcResult] = useState<any>(null);

  // Discovery Form
  const [country, setCountry] = useState("USA");
  const [city, setCity] = useState("New York");
  const [category, setCategory] = useState("Dental Clinic");
  const [specialty, setSpecialty] = useState("");
  const [maxResults, setMaxResults] = useState(10);
  const [sourceRegionFilter, setSourceRegionFilter] = useState("");
  const [sourceVerticalFilter, setSourceVerticalFilter] = useState("");

  // Demo Studio Form
  const [demoType, setDemoType] = useState("ai_receptionist");
  const [demoDuration, setDemoDuration] = useState(60);
  const [demoVoice, setDemoVoice] = useState("auto");

  // Revenue Calculator Form (synced with Dental Clinic baseline benchmark: 28 calls/day)
  const [calcCalls, setCalcCalls] = useState(28);
  const [calcUnans, setCalcUnans] = useState(0.22);
  const [calcConv, setCalcConv] = useState(0.25);
  const [calcValue, setCalcValue] = useState(950);

  // Secret Shopper Authorized Test Call Form
  const [shopperPhone, setShopperPhone] = useState("");
  const [shopperBasis, setShopperBasis] = useState("sandbox_test_line");
  const [shopperOutcome, setShopperOutcome] = useState("voicemail");
  const [shopperNotes, setShopperNotes] = useState("");

  // Authenticated Asset Preview (Inline MP4/GIF Player + Draft Editor)
  const [videoPreviewByDemo, setVideoPreviewByDemo] = useState<
    Record<string, { url: string; contentType: string }>
  >({});
  const [editingApprovalId, setEditingApprovalId] = useState<string | null>(null);
  const [editSubject, setEditSubject] = useState("");
  const [editBody, setEditBody] = useState("");

  const loadCoreData = useCallback(async () => {
    const token = getAuthToken();
    if (!token) {
      window.location.href = "/login";
      return;
    }
    const adminMode = isSuperAdminUser();
    setIsAdminView(adminMode);

    let tenant = getActiveTenant();
    if (adminMode) {
      try {
        const tRes = await apiRequest<any>("/api/v1/admin/tenants");
        const list = (Array.isArray(tRes?.data) ? tRes.data : []).filter(
          (x: any) => x.status !== "suspended"
        );
        setTenants(list);
        if ((!tenant?.id || !list.some((x: any) => x.id === tenant?.id)) && list.length > 0) {
          tenant = list[0];
          setActiveTenant(list[0], false);
        }
      } catch {
        // Fallback to existing active tenant if admin tenants call fails
      }
    } else if (!tenant?.id) {
      try {
        const tRes = await apiRequest<any>("/api/v1/tenants");
        const list = Array.isArray(tRes) ? tRes : Array.isArray(tRes?.data) ? tRes.data : [];
        if (list.length > 0) {
          tenant = list[0];
          setActiveTenant(list[0], true);
        }
      } catch {
        // Ignore
      }
    }

    if (!tenant?.id) {
      setLoading(false);
      return;
    }
    setActiveTenantId(tenant.id);
    setLoading(true);
    try {
      const [ovRes, srcRes, leadsRes, appRes, jobRes, logRes, assetRes, demoRes, setRes, supRes] =
        await Promise.all([
          apiRequest<any>("/api/v1/revenue-intelligence/overview"),
          apiRequest<any>("/api/v1/revenue-intelligence/sources"),
          apiRequest<any>("/api/v1/lead-hunter/leads"),
          apiRequest<any>("/api/v1/revenue-intelligence/approvals"),
          apiRequest<any>("/api/v1/revenue-intelligence/jobs"),
          apiRequest<any>("/api/v1/revenue-intelligence/agent-logs"),
          apiRequest<any>("/api/v1/revenue-intelligence/assets"),
          apiRequest<any>("/api/v1/revenue-intelligence/demos"),
          apiRequest<any>("/api/v1/revenue-intelligence/settings"),
          apiRequest<any>("/api/v1/revenue-intelligence/suppression"),
        ]);
      setOverview(ovRes?.data || null);
      setSources(srcRes?.data || []);
      const leadList = leadsRes?.data || [];
      setLeads(leadList);
      if (leadList.length > 0 && !selectedLeadId) {
        setSelectedLeadId(leadList[0].id);
      }
      setApprovals(appRes?.data || []);
      setJobs(jobRes?.data || []);
      setAgentLogs(logRes?.data || []);
      setAssets(assetRes?.data || []);
      setDemos(demoRes?.data || []);
      setRiSettings(setRes?.data || null);
      setSuppressions(supRes?.data || []);
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Failed to load Revenue Intelligence data" });
    } finally {
      setLoading(false);
    }
  }, [selectedLeadId]);

  useEffect(() => {
    loadCoreData();
  }, [loadCoreData]);

  const handleDiscover = async () => {
    setBusy("discover");
    setBanner(null);
    try {
      const res = await apiRequest<any>("/api/v1/revenue-intelligence/discover", {
        method: "POST",
        body: JSON.stringify({
          country,
          city,
          category,
          specialty: specialty || undefined,
          max_results: maxResults,
          crawl_websites: true,
        }),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Discovery failed on server" });
        return;
      }
      setBanner({
        type: "ok",
        text: `Discovered ${res?.data?.discovered_count || 0} real businesses (${res?.data?.crawled_websites_count || 0} websites crawled).`,
      });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Discovery failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleRunFullPipeline = async (leadId: string) => {
    if (!leadId) return;
    setBusy(`pipeline_${leadId}`);
    setBanner(null);
    try {
      const res = await apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/run-pipeline`, {
        method: "POST",
        body: JSON.stringify({
          demo_type: demoType,
          demo_duration: demoDuration,
          use_ai_router: false,
        }),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "15-Agent Pipeline failed on server" });
        return;
      }
      setBanner({
        type: "ok",
        text: `15-Agent Pipeline finished for ${res?.data?.business_name}: Score ${res?.data?.score}/100 | PDF, Proposal & 8-Scene Demo generated!`,
      });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Pipeline execution failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleDiagnoseLead = async (leadId: string) => {
    if (!leadId) return;
    setBusy(`diag_${leadId}`);
    try {
      const [dRes, cRes, eRes, mRes] = await Promise.all([
        apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/diagnose`, { method: "POST" }),
        apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/competitors`, { method: "POST" }),
        apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/evidence`),
        apiRequest<any>("/api/v1/revenue-intelligence/market-report"),
      ]);
      setDiagnosisData(dRes?.data || null);
      setCompetitorData(cRes?.data || null);
      setEvidenceList(eRes?.data || []);
      setMarketReport(mRes?.data || null);
      setBanner({ type: "ok", text: `Diagnosis & Competitor SWOT completed (Score: ${dRes?.data?.score}/100).` });
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Diagnosis failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleGeneratePdfAndProposal = async (leadId: string) => {
    if (!leadId) return;
    setBusy(`pdf_${leadId}`);
    try {
      await apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/generate-pdf`, { method: "POST" });
      await apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/generate-proposal`, { method: "POST" });
      setBanner({ type: "ok", text: "18-Section Branded Audit PDF & Personalized Proposal PDF generated!" });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "PDF generation failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleGenerateDemo = async (leadId: string) => {
    if (!leadId) return;
    setBusy(`demo_${leadId}`);
    try {
      await apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/generate-demo`, {
        method: "POST",
        body: JSON.stringify({
          demo_type: demoType,
          duration_seconds: demoDuration,
          voice: demoVoice,
        }),
      });
      setBanner({ type: "ok", text: "8-Scene Personalized Video Demo, WAV Audio & WebVTT Subtitles rendered!" });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Demo generation failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleApprovalDecision = async (itemId: string, decision: string) => {
    setBusy(`app_${itemId}`);
    try {
      await apiRequest<any>(`/api/v1/revenue-intelligence/approvals/${itemId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      setBanner({ type: "ok", text: `Outreach item marked '${decision}'.` });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Approval action failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleSendApproved = async (itemId: string) => {
    setBusy(`send_${itemId}`);
    try {
      await apiRequest<any>(`/api/v1/revenue-intelligence/approvals/${itemId}/send`, { method: "POST" });
      setBanner({ type: "ok", text: "Approved outreach dispatched with full compliance logging!" });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Dispatch blocked by compliance guardrails" });
    } finally {
      setBusy(null);
    }
  };

  const handleRunCalculator = async () => {
    setBusy("calc");
    try {
      const res = await apiRequest<any>("/api/v1/revenue-intelligence/revenue-calculator", {
        method: "POST",
        body: JSON.stringify({
          category,
          estimated_inbound_calls_per_day: calcCalls,
          estimated_unanswered_call_pct: calcUnans,
          estimated_conversion_rate_pct: calcConv,
          estimated_average_customer_value_usd: calcValue,
          working_days_per_month: 24,
        }),
      });
      setCalcResult(res?.data || null);
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Calculator failed" });
    } finally {
      setBusy(null);
    }
  };

  const fetchAuthenticatedBlob = async (
    assetId: string
  ): Promise<{ url: string; contentType: string } | null> => {
    const token = getAuthToken();
    const tid = activeTenantId || getActiveTenant()?.id;
    if (!token || !tid) return null;
    const resp = await fetch(`/api/v1/revenue-intelligence/assets/${assetId}/download`, {
      headers: {
        Authorization: `Bearer ${token}`,
        "X-Tenant-ID": tid,
      },
    });
    if (!resp.ok) {
      throw new Error(`Failed to fetch asset (${resp.status})`);
    }
    const contentType = resp.headers.get("content-type") || "application/octet-stream";
    const blob = await resp.blob();
    return { url: URL.createObjectURL(blob), contentType };
  };

  const handleDownloadOrOpenAsset = async (assetId: string, filename?: string, openInNewTab = true) => {
    setBusy(`asset_${assetId}`);
    try {
      const res = await fetchAuthenticatedBlob(assetId);
      if (!res) return;
      if (openInNewTab) {
        window.open(res.url, "_blank", "noopener,noreferrer");
      } else {
        const a = document.createElement("a");
        a.href = res.url;
        a.download = filename || `talox_asset_${assetId.slice(0, 8)}`;
        a.click();
      }
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Asset download failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleLoadInlineVideo = async (demoId: string, videoAssetId: string) => {
    setBusy(`vid_${demoId}`);
    try {
      const res = await fetchAuthenticatedBlob(videoAssetId);
      if (res) {
        setVideoPreviewByDemo((prev) => ({ ...prev, [demoId]: res }));
      }
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Failed to load video preview" });
    } finally {
      setBusy(null);
    }
  };

  const handleLogSecretShopper = async () => {
    if (!selectedLeadId || !shopperPhone.trim()) {
      setBanner({ type: "err", text: "Select a prospect and enter an authorized test phone number." });
      return;
    }
    setBusy("shopper");
    try {
      await apiRequest<any>(`/api/v1/revenue-intelligence/leads/${selectedLeadId}/secret-shopper`, {
        method: "POST",
        body: JSON.stringify({
          tested_number: shopperPhone.trim(),
          authorization_basis: shopperBasis,
          scenario: "After-hours new patient/client appointment inquiry",
          outcome: shopperOutcome,
          after_hours: true,
          notes: shopperNotes,
        }),
      });
      setBanner({
        type: "ok",
        text: "Authorized Secret Shopper call audit recorded! Re-running diagnosis to update Verified Call Audit label...",
      });
      setShopperPhone("");
      setShopperNotes("");
      await handleDiagnoseLead(selectedLeadId);
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Failed to record Secret Shopper test" });
    } finally {
      setBusy(null);
    }
  };

  const handleSaveEditedApproval = async (itemId: string) => {
    setBusy(`edit_${itemId}`);
    try {
      await apiRequest<any>(`/api/v1/revenue-intelligence/approvals/${itemId}/decide`, {
        method: "POST",
        body: JSON.stringify({
          decision: "edit",
          edited_subject: editSubject,
          edited_body: editBody,
        }),
      });
      setEditingApprovalId(null);
      setBanner({ type: "ok", text: "Outreach draft updated cleanly." });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Failed to save edited draft" });
    } finally {
      setBusy(null);
    }
  };

  const handleExportJson = () => {
    const payload = {
      exported_at: new Date().toISOString(),
      overview,
      leads_count: leads.length,
      leads,
      approvals,
      assets,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `talox_revenue_intelligence_export.json`;
    a.click();
  };

  const filteredSources = sources.filter((s) => {
    if (sourceRegionFilter && !s.region.toLowerCase().includes(sourceRegionFilter.toLowerCase())) return false;
    if (sourceVerticalFilter && s.vertical.toLowerCase() !== sourceVerticalFilter.toLowerCase()) return false;
    return true;
  });

  const kpis = overview?.kpis || {};
  const cost = overview?.cost_and_usage_telemetry || {};

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {isAdminView ? <AdminNavbar /> : <Navbar />}
      <div className="flex flex-1">
        {isAdminView ? <AdminSidebar currentPath="/revenue-intelligence" /> : <Sidebar currentPath="/revenue-intelligence" />}
        <main className="flex-1 p-6 max-w-7xl mx-auto w-full space-y-6">
          {/* Header */}
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 border-b border-slate-800 pb-4">
            <div>
              <div className="flex items-center gap-2 text-emerald-400 text-xs font-semibold uppercase tracking-wider">
                <Sparkles className="w-4 h-4" />
                Talox Autonomous Revenue Intelligence &amp; Client Acquisition Network
              </div>
              <h1 className="text-2xl font-bold text-white mt-1">
                15-Agent Client Hunter, Competitor SWOT, Missed-Call Scoring &amp; PDF/Video Demo Studio
              </h1>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {isAdminView && tenants.length > 0 && (
                <select
                  value={activeTenantId}
                  onChange={(e) => {
                    const picked = tenants.find((t) => t.id === e.target.value);
                    if (picked) {
                      setActiveTenant(picked, false);
                      setActiveTenantId(picked.id);
                      setSelectedLeadId("");
                      loadCoreData();
                    }
                  }}
                  className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs font-semibold text-white"
                >
                  {tenants.map((t) => (
                    <option key={t.id} value={t.id}>
                      Workspace: {t.name} ({t.industry || "General"})
                    </option>
                  ))}
                </select>
              )}
              <button
                onClick={handleExportJson}
                className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" /> Export Report JSON
              </button>
              <button
                onClick={loadCoreData}
                className="px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-semibold flex items-center gap-1.5"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh Network
              </button>
            </div>
          </div>

          {banner && (
            <div
              className={`p-3.5 rounded-lg border text-sm flex items-center justify-between ${
                banner.type === "ok"
                  ? "bg-emerald-950/60 border-emerald-700 text-emerald-200"
                  : "bg-red-950/60 border-red-700 text-red-200"
              }`}
            >
              <span>{banner.text}</span>
              <button onClick={() => setBanner(null)} className="text-xs underline ml-4">
                Dismiss
              </button>
            </div>
          )}

          {/* Prospect Selector Bar */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 flex-1 min-w-[260px]">
              <Building2 className="w-5 h-5 text-emerald-400 shrink-0" />
              <div className="flex-1">
                <label className="text-xs text-slate-400 block">Active Prospect in Focus (CRM Pipeline)</label>
                <select
                  value={selectedLeadId}
                  onChange={(e) => setSelectedLeadId(e.target.value)}
                  className="mt-1 w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-sm text-white"
                >
                  {leads.length === 0 && <option value="">No prospects yet — Run Discovery first</option>}
                  {leads.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.business_name} ({l.category} — {l.city}, {l.country}) | Score: {l.interest_score || 50}/100
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                disabled={!selectedLeadId || busy !== null}
                onClick={() => handleDiagnoseLead(selectedLeadId)}
                className="px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-xs font-semibold flex items-center gap-1.5"
              >
                <PhoneMissed className="w-3.5 h-3.5" /> Diagnose &amp; Score (0-100)
              </button>
              <button
                disabled={!selectedLeadId || busy !== null}
                onClick={() => handleGeneratePdfAndProposal(selectedLeadId)}
                className="px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold flex items-center gap-1.5"
              >
                <FileText className="w-3.5 h-3.5" /> 18-Section PDF &amp; Proposal
              </button>
              <button
                disabled={!selectedLeadId || busy !== null}
                onClick={() => handleGenerateDemo(selectedLeadId)}
                className="px-3 py-2 rounded-lg bg-purple-600 hover:bg-purple-500 disabled:opacity-50 text-xs font-semibold flex items-center gap-1.5"
              >
                <Video className="w-3.5 h-3.5" /> Render 8-Scene Video Demo
              </button>
              <button
                disabled={!selectedLeadId || busy !== null}
                onClick={() => handleRunFullPipeline(selectedLeadId)}
                className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-bold flex items-center gap-1.5"
              >
                <Play className="w-3.5 h-3.5" /> Run All 15 Agents
              </button>
            </div>
          </div>

          {/* Navigation Tabs covering all 22 operational modules */}
          <div className="flex flex-wrap gap-1.5 border-b border-slate-800 pb-2">
            {[
              { id: "overview", label: "1. Overview & 15 Agents", icon: Layers },
              { id: "discovery", label: "2. Market & Client Discovery (95+ Sources)", icon: Globe },
              { id: "competitors", label: "3. Competitor SWOT & Market Gaps", icon: BarChart3 },
              { id: "diagnosis", label: "4. Website Audit, Missed-Call & Revenue Calc", icon: PhoneMissed },
              { id: "pdf_proposals", label: "5. 18-Section PDF Reports & Proposal Studio", icon: FileText },
              { id: "demo_studio", label: "6. Native AI Demo Studio & Video Library", icon: Video },
              { id: "approvals", label: "7. HITL Outreach Approval & Suppression", icon: ShieldAlert },
              { id: "agents_jobs", label: "8. Agent Logs & Background Jobs", icon: Activity },
              { id: "settings_cost", label: "9. Provider Settings & Cost Monitor", icon: Settings },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  onClick={() => setActiveTab(t.id as RiTab)}
                  className={`px-3 py-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
                    activeTab === t.id
                      ? "bg-emerald-600 text-white"
                      : "bg-slate-900 text-slate-400 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {t.label}
                </button>
              );
            })}
          </div>

          {/* TAB 1: OVERVIEW & 15 AGENTS */}
          {activeTab === "overview" && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
                {[
                  { label: "Prospects in CRM", val: kpis.total_prospects_in_crm ?? leads.length },
                  { label: "Businesses Diagnosed", val: kpis.businesses_diagnosed ?? 0 },
                  { label: "Qualified (Score 70+)", val: kpis.qualified_leads_70_plus ?? 0 },
                  { label: "18-Sec PDFs & Proposals", val: kpis.personalized_pdfs_generated ?? assets.length },
                  { label: "8-Scene Video Demos", val: kpis.personalized_video_demos ?? demos.length },
                  { label: "Pending HITL Approvals", val: kpis.pending_human_approvals ?? approvals.length },
                ].map((c, idx) => (
                  <div key={idx} className="bg-slate-900 border border-slate-800 rounded-xl p-4">
                    <div className="text-xs text-slate-400">{c.label}</div>
                    <div className="text-2xl font-bold text-white mt-1">{c.val}</div>
                  </div>
                ))}
              </div>

              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
                <h2 className="text-base font-bold text-white mb-3">
                  15 Specialized Autonomous Revenue Intelligence Agents
                </h2>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {(overview?.agents || []).map((ag: any) => (
                    <div key={ag.slug} className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                      <div className="text-xs font-bold text-emerald-400">{ag.name}</div>
                      <div className="text-xs text-slate-400 mt-1">{ag.responsibility}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: DISCOVERY & 95+ CONFIGURABLE SOURCES */}
          {activeTab === "discovery" && (
            <div className="space-y-6">
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
                <h2 className="text-base font-bold text-white">
                  Native Multi-Source Client Discovery (OpenStreetMap + CMS NPI Public Registry + User URLs)
                </h2>
                <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
                  <div>
                    <label className="text-xs text-slate-400">Country</label>
                    <select
                      value={country}
                      onChange={(e) => setCountry(e.target.value)}
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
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
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-slate-400">Industry / Category</label>
                    <select
                      value={category}
                      onChange={(e) => setCategory(e.target.value)}
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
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
                    <label className="text-xs text-slate-400">Specialty / Keywords (Optional)</label>
                    <input
                      value={specialty}
                      onChange={(e) => setSpecialty(e.target.value)}
                      placeholder="e.g. Invisalign, IVF, Immigration"
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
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
                        className="w-20 bg-slate-950 border border-slate-700 rounded-lg px-2 py-2 text-sm"
                      />
                      <button
                        disabled={busy !== null}
                        onClick={handleDiscover}
                        className="flex-1 bg-emerald-600 hover:bg-emerald-500 rounded-lg px-3 py-2 text-xs font-bold flex items-center justify-center gap-1"
                      >
                        <Search className="w-3.5 h-3.5" /> Discover
                      </button>
                    </div>
                  </div>
                </div>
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
                      className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs"
                    />
                    <select
                      value={sourceVerticalFilter}
                      onChange={(e) => setSourceVerticalFilter(e.target.value)}
                      className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs"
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
                        <th className="p-2.5">Limitations</th>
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
                                s.availability === "active_api"
                                  ? "bg-emerald-950 text-emerald-300 border border-emerald-700"
                                  : s.availability.includes("restricted")
                                  ? "bg-amber-950 text-amber-300 border border-amber-700"
                                  : "bg-slate-800 text-slate-300"
                              }`}
                            >
                              {s.availability}
                            </span>
                          </td>
                          <td className="p-2.5 text-slate-400">{s.extraction_limitations}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* TAB 3: COMPETITOR INTELLIGENCE & MARKET REPORTS */}
          {activeTab === "competitors" && (
            <div className="space-y-6">
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold text-white">
                    Competitor Intelligence, Comparison Matrix &amp; Evidence-Based SWOT
                  </h2>
                  <button
                    onClick={() => handleDiagnoseLead(selectedLeadId)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 text-xs font-semibold"
                  >
                    Run Competitor Analysis
                  </button>
                </div>
                {competitorData ? (
                  <div className="space-y-4">
                    <div className="text-xs text-emerald-300 bg-emerald-950/40 border border-emerald-800 p-3 rounded-lg">
                      <b>Talox Differentiation Recommendation:</b> {competitorData.talox_differentiation_strategy}
                    </div>
                    <div className="overflow-x-auto border border-slate-800 rounded-lg">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-slate-950 text-slate-400">
                          <tr>
                            <th className="p-2.5">Competitor</th>
                            <th className="p-2.5">Website</th>
                            <th className="p-2.5">Online Booking</th>
                            <th className="p-2.5">Support Channels</th>
                            <th className="p-2.5">Public Pricing</th>
                            <th className="p-2.5">Opp Score</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800">
                          {(competitorData.comparison_table || []).map((r: any, idx: number) => (
                            <tr key={idx}>
                              <td className="p-2.5 font-semibold text-white">{r.business_name}</td>
                              <td className="p-2.5 text-blue-400">{r.website}</td>
                              <td className="p-2.5">{r.online_booking}</td>
                              <td className="p-2.5">{r.support_channels}</td>
                              <td className="p-2.5 text-slate-400">{r.public_pricing}</td>
                              <td className="p-2.5 font-bold text-emerald-400">{r.opportunity_score}/100</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-slate-400">
                    Click &ldquo;Diagnose &amp; Score&rdquo; or &ldquo;Run Competitor Analysis&rdquo; above to generate local peer comparison &amp; SWOT.
                  </p>
                )}
              </div>
            </div>
          )}

          {/* TAB 4: WEBSITE DIAGNOSIS, MISSED-CALL SCORING & REVENUE LOSS CALCULATOR */}
          {activeTab === "diagnosis" && (
            <div className="space-y-6">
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
                      <div key={ev.id} className="p-2.5 rounded bg-slate-950 border border-slate-800 text-xs flex justify-between">
                        <div>
                          <span className="uppercase font-bold text-emerald-400 mr-2">[{ev.kind}]</span>
                          <b className="text-white">{ev.field}:</b> <span className="text-slate-300">{ev.value}</span>
                        </div>
                        <span className="text-slate-500">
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
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-slate-400">Authorization Basis</label>
                    <select
                      value={shopperBasis}
                      onChange={(e) => setShopperBasis(e.target.value)}
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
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
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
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
                      disabled={!selectedLeadId || busy !== null}
                      onClick={handleLogSecretShopper}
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
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-slate-400">Assumed Unanswered (0-1)</label>
                    <input
                      type="number"
                      step="0.02"
                      value={calcUnans}
                      onChange={(e) => setCalcUnans(Number(e.target.value))}
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-slate-400">Assumed Conversion (0-1)</label>
                    <input
                      type="number"
                      step="0.02"
                      value={calcConv}
                      onChange={(e) => setCalcConv(Number(e.target.value))}
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-slate-400">Assumed Client Value (USD)</label>
                    <input
                      type="number"
                      value={calcValue}
                      onChange={(e) => setCalcValue(Number(e.target.value))}
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="flex items-end">
                    <button
                      onClick={handleRunCalculator}
                      className="w-full bg-emerald-600 hover:bg-emerald-500 rounded-lg px-3 py-2 text-xs font-bold"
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
          )}

          {/* TAB 5: 18-SECTION PDF REPORTS & PROPOSAL STUDIO */}
          {activeTab === "pdf_proposals" && (
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-white">
                    Versioned 18-Section Client Audit PDFs &amp; Personalized Proposal PDFs
                  </h2>
                  <p className="text-xs text-slate-400">
                    Generated natively with ReportLab and stored in tenant-isolated storage.
                  </p>
                </div>
                <button
                  disabled={!selectedLeadId || busy !== null}
                  onClick={() => handleGeneratePdfAndProposal(selectedLeadId)}
                  className="px-3 py-2 rounded-lg bg-emerald-600 text-xs font-bold"
                >
                  Generate New PDF Version
                </button>
              </div>
              <div className="divide-y divide-slate-800">
                {assets
                  .filter((a) => a.kind === "audit_pdf" || a.kind === "proposal_pdf")
                  .map((a) => (
                    <div key={a.id} className="py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div>
                        <span className="font-bold text-white uppercase mr-2">{a.kind}</span>
                        <span className="text-emerald-400">v{a.version}</span> —{" "}
                        <span className="text-slate-300">{a.metadata?.filename}</span> ({Math.round(a.size_bytes / 1024)} KB)
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-slate-500 font-mono hidden sm:inline">SHA256: {a.sha256?.slice(0, 10)}</span>
                        <button
                          onClick={() => handleDownloadOrOpenAsset(a.id, a.metadata?.filename, true)}
                          className="px-2.5 py-1 rounded bg-indigo-600 hover:bg-indigo-500 text-white font-semibold"
                        >
                          Preview PDF
                        </button>
                        <button
                          onClick={() => handleDownloadOrOpenAsset(a.id, a.metadata?.filename, false)}
                          className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold flex items-center gap-1"
                        >
                          <Download className="w-3 h-3" /> Download
                        </button>
                      </div>
                    </div>
                  ))}
              </div>
            </div>
          )}

          {/* TAB 6: NATIVE AI DEMO STUDIO & VIDEO LIBRARY */}
          {activeTab === "demo_studio" && (
            <div className="space-y-6">
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
                <h2 className="text-base font-bold text-white">
                  Native AI Demo Studio — 9 Demo Types &amp; 8-Scene Video Pipeline
                </h2>
                <p className="text-xs text-amber-300">
                  SIMULATION NOTICE: Every demo is clearly labeled as a simulation based on public research. Never fabricates live calls or auto-dials prospects.
                </p>
                <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                  <div>
                    <label className="text-xs text-slate-400">Demo Type (9 Modes)</label>
                    <select
                      value={demoType}
                      onChange={(e) => setDemoType(e.target.value)}
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
                    >
                      {Object.entries(overview?.demo_types || { ai_receptionist: "Personalized AI Receptionist Demo" }).map(
                        ([k, label]: any) => (
                          <option key={k} value={k}>
                            {label}
                          </option>
                        )
                      )}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-slate-400">Duration</label>
                    <select
                      value={demoDuration}
                      onChange={(e) => setDemoDuration(Number(e.target.value))}
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
                    >
                      <option value={30}>30 Seconds (Quick Pitch)</option>
                      <option value={60}>60 Seconds (Standard 8-Scene)</option>
                      <option value={90}>90 Seconds (Detailed Walkthrough)</option>
                      <option value={120}>120 Seconds (Full Presentation)</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-slate-400">Voice Profile</label>
                    <select
                      value={demoVoice}
                      onChange={(e) => setDemoVoice(e.target.value)}
                      className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm"
                    >
                      {(overview?.available_voices || [{ id: "auto", label: "Auto-Detect Local TTS" }]).map((v: any) => (
                        <option key={v.id} value={v.id}>
                          {v.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex items-end">
                    <button
                      disabled={!selectedLeadId || busy !== null}
                      onClick={() => handleGenerateDemo(selectedLeadId)}
                      className="w-full bg-purple-600 hover:bg-purple-500 rounded-lg px-3 py-2 text-xs font-bold"
                    >
                      Render 8-Scene Demo Video
                    </button>
                  </div>
                </div>
              </div>

              <div className="space-y-4">
                {demos.map((d) => (
                  <div key={d.id} className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="text-xs font-bold text-purple-400 uppercase">{d.demo_type_title}</span>
                        <h3 className="text-sm font-bold text-white">
                          {d.script?.prospect?.business_name} — {d.duration_seconds}s ({d.render_info?.video_format})
                        </h3>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        {d.render_info?.video_asset_id && (
                          <button
                            onClick={() => handleLoadInlineVideo(d.id, d.render_info.video_asset_id)}
                            className="px-2.5 py-1 rounded bg-purple-600 hover:bg-purple-500 text-xs font-bold text-white flex items-center gap-1"
                          >
                            <Play className="w-3 h-3" /> Play Video
                          </button>
                        )}
                        {d.render_info?.video_asset_id && (
                          <button
                            onClick={() =>
                              handleDownloadOrOpenAsset(
                                d.render_info.video_asset_id,
                                `talox_demo_${d.id.slice(0, 8)}.mp4`,
                                false
                              )
                            }
                            className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 flex items-center gap-1"
                          >
                            <Download className="w-3 h-3" /> Download MP4
                          </button>
                        )}
                        {d.render_info?.subtitles_asset_id && (
                          <button
                            onClick={() =>
                              handleDownloadOrOpenAsset(
                                d.render_info.subtitles_asset_id,
                                `subtitles_${d.id.slice(0, 8)}.vtt`,
                                false
                              )
                            }
                            className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-300"
                          >
                            Subtitles (.vtt)
                          </button>
                        )}
                        <span className="text-xs px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-700">
                          SIMULATION VERIFIED
                        </span>
                      </div>
                    </div>
                    {videoPreviewByDemo[d.id] && (
                      <div className="rounded-lg overflow-hidden border border-slate-700 bg-black flex justify-center">
                        {videoPreviewByDemo[d.id].contentType.startsWith("image/") ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={videoPreviewByDemo[d.id].url}
                            alt={`${d.script?.prospect?.business_name || "Prospect"} 8-Scene Demo`}
                            className="w-full max-h-[380px] object-contain"
                          />
                        ) : (
                          <video
                            src={videoPreviewByDemo[d.id].url}
                            controls
                            autoPlay
                            className="w-full max-h-[380px]"
                          />
                        )}
                      </div>
                    )}
                    <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
                      {(d.script?.scenes || []).map((sc: any) => (
                        <div key={sc.scene_number} className="p-2.5 rounded bg-slate-950 border border-slate-800 text-xs">
                          <div className="font-bold text-emerald-400">
                            Scene {sc.scene_number}: {sc.title}
                          </div>
                          <div className="text-white font-medium mt-0.5">{sc.headline}</div>
                          <div className="text-slate-400 mt-1">{sc.narration}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TAB 7: HUMAN-IN-THE-LOOP APPROVAL CENTER & SUPPRESSION */}
          {activeTab === "approvals" && (
            <div className="space-y-6">
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
                <h2 className="text-base font-bold text-white">
                  Human-in-the-Loop Outreach Approval Queue (Zero Unapproved Dispatch)
                </h2>
                {approvals.length === 0 ? (
                  <p className="text-xs text-slate-400">No outreach cards queued yet.</p>
                ) : (
                  <div className="space-y-3">
                    {approvals.map((card) => (
                      <div key={card.id} className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <span className="text-sm font-bold text-white">{card.business_name}</span>{" "}
                            <span className="text-xs text-slate-400">
                              ({card.specialty} — {card.city}, {card.country})
                            </span>
                            <div className="text-xs text-emerald-400 mt-0.5">
                              Score: {card.lead_score}/100 | Recommended: {card.recommended_service} | Channel:{" "}
                              {card.channel.toUpperCase()} &rarr; {card.recipient}
                            </div>
                          </div>
                          <span className="px-2.5 py-1 rounded text-xs font-bold uppercase bg-slate-800 text-slate-200">
                            {card.status}
                          </span>
                        </div>
                        {editingApprovalId === card.id ? (
                          <div className="space-y-2 bg-slate-900 p-3 rounded border border-slate-700">
                            <input
                              value={editSubject}
                              onChange={(e) => setEditSubject(e.target.value)}
                              className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-white"
                              placeholder="Email Subject"
                            />
                            <textarea
                              rows={6}
                              value={editBody}
                              onChange={(e) => setEditBody(e.target.value)}
                              className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-200"
                            />
                            <div className="flex gap-2">
                              <button
                                onClick={() => handleSaveEditedApproval(card.id)}
                                className="px-3 py-1 rounded bg-emerald-600 text-xs font-bold text-white"
                              >
                                Save Changes
                              </button>
                              <button
                                onClick={() => setEditingApprovalId(null)}
                                className="px-3 py-1 rounded bg-slate-800 text-xs text-slate-300"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="text-xs bg-slate-900 p-3 rounded border border-slate-800 whitespace-pre-wrap text-slate-300">
                            <b>Subject:</b> {card.subject}
                            {"\n\n"}
                            {card.body}
                          </div>
                        )}
                        <div className="flex flex-wrap gap-2">
                          <button
                            onClick={() => handleApprovalDecision(card.id, "approve")}
                            className="px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-xs font-bold flex items-center gap-1"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" /> Approve
                          </button>
                          <button
                            onClick={() => {
                              setEditingApprovalId(card.id);
                              setEditSubject(card.subject || "");
                              setEditBody(card.body || "");
                            }}
                            className="px-3 py-1.5 rounded bg-slate-700 hover:bg-slate-600 text-xs font-bold"
                          >
                            Edit Draft
                          </button>
                          <button
                            onClick={() => handleApprovalDecision(card.id, "reject")}
                            className="px-3 py-1.5 rounded bg-amber-700 hover:bg-amber-600 text-xs font-bold flex items-center gap-1"
                          >
                            <XCircle className="w-3.5 h-3.5" /> Reject
                          </button>
                          <button
                            onClick={() => handleApprovalDecision(card.id, "blacklist")}
                            className="px-3 py-1.5 rounded bg-red-800 hover:bg-red-700 text-xs font-bold"
                          >
                            Blacklist / Suppress
                          </button>
                          {card.pdf_report_asset_id && (
                            <button
                              onClick={() => handleDownloadOrOpenAsset(card.pdf_report_asset_id, undefined, true)}
                              className="px-3 py-1.5 rounded bg-indigo-700 hover:bg-indigo-600 text-xs font-semibold"
                            >
                              Preview PDF
                            </button>
                          )}
                          {card.video_demo_asset_id && (
                            <button
                              onClick={() => handleDownloadOrOpenAsset(card.video_demo_asset_id, undefined, true)}
                              className="px-3 py-1.5 rounded bg-purple-700 hover:bg-purple-600 text-xs font-semibold"
                            >
                              Preview Video
                            </button>
                          )}
                          {card.status === "approved" && (
                            <button
                              onClick={() => handleSendApproved(card.id)}
                              className="px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-xs font-bold ml-auto"
                            >
                              Dispatch Approved Message
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
                <h3 className="text-sm font-bold text-white">
                  Permanent Suppression &amp; Opt-In Compliance Ledger ({suppressions.length})
                </h3>
                <div className="divide-y divide-slate-800 text-xs">
                  {suppressions.map((s) => (
                    <div key={s.id} className="py-2 flex justify-between">
                      <span>
                        <b>[{s.channel.toUpperCase()}]</b> {s.value_normalized}
                      </span>
                      <span className={s.status === "suppressed" ? "text-red-400 font-bold" : "text-emerald-400 font-bold"}>
                        {s.status.toUpperCase()} ({s.reason})
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* TAB 8: AGENT LOGS & BACKGROUND JOBS */}
          {activeTab === "agents_jobs" && (
            <div className="space-y-6">
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
                <h3 className="text-sm font-bold text-white">15-Agent Execution Telemetry Logs ({agentLogs.length})</h3>
                <div className="max-h-96 overflow-y-auto divide-y divide-slate-800 text-xs">
                  {agentLogs.map((l) => (
                    <div key={l.id} className="py-2 flex items-center justify-between">
                      <div>
                        <span className="font-bold text-emerald-400">{l.agent}</span> —{" "}
                        <span className="text-slate-300">{l.status}</span> (attempts: {l.attempts}, {l.duration_ms}ms)
                      </div>
                      <span className="text-slate-500">{l.created_at}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* TAB 9: SETTINGS & COST MONITOR */}
          {activeTab === "settings_cost" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
                <h3 className="text-base font-bold text-white flex items-center gap-2">
                  <DollarSign className="w-4 h-4 text-emerald-400" /> AI &amp; Infrastructure Cost Telemetry
                </h3>
                <div className="space-y-2 text-xs text-slate-300">
                  <div>AI Tokens Consumed: <b>{cost.ai_tokens_used ?? 0}</b></div>
                  <div>Estimated AI Cost (USD): <b>${cost.ai_cost_usd ?? 0}</b></div>
                  <div>Artifact Storage Used: <b>{cost.storage_mb ?? 0} MB</b></div>
                  <div>Monthly Budget Cap: <b>${cost.monthly_budget_usd ?? 20} USD</b></div>
                  <div className="text-slate-400 pt-2">{cost.architecture_note}</div>
                </div>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
                <h3 className="text-base font-bold text-white">Scoring &amp; Compliance Thresholds</h3>
                <div className="space-y-2 text-xs text-slate-300">
                  <div>Default Outreach Qualification Threshold: <b>{riSettings?.qualify_threshold ?? 70} / 100</b></div>
                  <div>Max Crawled Pages per Prospect Site: <b>{riSettings?.max_pages_per_site ?? 6}</b></div>
                  <div>Sender Identity: <b>{riSettings?.sender_identity?.company_name}</b></div>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
