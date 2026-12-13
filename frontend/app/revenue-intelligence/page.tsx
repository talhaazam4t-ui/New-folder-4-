"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { AdminNavbar } from "@/components/admin/AdminNavbar";
import { AdminSidebar } from "@/components/admin/AdminSidebar";
import { Navbar } from "@/components/shared/Navbar";
import { Sidebar } from "@/components/shared/Sidebar";
import { apiRequest, getBackendUrl } from "@/lib/api";
import { getActiveTenant, getAuthToken, isSuperAdminUser, setActiveTenant } from "@/lib/auth";
import { RiDiscoveryTab } from "@/components/revenue-intelligence/RiDiscoveryTab";
import { RiDiagnosisTab } from "@/components/revenue-intelligence/RiDiagnosisTab";
import { RiProposalsTab } from "@/components/revenue-intelligence/RiProposalsTab";
import { RiDemoStudioTab } from "@/components/revenue-intelligence/RiDemoStudioTab";
import { RiApprovalsTab } from "@/components/revenue-intelligence/RiApprovalsTab";
import { RiJobsAndLogsTab } from "@/components/revenue-intelligence/RiJobsAndLogsTab";
import {
  RiLead,
  RiMxResult,
  RiOutreachStats,
  RiProposalItem,
  RiSource,
  RiTab,
  formatShortTimestamp,
  getMxBadgeMeta,
} from "@/components/revenue-intelligence/types";
import {
  Activity,
  BarChart3,
  Building2,
  DollarSign,
  Download,
  FileText,
  Globe,
  Layers,
  MailCheck,
  PhoneMissed,
  Play,
  RefreshCw,
  Settings,
  ShieldAlert,
  Sparkles,
  Video,
} from "lucide-react";

function parseUserSuppliedItems(rawText: string): Array<Record<string, string>> {
  const lines = rawText
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  const items: Array<Record<string, string>> = [];
  for (const line of lines) {
    if (line.includes("|")) {
      const [left, right] = line.split("|", 2).map((p) => p.trim());
      if (left && right) {
        items.push({ business_name: left, website: right });
      } else if (left) {
        items.push(
          left.includes(".") || left.startsWith("http")
            ? { website: left }
            : { business_name: left }
        );
      }
    } else if (line.toLowerCase().startsWith("http") || line.includes(".")) {
      items.push({ website: line });
    } else {
      items.push({ business_name: line });
    }
  }
  return items;
}

export default function RevenueIntelligencePage() {
  const [activeTab, setActiveTab] = useState<RiTab>("overview");
  const [isAdminView, setIsAdminView] = useState(false);
  const [tenants, setTenants] = useState<any[]>([]);
  const [activeTenantId, setActiveTenantId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const [overview, setOverview] = useState<any>(null);
  const [sources, setSources] = useState<RiSource[]>([]);
  const [leads, setLeads] = useState<RiLead[]>([]);
  const [selectedLeadId, setSelectedLeadId] = useState<string>("");
  const [diagnosisData, setDiagnosisData] = useState<any>(null);
  const [competitorData, setCompetitorData] = useState<any>(null);
  const [evidenceList, setEvidenceList] = useState<any[]>([]);
  const [proposals, setProposals] = useState<RiProposalItem[]>([]);
  const [lastCrawlResult, setLastCrawlResult] = useState<any>(null);
  const [adhocMxResult, setAdhocMxResult] = useState<RiMxResult | null>(null);
  const [demos, setDemos] = useState<any[]>([]);
  const [assets, setAssets] = useState<any[]>([]);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [suppressions, setSuppressions] = useState<any[]>([]);
  const [outreachStats, setOutreachStats] = useState<RiOutreachStats | null>(null);
  const [jobs, setJobs] = useState<any[]>([]);
  const [agentLogs, setAgentLogs] = useState<any[]>([]);
  const [riSettings, setRiSettings] = useState<any>(null);
  const [calcResult, setCalcResult] = useState<any>(null);

  // Discovery Form & Filters
  const [country, setCountry] = useState("USA");
  const [city, setCity] = useState("New York");
  const [category, setCategory] = useState("Dental Clinic");
  const [specialty, setSpecialty] = useState("");
  const [neighborhood, setNeighborhood] = useState("");
  const [keywords, setKeywords] = useState("");
  const [requireWebsite, setRequireWebsite] = useState(false);
  const [requirePhone, setRequirePhone] = useState(false);
  const [crawlWebsites, setCrawlWebsites] = useState(true);
  const [userUrlsText, setUserUrlsText] = useState("");
  const [maxResults, setMaxResults] = useState(10);
  const [sourceRegionFilter, setSourceRegionFilter] = useState("");
  const [sourceVerticalFilter, setSourceVerticalFilter] = useState("");

  // Demo Studio Form
  const [demoType, setDemoType] = useState("ai_receptionist");
  const [demoDuration, setDemoDuration] = useState(60);
  const [demoVoice, setDemoVoice] = useState("auto");

  // Revenue Calculator Form
  const [calcCalls, setCalcCalls] = useState(28);
  const [calcUnans, setCalcUnans] = useState(0.22);
  const [calcConv, setCalcConv] = useState(0.25);
  const [calcValue, setCalcValue] = useState(950);

  // Secret Shopper Authorized Test Call Form
  const [shopperPhone, setShopperPhone] = useState("");
  const [shopperBasis, setShopperBasis] = useState("sandbox_test_line");
  const [shopperOutcome, setShopperOutcome] = useState("voicemail");

  // Authenticated Asset Preview (Inline MP4/GIF Player with URL cleanup)
  const [videoPreviewByDemo, setVideoPreviewByDemo] = useState<
    Record<string, { url: string; contentType: string }>
  >({});
  const previewUrlsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    const urls = previewUrlsRef.current;
    return () => {
      urls.forEach((u) => {
        try {
          URL.revokeObjectURL(u);
        } catch {
          // ignore
        }
      });
      urls.clear();
    };
  }, []);

  const loadLeadScopedData = useCallback(async (leadId: string) => {
    if (!leadId) return;
    try {
      const [evRes, propRes] = await Promise.all([
        apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/evidence`),
        apiRequest<any>(`/api/v1/revenue-intelligence/proposals?lead_id=${encodeURIComponent(leadId)}`),
      ]);
      setEvidenceList(Array.isArray(evRes?.data) ? evRes.data : []);
      setProposals(Array.isArray(propRes?.data) ? propRes.data : []);
    } catch {
      // keep empty on error
    }
  }, []);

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
      const [ovRes, srcRes, leadsRes, appRes, jobRes, logRes, assetRes, demoRes, setRes, supRes, statsRes] =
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
          apiRequest<any>("/api/v1/revenue-intelligence/outreach/stats").catch(() => null),
        ]);
      setOverview(ovRes?.data || null);
      setSources(srcRes?.data || []);
      const leadList: RiLead[] = leadsRes?.data || [];
      setLeads(leadList);
      if (leadList.length > 0) {
        setSelectedLeadId((prev) =>
          prev && leadList.some((l) => l.id === prev) ? prev : leadList[0].id
        );
      } else {
        setSelectedLeadId("");
      }
      setApprovals(appRes?.data || []);
      setJobs(jobRes?.data || []);
      setAgentLogs(logRes?.data || []);
      setAssets(assetRes?.data || []);
      setDemos(demoRes?.data || []);
      setRiSettings(setRes?.data || null);
      setSuppressions(supRes?.data || []);
      setOutreachStats(statsRes?.data || null);
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Failed to load Revenue Intelligence data" });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCoreData();
  }, [loadCoreData]);

  // Stale-state fix: whenever selectedLeadId changes, clear stale lead-specific outputs & reload evidence/proposals
  useEffect(() => {
    setDiagnosisData(null);
    setCompetitorData(null);
    setEvidenceList([]);
    setProposals([]);
    setLastCrawlResult(null);

    if (!selectedLeadId || !activeTenantId) return;
    let cancelled = false;
    (async () => {
      try {
        const [evRes, propRes] = await Promise.all([
          apiRequest<any>(`/api/v1/revenue-intelligence/leads/${selectedLeadId}/evidence`),
          apiRequest<any>(
            `/api/v1/revenue-intelligence/proposals?lead_id=${encodeURIComponent(selectedLeadId)}`
          ),
        ]);
        if (!cancelled) {
          setEvidenceList(Array.isArray(evRes?.data) ? evRes.data : []);
          setProposals(Array.isArray(propRes?.data) ? propRes.data : []);
        }
      } catch {
        // ignore transient error
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [selectedLeadId, activeTenantId]);

  const handleDiscover = async () => {
    setBusy("discover");
    setBanner(null);
    try {
      const parsedUserItems = parseUserSuppliedItems(userUrlsText);
      const res = await apiRequest<any>("/api/v1/revenue-intelligence/discover", {
        method: "POST",
        body: JSON.stringify({
          country,
          city,
          category,
          specialty: specialty || undefined,
          neighborhood: neighborhood || undefined,
          keywords: keywords || undefined,
          require_website: requireWebsite,
          require_phone: requirePhone,
          max_results: maxResults,
          crawl_websites: crawlWebsites,
          user_supplied_items: parsedUserItems.length > 0 ? parsedUserItems : undefined,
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

  const handleImportApolloCsv = async (csvText: string) => {
    setBusy("apollo_csv");
    setBanner(null);
    try {
      const res = await apiRequest<any>("/api/v1/lead-hunter/import-apollo-csv", {
        method: "POST",
        body: JSON.stringify({
          csv_text: csvText,
          default_country: country,
          default_city: city,
          default_category: category,
          inspect_websites: true,
        }),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Apollo CSV import failed" });
        return;
      }
      setBanner({
        type: "ok",
        text: `Imported ${res?.data?.imported || 0} & merged ${res?.data?.updated || 0} Apollo Free leads (${res?.data?.hot_leads_count || 0} Hot Leads 80+).`,
      });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Apollo CSV import failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleProbeSource = async (sourceKey: string) => {
    setBusy(`probe_${sourceKey}`);
    setBanner(null);
    try {
      const res = await apiRequest<any>(`/api/v1/revenue-intelligence/sources/${sourceKey}/probe`, {
        method: "POST",
      });
      if (!res?.success || !res?.data) {
        setBanner({ type: "err", text: res?.error?.message || "Source probe failed" });
        return;
      }
      const updated = res.data as RiSource;
      setSources((prev) => prev.map((s) => (s.key === sourceKey ? { ...s, ...updated } : s)));
      setBanner({
        type: "ok",
        text: `Probed ${updated.name || sourceKey}: ${updated.availability} (robots: ${updated.robots_status || "checked"}).`,
      });
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Source probe failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleCrawlLead = async (leadId: string, forceRefresh: boolean) => {
    if (!leadId) return;
    setSelectedLeadId(leadId);
    setBusy(`crawl_${leadId}`);
    setBanner(null);
    try {
      const res = await apiRequest<any>(
        `/api/v1/revenue-intelligence/leads/${leadId}/crawl?force_refresh=${forceRefresh ? "true" : "false"}`,
        { method: "POST" }
      );
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Website crawl failed" });
        return;
      }
      const data = res.data || {};
      if (data.crawled === false) {
        setBanner({ type: "err", text: `Crawl skipped: ${data.reason || "unavailable"}` });
      } else {
        setLastCrawlResult({ lead_id: leadId, ...data });
        setBanner({
          type: "ok",
          text: `${data.cached ? "24h Cache Hit" : "Live Crawl Completed"}: ${(data.pages_crawled || []).length} page(s), ${data.sitemap_urls_discovered ?? 0} sitemap URLs, MX: ${data.email_mx_status || "unchecked"}.`,
        });
      }
      await loadCoreData();
      await loadLeadScopedData(leadId);
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Website crawl failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleCheckLeadMx = async (leadId: string) => {
    if (!leadId) return;
    const leadObj = leads.find((l) => l.id === leadId);
    setBusy(`mx_${leadId}`);
    setBanner(null);
    try {
      const target = (leadObj?.email || leadObj?.website || "").trim();
      const res = await apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/check-mx`, {
        method: "POST",
        body: JSON.stringify(target ? { email_or_domain: target } : {}),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "MX check failed" });
        return;
      }
      const mx = res.data || {};
      setLastCrawlResult((prev: any) =>
        prev && prev.lead_id === leadId
          ? {
              ...prev,
              email_mx_status: mx.mx_status ?? prev.email_mx_status,
              email_mx_hosts: mx.mx_hosts ?? prev.email_mx_hosts,
              mx_checked_at: new Date().toISOString(),
            }
          : prev
      );
      setBanner({
        type: "ok",
        text: `MX Check (${mx.domain || "target"}): ${mx.mx_status} (${(mx.mx_hosts || []).join(", ") || "no MX hosts"}) [verified: false].`,
      });
      await loadCoreData();
      await loadLeadScopedData(leadId);
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "MX check failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleCheckAdhocMx = async (emailOrDomain: string) => {
    setBusy("mx_adhoc");
    setBanner(null);
    try {
      const res = await apiRequest<any>("/api/v1/revenue-intelligence/check-mx", {
        method: "POST",
        body: JSON.stringify({ email_or_domain: emailOrDomain }),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Ad-hoc MX lookup failed" });
        return;
      }
      setAdhocMxResult(res.data || null);
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Ad-hoc MX lookup failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleRunFullPipeline = async (leadId: string) => {
    if (!leadId) return;
    setSelectedLeadId(leadId);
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
      await loadLeadScopedData(leadId);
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
      const [dRes, cRes, eRes] = await Promise.all([
        apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/diagnose`, { method: "POST" }),
        apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/competitors`, { method: "POST" }),
        apiRequest<any>(`/api/v1/revenue-intelligence/leads/${leadId}/evidence`),
      ]);
      setDiagnosisData(dRes?.data || null);
      setCompetitorData(cRes?.data || null);
      setEvidenceList(eRes?.data || []);
      setBanner({ type: "ok", text: `Diagnosis & Competitor SWOT completed (Score: ${dRes?.data?.score}/100).` });
      await loadCoreData();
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
      setBanner({ type: "ok", text: "18-Section Branded Audit PDF & Personalized Proposal generated!" });
      await loadCoreData();
      await loadLeadScopedData(leadId);
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "PDF generation failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleSaveProposalDraft = async (
    proposalId: string,
    payload: { email_subject: string; email_body: string; whatsapp_optin_draft: string }
  ) => {
    setBusy(`prop_${proposalId}`);
    setBanner(null);
    try {
      const res = await apiRequest<any>(`/api/v1/revenue-intelligence/proposals/${proposalId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Failed to save proposal draft" });
        return;
      }
      setProposals((prev) =>
        prev.map((p) => (p.proposal_id === proposalId ? { ...p, ...res.data } : p))
      );
      setBanner({ type: "ok", text: "Proposal email & WhatsApp draft saved cleanly!" });
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Failed to save proposal draft" });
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

  const handleRegenerateDemo = async (
    demoId: string,
    payload: {
      demo_type: string;
      duration_seconds: number;
      voice: string;
      custom_script?: Record<string, any>;
    }
  ) => {
    setBusy(`demo_regen_${demoId}`);
    setBanner(null);
    try {
      const res = await apiRequest<any>(`/api/v1/revenue-intelligence/demos/${demoId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Demo regeneration failed" });
        return;
      }
      setBanner({ type: "ok", text: "Demo video, narration audio & WebVTT subtitles regenerated!" });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Demo regeneration failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleApprovalDecision = async (
    itemId: string,
    decision: string,
    options?: {
      edited_subject?: string;
      edited_body?: string;
      rejection_reason?: string;
      scheduled_for?: string;
    }
  ) => {
    setBusy(`app_${itemId}`);
    try {
      const res = await apiRequest<any>(`/api/v1/revenue-intelligence/approvals/${itemId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, ...(options || {}) }),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Approval action failed" });
        return;
      }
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
      const res = await apiRequest<any>(`/api/v1/revenue-intelligence/approvals/${itemId}/send`, {
        method: "POST",
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Dispatch blocked by compliance guardrails" });
        return;
      }
      setBanner({ type: "ok", text: "Approved outreach dispatched with full compliance logging!" });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Dispatch blocked by compliance guardrails" });
    } finally {
      setBusy(null);
    }
  };

  const handleApproveAndQueue = async (itemIds: string[]) => {
    if (!itemIds.length) return;
    setBusy("approve_queue");
    try {
      const res = await apiRequest<any>("/api/v1/revenue-intelligence/outreach/approve-queue", {
        method: "POST",
        body: JSON.stringify({ item_ids: itemIds }),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Failed to approve & queue outreach" });
        return;
      }
      setBanner({
        type: "ok",
        text: `Queued ${res.data?.queued_count ?? 0} email(s) for paced delivery!`,
      });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Approve & Queue failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleProcessQueueTick = async () => {
    setBusy("process_queue");
    try {
      const res = await apiRequest<any>(
        "/api/v1/revenue-intelligence/outreach/process-queue?ignore_jitter=true",
        { method: "POST" }
      );
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Queue processing failed" });
        return;
      }
      const d = res.data || {};
      setBanner({
        type: "ok",
        text: `Queue tick complete: sent=${d.sent ?? 0} (dry_run=${d.dry_run_sent ?? 0}), failed=${d.failed ?? 0}, opted_out=${d.opted_out ?? 0}, deferred=${d.deferred ?? 0}`,
      });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Queue processing failed" });
    } finally {
      setBusy(null);
    }
  };

  const handleRecordOptOut = async (payload: {
    channel: string;
    value: string;
    reason: string;
  }) => {
    setBusy("sup_optout");
    setBanner(null);
    try {
      const res = await apiRequest<any>("/api/v1/revenue-intelligence/suppression/opt-out", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Failed to record opt-out" });
        return;
      }
      setBanner({
        type: "ok",
        text: `Suppression recorded: ${res?.data?.value_normalized} (${res?.data?.status} — ${res?.data?.reason}).`,
      });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Failed to record opt-out" });
    } finally {
      setBusy(null);
    }
  };

  const handleRecordOptIn = async (payload: {
    channel: string;
    value: string;
    reason: string;
    inbound_message?: string;
  }) => {
    setBusy("sup_optin");
    setBanner(null);
    try {
      const res = await apiRequest<any>("/api/v1/revenue-intelligence/suppression/opt-in", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (!res?.success) {
        setBanner({ type: "err", text: res?.error?.message || "Failed to record opt-in" });
        return;
      }
      const isStopped = res?.data?.status === "suppressed";
      setBanner({
        type: isStopped ? "err" : "ok",
        text: isStopped
          ? `STOP keyword detected! Enforced permanent suppression for ${res?.data?.value_normalized} (${res?.data?.reason}).`
          : `Verified Opt-In recorded for ${res?.data?.value_normalized} (${res?.data?.channel}).`,
      });
      await loadCoreData();
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Failed to record opt-in" });
    } finally {
      setBusy(null);
    }
  };

  const handleCancelJob = async (jobId: string) => {
    setBusy(`job_cancel_${jobId}`);
    try {
      const res = await apiRequest<any>(`/api/v1/revenue-intelligence/jobs/${jobId}/cancel`, {
        method: "POST",
      });
      if (res?.success) {
        setBanner({ type: "ok", text: "Background job cancelled." });
        await loadCoreData();
      } else {
        setBanner({ type: "err", text: res?.error?.message || "Failed to cancel job" });
      }
    } finally {
      setBusy(null);
    }
  };

  const handleRetryJob = async (jobId: string) => {
    setBusy(`job_retry_${jobId}`);
    try {
      const res = await apiRequest<any>(`/api/v1/revenue-intelligence/jobs/${jobId}/retry`, {
        method: "POST",
      });
      if (res?.success) {
        setBanner({ type: "ok", text: "Pipeline job retried cleanly." });
        await loadCoreData();
      } else {
        setBanner({ type: "err", text: res?.error?.message || "Failed to retry job" });
      }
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

  const fetchAuthenticatedBlob = useCallback(
    async (assetId: string): Promise<{ url: string; contentType: string } | null> => {
      const token = getAuthToken();
      const tid = activeTenantId || getActiveTenant()?.id;
      if (!token || !tid) return null;
      const resp = await fetch(`${getBackendUrl()}/api/v1/revenue-intelligence/assets/${assetId}/download`, {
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
    },
    [activeTenantId]
  );

  const handleDownloadOrOpenAsset = async (assetId: string, filename?: string, openInNewTab = true) => {
    setBusy(`asset_${assetId}`);
    try {
      const res = await fetchAuthenticatedBlob(assetId);
      if (!res) return;
      if (openInNewTab) {
        window.open(res.url, "_blank", "noopener,noreferrer");
        setTimeout(() => URL.revokeObjectURL(res.url), 30000);
      } else {
        const a = document.createElement("a");
        a.href = res.url;
        a.download = filename || `talox_asset_${assetId.slice(0, 8)}`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(res.url), 10000);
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
        previewUrlsRef.current.add(res.url);
        setVideoPreviewByDemo((prev) => {
          const old = prev[demoId]?.url;
          if (old && old !== res.url) {
            try {
              URL.revokeObjectURL(old);
            } catch {
              // ignore
            }
            previewUrlsRef.current.delete(old);
          }
          return { ...prev, [demoId]: res };
        });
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
          notes: "",
        }),
      });
      setBanner({
        type: "ok",
        text: "Authorized Secret Shopper call audit recorded! Re-running diagnosis to update Verified Call Audit label...",
      });
      setShopperPhone("");
      await handleDiagnoseLead(selectedLeadId);
    } catch (err: any) {
      setBanner({ type: "err", text: err?.message || "Failed to record Secret Shopper test" });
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
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  };

  const filteredSources = sources.filter((s) => {
    if (sourceRegionFilter && !s.region.toLowerCase().includes(sourceRegionFilter.toLowerCase())) return false;
    if (sourceVerticalFilter && s.vertical.toLowerCase() !== sourceVerticalFilter.toLowerCase()) return false;
    return true;
  });

  const selectedLead = leads.find((l) => l.id === selectedLeadId) || null;
  const selectedCrawl = selectedLead?.metadata?.crawl_summary;
  const selectedMxMeta = getMxBadgeMeta(selectedCrawl?.email_mx_status);
  const selectedMxHosts = (selectedCrawl?.email_mx_hosts || []).join(", ");

  const kpis = overview?.kpis || {};
  const cost = overview?.cost_and_usage_telemetry || {};

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {isAdminView ? <AdminNavbar /> : <Navbar />}
      <div className="flex flex-1">
        {isAdminView ? (
          <AdminSidebar currentPath="/revenue-intelligence" />
        ) : (
          <Sidebar currentPath="/revenue-intelligence" />
        )}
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
                type="button"
                onClick={handleExportJson}
                className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" /> Export Report JSON
              </button>
              <button
                type="button"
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
              <button type="button" onClick={() => setBanner(null)} className="text-xs underline ml-4">
                Dismiss
              </button>
            </div>
          )}

          {/* Prospect Selector Bar */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3 flex-1 min-w-[260px]">
                <Building2 className="w-5 h-5 text-emerald-400 shrink-0" />
                <div className="flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <label className="text-xs text-slate-400">Active Prospect in Focus (CRM Pipeline)</label>
                    {selectedLead && (
                      <>
                        <span
                          title={selectedMxHosts || "No DNS MX hosts checked yet"}
                          className={`px-2 py-0.5 rounded text-[10px] font-bold ${selectedMxMeta.cls}`}
                        >
                          {selectedMxMeta.label}
                          {selectedMxHosts ? ` (${selectedCrawl?.email_mx_hosts?.[0]})` : ""}
                        </span>
                        <span
                          title={selectedCrawl?.crawled_at || "Not crawled yet"}
                          className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                            selectedCrawl?.crawled_at
                              ? "bg-cyan-950/80 text-cyan-300 border border-cyan-700"
                              : "bg-slate-800 text-slate-400 border border-slate-700"
                          }`}
                        >
                          {selectedCrawl?.crawled_at
                            ? `Crawled ${formatShortTimestamp(selectedCrawl.crawled_at)}`
                            : "Not crawled"}
                        </span>
                      </>
                    )}
                  </div>
                  <select
                    value={selectedLeadId}
                    onChange={(e) => setSelectedLeadId(e.target.value)}
                    className="mt-1 w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-sm text-white"
                  >
                    {leads.length === 0 && <option value="">No prospects yet &mdash; Run Discovery first</option>}
                    {leads.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.business_name} ({l.category} &mdash; {l.city}, {l.country}) | Score: {l.interest_score || 50}/100
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={!selectedLeadId || !selectedLead?.website || busy !== null}
                  title={!selectedLead?.website ? "Add a website URL to crawl" : "Force re-crawl prospect website"}
                  onClick={() => handleCrawlLead(selectedLeadId, true)}
                  className="px-2.5 py-2 rounded-lg bg-cyan-700 hover:bg-cyan-600 disabled:opacity-50 text-xs font-semibold flex items-center gap-1.5 text-white"
                >
                  <Globe className={`w-3.5 h-3.5 ${busy === `crawl_${selectedLeadId}` ? "animate-spin" : ""}`} />
                  <span>{busy === `crawl_${selectedLeadId}` ? "Crawling..." : "Crawl / Re-Crawl"}</span>
                </button>
                <button
                  type="button"
                  disabled={!selectedLeadId || busy !== null}
                  onClick={() => handleCheckLeadMx(selectedLeadId)}
                  className="px-2.5 py-2 rounded-lg bg-teal-700 hover:bg-teal-600 disabled:opacity-50 text-xs font-semibold flex items-center gap-1.5 text-white"
                >
                  <MailCheck className="w-3.5 h-3.5" />
                  <span>{busy === `mx_${selectedLeadId}` ? "Checking MX..." : "Check MX"}</span>
                </button>
                <button
                  type="button"
                  disabled={!selectedLeadId || busy !== null}
                  onClick={() => handleDiagnoseLead(selectedLeadId)}
                  className="px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-xs font-semibold flex items-center gap-1.5"
                >
                  <PhoneMissed className="w-3.5 h-3.5" /> Diagnose &amp; Score (0-100)
                </button>
                <button
                  type="button"
                  disabled={!selectedLeadId || busy !== null}
                  onClick={() => handleGeneratePdfAndProposal(selectedLeadId)}
                  className="px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold flex items-center gap-1.5"
                >
                  <FileText className="w-3.5 h-3.5" /> 18-Section PDF &amp; Proposal
                </button>
                <button
                  type="button"
                  disabled={!selectedLeadId || busy !== null}
                  onClick={() => handleGenerateDemo(selectedLeadId)}
                  className="px-3 py-2 rounded-lg bg-purple-600 hover:bg-purple-500 disabled:opacity-50 text-xs font-semibold flex items-center gap-1.5"
                >
                  <Video className="w-3.5 h-3.5" />
                  <span>
                    {busy?.startsWith("demo_") ? "Rendering..." : "Render 8-Scene Video Demo"}
                  </span>
                </button>
                <div className="flex items-center gap-2">
                  <span className="px-2 py-1 rounded bg-slate-950 border border-slate-700 text-[11px] text-purple-300 font-medium">
                    Preset: {demoType} ({demoDuration}s)
                  </span>
                  <button
                    type="button"
                    disabled={!selectedLeadId || busy !== null}
                    onClick={() => handleRunFullPipeline(selectedLeadId)}
                    className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-bold flex items-center gap-1.5"
                  >
                    {busy?.startsWith("pipeline_") ? (
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Play className="w-3.5 h-3.5" />
                    )}
                    <span>{busy?.startsWith("pipeline_") ? "Running 15 Agents..." : "Run All 15 Agents"}</span>
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* Navigation Tabs */}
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
                  type="button"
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
            <RiDiscoveryTab
              country={country}
              setCountry={setCountry}
              city={city}
              setCity={setCity}
              category={category}
              setCategory={setCategory}
              specialty={specialty}
              setSpecialty={setSpecialty}
              neighborhood={neighborhood}
              setNeighborhood={setNeighborhood}
              keywords={keywords}
              setKeywords={setKeywords}
              requireWebsite={requireWebsite}
              setRequireWebsite={setRequireWebsite}
              requirePhone={requirePhone}
              setRequirePhone={setRequirePhone}
              crawlWebsites={crawlWebsites}
              setCrawlWebsites={setCrawlWebsites}
              userUrlsText={userUrlsText}
              setUserUrlsText={setUserUrlsText}
              maxResults={maxResults}
              setMaxResults={setMaxResults}
              busy={busy}
              leads={leads}
              selectedLeadId={selectedLeadId}
              onDiscover={handleDiscover}
              onImportApolloCsv={handleImportApolloCsv}
              onSelectAndRunPipeline={handleRunFullPipeline}
              onCrawlLead={handleCrawlLead}
              filteredSources={filteredSources}
              sourceRegionFilter={sourceRegionFilter}
              setSourceRegionFilter={setSourceRegionFilter}
              sourceVerticalFilter={sourceVerticalFilter}
              setSourceVerticalFilter={setSourceVerticalFilter}
              onProbeSource={handleProbeSource}
            />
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
                    type="button"
                    disabled={!selectedLeadId || busy !== null}
                    onClick={() => handleDiagnoseLead(selectedLeadId)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-semibold"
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

          {/* TAB 4: WEBSITE DIAGNOSIS, CRAWL CACHE, MX CHECK, MISSED-CALL SCORING & REVENUE CALC */}
          {activeTab === "diagnosis" && (
            <RiDiagnosisTab
              selectedLead={selectedLead}
              selectedLeadId={selectedLeadId}
              diagnosisData={diagnosisData}
              evidenceList={evidenceList}
              busy={busy}
              lastCrawlResult={lastCrawlResult}
              adhocMxResult={adhocMxResult}
              onCrawlLead={handleCrawlLead}
              onCheckLeadMx={handleCheckLeadMx}
              onCheckAdhocMx={handleCheckAdhocMx}
              shopperPhone={shopperPhone}
              setShopperPhone={setShopperPhone}
              shopperBasis={shopperBasis}
              setShopperBasis={setShopperBasis}
              shopperOutcome={shopperOutcome}
              setShopperOutcome={setShopperOutcome}
              onLogSecretShopper={handleLogSecretShopper}
              calcCalls={calcCalls}
              setCalcCalls={setCalcCalls}
              calcUnans={calcUnans}
              setCalcUnans={setCalcUnans}
              calcConv={calcConv}
              setCalcConv={setCalcConv}
              calcValue={calcValue}
              setCalcValue={setCalcValue}
              calcResult={calcResult}
              onRunCalculator={handleRunCalculator}
            />
          )}

          {/* TAB 5: 18-SECTION PDF REPORTS & PROPOSAL STUDIO */}
          {activeTab === "pdf_proposals" && (
            <RiProposalsTab
              selectedLead={selectedLead}
              selectedLeadId={selectedLeadId}
              proposals={proposals}
              assets={assets}
              busy={busy}
              onGeneratePdfAndProposal={handleGeneratePdfAndProposal}
              onSaveProposalDraft={handleSaveProposalDraft}
              onDownloadOrOpenAsset={handleDownloadOrOpenAsset}
            />
          )}

          {/* TAB 6: NATIVE AI DEMO STUDIO & VIDEO LIBRARY */}
          {activeTab === "demo_studio" && (
            <RiDemoStudioTab
              overview={overview}
              demos={demos}
              selectedLeadId={selectedLeadId}
              demoType={demoType}
              setDemoType={setDemoType}
              demoDuration={demoDuration}
              setDemoDuration={setDemoDuration}
              demoVoice={demoVoice}
              setDemoVoice={setDemoVoice}
              busy={busy}
              videoPreviewByDemo={videoPreviewByDemo}
              onGenerateDemo={handleGenerateDemo}
              onRegenerateDemo={handleRegenerateDemo}
              onLoadInlineVideo={handleLoadInlineVideo}
              onDownloadOrOpenAsset={handleDownloadOrOpenAsset}
              fetchAuthenticatedBlob={fetchAuthenticatedBlob}
            />
          )}

          {/* TAB 7: HUMAN-IN-THE-LOOP APPROVAL CENTER & SUPPRESSION */}
          {activeTab === "approvals" && (
            <RiApprovalsTab
              approvals={approvals}
              leads={leads}
              suppressions={suppressions}
              outreachStats={outreachStats}
              busy={busy}
              onApprovalDecision={handleApprovalDecision}
              onSendApproved={handleSendApproved}
              onApproveAndQueue={handleApproveAndQueue}
              onProcessQueueTick={handleProcessQueueTick}
              onRecordOptOut={handleRecordOptOut}
              onRecordOptIn={handleRecordOptIn}
              onDownloadOrOpenAsset={handleDownloadOrOpenAsset}
              fetchAuthenticatedBlob={fetchAuthenticatedBlob}
            />
          )}

          {/* TAB 8: AGENT LOGS & BACKGROUND JOBS */}
          {activeTab === "agents_jobs" && (
            <RiJobsAndLogsTab
              jobs={jobs}
              agentLogs={agentLogs}
              busy={busy}
              onCancelJob={handleCancelJob}
              onRetryJob={handleRetryJob}
            />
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
