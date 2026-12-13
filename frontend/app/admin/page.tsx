"use client";

import React, { useEffect, useState } from "react";
import { AdminNavbar } from "@/components/admin/AdminNavbar";
import { AdminSidebar } from "@/components/admin/AdminSidebar";
import { PromptManagerPanel } from "@/components/admin/PromptManagerPanel";
import {
  VoiceOsAdminWorkspace,
  type VoiceOsSection,
} from "@/components/admin/voice-os/VoiceOsAdminWorkspace";
import { AdminOverviewSection } from "@/components/admin/sections/AdminOverviewSection";
import { AdminClientsSection } from "@/components/admin/sections/AdminClientsSection";
import { AdminServicesSection } from "@/components/admin/sections/AdminServicesSection";
import { AdminLeadHubSection } from "@/components/admin/sections/AdminLeadHubSection";
import { AdminIntegrationsSettingsSection } from "@/components/admin/sections/AdminIntegrationsSettingsSection";
import { AdminMonitoringSection } from "@/components/admin/sections/AdminMonitoringSection";
import { StatCard } from "@/components/dashboard/StatCard";
import { apiRequest } from "@/lib/api";
import { getAuthToken, isSuperAdminUser } from "@/lib/auth";
import {
  Activity,
  Building2,
  CircleDollarSign,
  Cpu,
  ExternalLink,
  Layers,
  Link2,
  Megaphone,
  PhoneCall,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";

type AdminTab =
  | "overview"
  | "clients"
  | "services"
  | "voice_os"
  | "leads"
  | "integrations"
  | "monitoring";

const AVAILABLE_INDUSTRIES = [
  "Financing",
  "Clinics / Hospitals",
  "Real Estate / Property",
  "E-Commerce",
];

const INDUSTRY_AGENT_PROFILES: Record<string, string[]> = {
  Financing: [
    "master_orchestrator",
    "finance_tracker_agent",
    "researcher_agent",
    "reviewer_agent",
    "campaign_strategist_agent",
  ],
  "Clinics / Hospitals": [
    "master_orchestrator",
    "whatsapp_concierge_agent",
    "researcher_agent",
    "reviewer_agent",
    "planner_agent",
  ],
  "Real Estate / Property": [
    "master_orchestrator",
    "whatsapp_concierge_agent",
    "finance_tracker_agent",
    "campaign_strategist_agent",
    "reviewer_agent",
  ],
  "E-Commerce": [
    "master_orchestrator",
    "whatsapp_concierge_agent",
    "campaign_strategist_agent",
    "executor_agent",
    "reviewer_agent",
  ],
};

function normalizeTabId(raw: string): AdminTab {
  if (raw === "platform") return "overview";
  if (raw === "tenants" || raw === "governance") return "clients";
  if (raw === "prompts") return "voice_os";
  if (raw === "agents" || raw === "voice_settings") return "integrations";
  if (raw === "approvals") return "overview";
  if (
    raw === "overview" ||
    raw === "clients" ||
    raw === "services" ||
    raw === "voice_os" ||
    raw === "leads" ||
    raw === "integrations" ||
    raw === "monitoring"
  ) {
    return raw;
  }
  return "overview";
}

export default function AdminDashboardPage() {
  const [activeTab, setActiveTab] = useState<AdminTab>("overview");
  const [voiceOsSubView, setVoiceOsSubView] = useState<"console" | "prompts">("console");
  const [voiceOsSection, setVoiceOsSection] = useState<VoiceOsSection>("overview");
  const [ops, setOps] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<boolean>(false);

  const showStatus = (msg: string, isError = false) => {
    setActionError(isError);
    setActionMessage(msg);
  };

  // Global Client Context
  const [selectedTenantId, setSelectedTenantId] = useState<string>("");
  const [selectedTenantForLeadGen, setSelectedTenantForLeadGen] = useState<string>("");
  const [leadGenIndustry, setLeadGenIndustry] = useState<string>("Financing");
  const [leadGenLocation, setLeadGenLocation] = useState<string>("Dubai, UAE");

  // Integration Connect Modal
  const [integrationModalOpen, setIntegrationModalOpen] = useState(false);
  const [modalTenantId, setModalTenantId] = useState("");
  const [modalProvider, setModalProvider] = useState("");
  const [modalAccountIdentifier, setModalAccountIdentifier] = useState("");
  const [modalApiKey, setModalApiKey] = useState("");
  const [modalOAuthUrl, setModalOAuthUrl] = useState<string | null>(null);
  const [connectingIntegration, setConnectingIntegration] = useState(false);

  // Provision New Client Modal
  const [provisionModalOpen, setProvisionModalOpen] = useState(false);
  const [provisionForm, setProvisionForm] = useState({
    name: "",
    industry: "Financing",
    service_slug: "office-receptionist",
    owner_email: "",
    owner_name: "",
    plan_name: "growth",
    price: 399,
    status: "active",
  });
  const [provisioning, setProvisioning] = useState(false);

  // Legacy Voice Fallback Credentials
  const [voiceCredsStatus, setVoiceCredsStatus] = useState<any>(null);
  const [voiceCredsForm, setVoiceCredsForm] = useState({
    retell_api_key: "",
    retell_webhook_secret: "",
    telnyx_api_key: "",
    telnyx_connection_id: "",
    telnyx_default_number: "",
    telnyx_default_country: "US",
    calcom_api_key: "",
  });
  const [savingVoiceCreds, setSavingVoiceCreds] = useState(false);
  const [provisioningVoiceTenantId, setProvisioningVoiceTenantId] = useState<string | null>(null);

  // Global Platform Settings
  const [platformSettingsForm, setPlatformSettingsForm] = useState({
    default_fast_model: "llama-3.3-70b-versatile",
    default_reasoning_model: "deepseek-reasoner",
    default_tenant_daily_token_budget: 250000,
    rate_limit_agent_rpm: 20,
    mandatory_approval_for_campaigns: true,
    mandatory_approval_for_bulk_outreach: true,
  });
  const [savingSettings, setSavingSettings] = useState(false);
  const [resettingCircuit, setResettingCircuit] = useState(false);

  const fetchVoiceCredentials = async () => {
    const res = await apiRequest("/api/v1/admin/voice-credentials");
    if (res.success && res.data) {
      setVoiceCredsStatus(res.data);
      setVoiceCredsForm((prev) => ({
        ...prev,
        telnyx_connection_id: res.data?.telnyx?.connection_id || prev.telnyx_connection_id,
        telnyx_default_number: res.data?.telnyx?.default_number || prev.telnyx_default_number,
        telnyx_default_country: res.data?.telnyx?.default_country || prev.telnyx_default_country || "US",
      }));
    }
  };

  const fetchOperationsData = async () => {
    setLoading(true);
    try {
      const res = await apiRequest("/api/v1/admin/operations");
      if (res.success && res.data) {
        setOps(res.data);
        if (res.data.platform_settings) {
          setPlatformSettingsForm({
            default_fast_model: res.data.platform_settings.default_fast_model || "llama-3.3-70b-versatile",
            default_reasoning_model: res.data.platform_settings.default_reasoning_model || "deepseek-reasoner",
            default_tenant_daily_token_budget:
              Number(res.data.platform_settings.default_tenant_daily_token_budget) || 250000,
            rate_limit_agent_rpm: Number(res.data.platform_settings.rate_limit_agent_rpm) || 20,
            mandatory_approval_for_campaigns: Boolean(
              res.data.platform_settings.mandatory_approval_for_campaigns ?? true
            ),
            mandatory_approval_for_bulk_outreach: Boolean(
              res.data.platform_settings.mandatory_approval_for_bulk_outreach ?? true
            ),
          });
        }
        if (res.data.tenants && res.data.tenants.length > 0 && !selectedTenantId) {
          const first = res.data.tenants[0];
          setSelectedTenantId(first.id);
          setSelectedTenantForLeadGen(first.id);
          setLeadGenIndustry(first.industry || "Financing");
        }
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSelectSection = (itemId: string) => {
    if (itemId === "prompts") {
      setActiveTab("voice_os");
      setVoiceOsSubView("prompts");
    } else {
      const target = normalizeTabId(itemId);
      setActiveTab(target);
      if (target === "voice_os") {
        setVoiceOsSubView("console");
      }
    }
    if (typeof window !== "undefined") {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  useEffect(() => {
    if (!getAuthToken()) {
      window.location.href = "/login";
      return;
    }
    if (!isSuperAdminUser()) {
      window.location.href = "/dashboard";
      return;
    }

    if (typeof window !== "undefined") {
      const urlParams = new URLSearchParams(window.location.search);
      const tabParam = urlParams.get("tab");
      const sectionParam = urlParams.get("section");
      const connectedProvider = urlParams.get("connected");
      const statusParam = urlParams.get("status");
      const oauthError = urlParams.get("error");
      if (
        sectionParam &&
        (["overview", "tenants", "numbers", "handoff", "audit"] as const).includes(
          sectionParam as VoiceOsSection
        )
      ) {
        setVoiceOsSection(sectionParam as VoiceOsSection);
      }
      if (tabParam) {
        handleSelectSection(tabParam);
        window.history.replaceState({}, document.title, window.location.pathname);
      }
      if (oauthError) {
        showStatus(`Error: OAuth integration failed: ${oauthError}`, true);
        setActiveTab("integrations");
        window.history.replaceState({}, document.title, window.location.pathname);
      } else if (connectedProvider && statusParam === "success") {
        showStatus(`${connectedProvider.replace(/_/g, " ").toUpperCase()} connected via OAuth 2.0.`);
        setActiveTab("integrations");
        window.history.replaceState({}, document.title, window.location.pathname);
      }
    }

    const onAdminJump = (e: Event) => {
      const id = (e as CustomEvent<{ id: string }>).detail?.id;
      if (id) handleSelectSection(id);
    };
    window.addEventListener("talox:admin-jump", onAdminJump);

    void fetchOperationsData();
    void fetchVoiceCredentials();
    return () => window.removeEventListener("talox:admin-jump", onAdminJump);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSelectClient = (tenantId: string) => {
    setSelectedTenantId(tenantId);
    setSelectedTenantForLeadGen(tenantId);
    const tenant = (ops?.tenants || []).find((t: any) => t.id === tenantId);
    if (tenant?.industry) setLeadGenIndustry(tenant.industry);
  };

  const handleProvisionClient = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!provisionForm.name.trim() || !provisionForm.owner_email.trim()) {
      showStatus("Error: Business name and client owner email are required.", true);
      return;
    }
    setProvisioning(true);
    try {
      const res = await apiRequest("/api/v1/admin/tenants/provision", {
        method: "POST",
        body: JSON.stringify(provisionForm),
      });
      if (res.success) {
        showStatus(`Workspace "${res.data?.name || provisionForm.name}" provisioned.`);
        setProvisionModalOpen(false);
        setProvisionForm({
          name: "",
          industry: "Financing",
          service_slug: "office-receptionist",
          owner_email: "",
          owner_name: "",
          plan_name: "growth",
          price: 399,
          status: "active",
        });
        void fetchOperationsData();
      } else {
        showStatus(`Error provisioning workspace: ${res.error?.message || "Failed"}`, true);
      }
    } finally {
      setProvisioning(false);
    }
  };

  const handleUpdateTenantStatus = async (tenantId: string, newStatus: string) => {
    const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status: newStatus }),
    });
    if (res.success) {
      showStatus(`Client workspace updated to ${newStatus.toUpperCase()}.`);
      void fetchOperationsData();
    } else {
      showStatus(`Error: ${res.error?.message || "Failed to update status"}`, true);
    }
  };

  const handleAssignIndustry = async (tenantId: string, industry: string) => {
    const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/assign`, {
      method: "PATCH",
      body: JSON.stringify({ industry }),
    });
    if (res.success) {
      showStatus(`Assigned industry "${industry}" to workspace.`);
      void fetchOperationsData();
    } else {
      showStatus(`Error: ${res.error?.message || "Failed to assign industry"}`, true);
    }
  };

  const handleToggleServiceActive = async (serviceId: string, currentActive: boolean) => {
    const res = await apiRequest(`/api/v1/services/${serviceId}`, {
      method: "PATCH",
      body: JSON.stringify({ active: !currentActive }),
    });
    if (res.success) {
      showStatus(`Service ${!currentActive ? "activated" : "disabled"}.`);
      void fetchOperationsData();
    }
  };

  const handleToggleAgentActive = async (agentName: string, currentActive: boolean) => {
    const res = await apiRequest(`/api/v1/admin/agents/${agentName}`, {
      method: "PATCH",
      body: JSON.stringify({ active: !currentActive }),
    });
    if (res.success) {
      showStatus(`Agent ${agentName} is now ${!currentActive ? "Operational" : "Paused"}.`);
      void fetchOperationsData();
    }
  };

  const handleSavePlatformSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingSettings(true);
    try {
      const res = await apiRequest("/api/v1/admin/settings", {
        method: "PATCH",
        body: JSON.stringify(platformSettingsForm),
      });
      if (res.success) {
        showStatus("Platform AI routing & governance settings saved.");
        void fetchOperationsData();
      } else {
        showStatus(`Error: ${res.error?.message || "Failed to save settings"}`, true);
      }
    } finally {
      setSavingSettings(false);
    }
  };

  const handleResetCircuit = async (tenantId: string) => {
    setResettingCircuit(true);
    try {
      const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/reset-circuit`, {
        method: "POST",
      });
      if (res.success) {
        showStatus("Circuit breaker reset cleanly.");
        void fetchOperationsData();
      } else {
        showStatus(`Error: ${res.error?.message || "Failed to reset circuit"}`, true);
      }
    } finally {
      setResettingCircuit(false);
    }
  };

  const handleApprovePayment = async (tenantId: string) => {
    const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/approve-payment`, {
      method: "POST",
      body: JSON.stringify({ notes: "Verified and approved by Platform Owner" }),
    });
    if (res.success) {
      showStatus("Bank transfer approved! Client AI services activated.");
      void fetchOperationsData();
    }
  };

  const handleReviewApproval = async (approvalId: string, decision: "approved" | "rejected") => {
    const res = await apiRequest(`/api/v1/admin/approvals/${approvalId}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, reason: `Reviewed by Platform Owner (${decision})` }),
    });
    if (res.success) {
      showStatus(`Approval ${decision}.`);
      void fetchOperationsData();
    }
  };

  const handleTriggerLeadGen = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetId =
      selectedTenantForLeadGen && selectedTenantForLeadGen !== "all"
        ? selectedTenantForLeadGen
        : selectedTenantId;
    if (!targetId) return;
    showStatus(`Generating leads in "${leadGenLocation}"...`);
    const res = await apiRequest(`/api/v1/admin/tenants/${targetId}/run-lead-gen`, {
      method: "POST",
      body: JSON.stringify({ industry: leadGenIndustry, location: leadGenLocation, limit: 5 }),
    });
    if (res.success) {
      showStatus(
        `Lead generation complete: ${res.data?.created_count || 0} leads added (${res.data?.skipped_duplicates || 0} skipped).`
      );
      void fetchOperationsData();
    } else {
      showStatus(`Error: ${res.error?.message || "Lead generation failed"}`, true);
    }
  };

  const handleAdminQualifyLead = async (tenantId: string, leadId: string, leadName: string) => {
    showStatus(`AI-scoring "${leadName}"...`);
    const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/leads/${leadId}/qualify`, {
      method: "POST",
    });
    if (res.success) {
      showStatus(`Lead "${leadName}" scored at ${res.data?.qualification_score ?? 95}%.`);
      void fetchOperationsData();
    }
  };

  const handleAdminProvisionVoice = async (tenantId: string, tenantName: string) => {
    setProvisioningVoiceTenantId(tenantId);
    try {
      const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/receptionist/provision`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      if (res.success) {
        showStatus(`Voice AI synced for "${tenantName}".`);
        void fetchOperationsData();
      } else {
        showStatus(`Error: ${res.error?.message || "Provision failed"}`, true);
      }
    } finally {
      setProvisioningVoiceTenantId(null);
    }
  };

  const handleSaveVoiceCredentials = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingVoiceCreds(true);
    try {
      const payload: Record<string, string> = {};
      if (voiceCredsForm.retell_api_key.trim()) payload.retell_api_key = voiceCredsForm.retell_api_key.trim();
      if (voiceCredsForm.retell_webhook_secret.trim()) {
        payload.retell_webhook_secret = voiceCredsForm.retell_webhook_secret.trim();
      }
      if (voiceCredsForm.telnyx_api_key.trim()) payload.telnyx_api_key = voiceCredsForm.telnyx_api_key.trim();
      if (voiceCredsForm.telnyx_connection_id.trim()) {
        payload.telnyx_connection_id = voiceCredsForm.telnyx_connection_id.trim();
      }
      if (voiceCredsForm.telnyx_default_number.trim()) {
        payload.telnyx_default_number = voiceCredsForm.telnyx_default_number.trim();
      }
      if (voiceCredsForm.telnyx_default_country.trim()) {
        payload.telnyx_default_country = voiceCredsForm.telnyx_default_country.trim();
      }
      if (voiceCredsForm.calcom_api_key.trim()) payload.calcom_api_key = voiceCredsForm.calcom_api_key.trim();

      const res = await apiRequest("/api/v1/admin/voice-credentials", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (res.success) {
        showStatus("Legacy fallback credentials saved.");
        setVoiceCredsForm((prev) => ({
          ...prev,
          retell_api_key: "",
          retell_webhook_secret: "",
          telnyx_api_key: "",
          calcom_api_key: "",
        }));
        void fetchVoiceCredentials();
      } else {
        showStatus(`Error: ${res.error?.message || "Save failed"}`, true);
      }
    } finally {
      setSavingVoiceCreds(false);
    }
  };

  const handleOpenConnectIntegration = async (tenantId: string, provider: string) => {
    setModalTenantId(tenantId);
    setModalProvider(provider);
    setModalAccountIdentifier("");
    setModalApiKey("");
    setModalOAuthUrl(null);
    setIntegrationModalOpen(true);
    try {
      const res = await apiRequest(
        `/api/v1/admin/tenants/${tenantId}/integrations/oauth-url?provider=${encodeURIComponent(provider)}&return_to=/admin`
      );
      if (res.success && res.data?.authorization_url) {
        setModalOAuthUrl(res.data.authorization_url);
        window.open(res.data.authorization_url, "_blank", "width=600,height=700");
      }
    } catch {
      // Allow manual linking
    }
  };

  const handleConfirmConnectIntegration = async () => {
    if (!modalTenantId || !modalProvider) return;
    setConnectingIntegration(true);
    try {
      const res = await apiRequest(`/api/v1/admin/tenants/${modalTenantId}/integrations/connect`, {
        method: "POST",
        body: JSON.stringify({
          provider: modalProvider,
          account_identifier: modalAccountIdentifier || `${modalProvider}_verified_account`,
          api_key: modalApiKey.trim() || undefined,
          status: "connected",
        }),
      });
      if (res.success) {
        showStatus(`${modalProvider.toUpperCase()} connected and approved.`);
        setIntegrationModalOpen(false);
        void fetchOperationsData();
      } else {
        showStatus(`Error: ${res.error?.message || "Connection failed"}`, true);
      }
    } finally {
      setConnectingIntegration(false);
    }
  };

  const handleIntegrationAction = async (
    integrationId: string,
    action: "revoke" | "reconnect" | "test" | "approve"
  ) => {
    if (integrationId.startsWith("unlinked_")) {
      const parts = integrationId.split("_");
      handleOpenConnectIntegration(parts[1], parts.slice(2).join("_"));
      return;
    }
    const res = await apiRequest(`/api/v1/admin/integrations/${integrationId}/action`, {
      method: "POST",
      body: JSON.stringify({ action }),
    });
    if (res.success) {
      showStatus(`Integration action "${action}" succeeded.`);
      void fetchOperationsData();
    } else {
      showStatus(`Error: ${res.error?.message || "Action failed"}`, true);
    }
  };

  const stats = ops?.stats || {
    total_tenants: 0,
    active_tenants: 0,
    suspended_tenants: 0,
    monthly_recurring_revenue: 0,
    total_collected_payments: 0,
    total_agent_executions: 0,
  };
  const tenants: any[] = ops?.tenants || [];
  const selectedTenant = tenants.find((t: any) => t.id === selectedTenantId) || tenants[0];
  const activeIndustry = selectedTenant?.industry || "Financing";
  const allowedAgentNames =
    INDUSTRY_AGENT_PROFILES[activeIndustry] || INDUSTRY_AGENT_PROFILES.Financing;
  const allAgents: any[] = ops?.ai_agents?.agents || [];
  const clientAgents = allAgents.filter((ag: any) => allowedAgentNames.includes(ag.name));
  const defaultFastModel = ops?.platform_settings?.default_fast_model || "llama-3.3-70b-versatile";
  const defaultReasoningModel = ops?.platform_settings?.default_reasoning_model || "deepseek-reasoner";
  const dailyTokenBudget = Number(ops?.platform_settings?.default_tenant_daily_token_budget) || 250000;

  const allLeads: any[] = ops?.lead_gen_outreach?.leads || [];
  const filteredLeads =
    selectedTenantForLeadGen && selectedTenantForLeadGen !== "all"
      ? allLeads.filter((l: any) => l.tenant_id === selectedTenantForLeadGen)
      : allLeads;

  const TABS: { id: AdminTab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { id: "overview", label: "1. Overview & Approvals", icon: ShieldAlert },
    { id: "clients", label: "2. Clients & Workspaces", icon: Building2 },
    { id: "services", label: "3. 7 Services & Pricing", icon: Layers },
    { id: "voice_os", label: "4. Voice OS & Prompts", icon: PhoneCall },
    { id: "leads", label: "5. Lead Finder & Growth", icon: Megaphone },
    { id: "integrations", label: "6. Integrations & Settings", icon: Link2 },
    { id: "monitoring", label: "7. Health & Audit Logs", icon: Activity },
  ];

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 flex flex-col">
      <AdminNavbar />

      <div className="flex flex-1">
        <AdminSidebar currentPath="/admin" activeTab={activeTab} onTabChange={handleSelectSection} />

        <main className="flex-1 p-4 sm:p-6 max-w-7xl mx-auto w-full space-y-6">
          {/* Header Row */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-800 pb-4">
            <div>
              <h1 className="text-xl sm:text-2xl font-bold text-white flex items-center gap-2">
                <ShieldAlert className="h-5 w-5 text-amber-400" />
                TeloxTech Command Center
              </h1>
              <p className="text-xs text-slate-400 mt-0.5">
                Structured workspace for your 7 services, Voice OS, Lead Finders, WhatsApp &amp; Global Settings.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2.5">
              {tenants.length > 0 && (
                <select
                  value={selectedTenantId}
                  onChange={(e) => handleSelectClient(e.target.value)}
                  className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs font-semibold text-white focus:border-emerald-500 focus:outline-none"
                >
                  {tenants.map((t: any) => (
                    <option key={t.id} value={t.id}>
                      {t.name} ({t.industry})
                    </option>
                  ))}
                </select>
              )}
              <button
                type="button"
                onClick={() => void fetchOperationsData()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
                Refresh
              </button>
            </div>
          </div>

          {actionMessage && (
            <div
              className={`rounded-xl px-4 py-3 text-xs font-medium flex items-center justify-between border ${
                actionError
                  ? "bg-red-500/10 border-red-500/30 text-red-300"
                  : "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
              }`}
            >
              <span>{actionMessage}</span>
              <button type="button" onClick={() => setActionMessage(null)} className="font-bold">
                ✕
              </button>
            </div>
          )}

          {/* Global KPI Row */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              title="Registered Clients"
              value={loading ? "..." : stats.total_tenants}
              icon={Building2}
              badge={{ text: `${stats.active_tenants} Active`, variant: "success" }}
              subtext={`${stats.suspended_tenants} Suspended / Pending`}
            />
            <StatCard
              title="Monthly Recurring (MRR)"
              value={loading ? "..." : `$${stats.monthly_recurring_revenue.toLocaleString()}`}
              icon={CircleDollarSign}
              badge={{ text: "Active Subscriptions", variant: "success" }}
              subtext={`Collected: $${stats.total_collected_payments.toLocaleString()}`}
            />
            <StatCard
              title="AI Agent Executions"
              value={loading ? "..." : stats.total_agent_executions}
              icon={Cpu}
              badge={{ text: `${ops?.ai_agents?.total_tokens_consumed || 0} Tokens`, variant: "neutral" }}
              subtext={`AI Cost: $${(ops?.ai_agents?.total_ai_cost_usd || 0).toFixed(4)}`}
            />
            <StatCard
              title="Leads & Meetings"
              value={loading ? "..." : ops?.lead_gen_outreach?.summary?.total_leads || 0}
              icon={Activity}
              badge={{
                text: `${ops?.lead_gen_outreach?.summary?.meetings_booked || 0} Meetings`,
                variant: "success",
              }}
              subtext={`Conversion: ${ops?.lead_gen_outreach?.summary?.conversion_rate || 0}%`}
            />
          </div>

          {/* Clean 7-Tab Navigation Bar */}
          <div className="sticky top-16 z-20 -mx-4 sm:-mx-6 px-4 sm:px-6 py-3 bg-slate-900/95 backdrop-blur flex flex-wrap gap-2 border-b border-slate-800">
            {TABS.map((t) => {
              const Icon = t.icon;
              const active = activeTab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => handleSelectSection(t.id)}
                  className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                    active
                      ? "bg-emerald-600 text-white shadow-sm"
                      : "bg-slate-950 text-slate-400 hover:text-white border border-slate-800"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{t.label}</span>
                </button>
              );
            })}
          </div>

          {/* Active Section Content */}
          {activeTab === "overview" && (
            <AdminOverviewSection
              ops={ops}
              onApprovePayment={handleApprovePayment}
              onReviewApproval={handleReviewApproval}
              onOpenVoiceOs={(section) => {
                setVoiceOsSection(section);
                setVoiceOsSubView("console");
                setActiveTab("voice_os");
              }}
            />
          )}

          {activeTab === "clients" && (
            <AdminClientsSection
              tenants={tenants}
              selectedTenantId={selectedTenantId}
              availableIndustries={AVAILABLE_INDUSTRIES}
              provisioningVoiceTenantId={provisioningVoiceTenantId}
              onSelectClient={handleSelectClient}
              onOpenProvisionModal={() => setProvisionModalOpen(true)}
              onAssignIndustry={handleAssignIndustry}
              onUpdateTenantStatus={handleUpdateTenantStatus}
              onProvisionVoice={handleAdminProvisionVoice}
              onJumpToLeads={(t) => {
                setSelectedTenantId(t.id);
                setSelectedTenantForLeadGen(t.id);
                if (t.industry) setLeadGenIndustry(t.industry);
                setActiveTab("leads");
              }}
              onStatusMessage={showStatus}
              onRefreshParent={fetchOperationsData}
            />
          )}

          {activeTab === "services" && (
            <AdminServicesSection ops={ops} onToggleServiceActive={handleToggleServiceActive} />
          )}

          {activeTab === "voice_os" && (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setVoiceOsSubView("console")}
                  className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                    voiceOsSubView === "console"
                      ? "bg-emerald-600 text-white"
                      : "border border-slate-800 bg-slate-950 text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  Voice OS Operations &amp; SIP
                </button>
                <button
                  type="button"
                  onClick={() => setVoiceOsSubView("prompts")}
                  className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                    voiceOsSubView === "prompts"
                      ? "bg-emerald-600 text-white"
                      : "border border-slate-800 bg-slate-950 text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  Prompt Manager
                </button>
              </div>
              {voiceOsSubView === "console" ? (
                <VoiceOsAdminWorkspace initialSection={voiceOsSection} />
              ) : (
                <PromptManagerPanel />
              )}
            </div>
          )}

          {activeTab === "leads" && (
            <AdminLeadHubSection
              tenants={tenants}
              availableIndustries={AVAILABLE_INDUSTRIES}
              selectedTenantForLeadGen={selectedTenantForLeadGen}
              leadGenIndustry={leadGenIndustry}
              leadGenLocation={leadGenLocation}
              filteredLeads={filteredLeads}
              onChangeTenant={setSelectedTenantForLeadGen}
              onChangeIndustry={setLeadGenIndustry}
              onChangeLocation={setLeadGenLocation}
              onSubmitGenerateLeads={handleTriggerLeadGen}
              onQualifyLead={handleAdminQualifyLead}
            />
          )}

          {activeTab === "integrations" && (
            <AdminIntegrationsSettingsSection
              ops={ops}
              tenants={tenants}
              selectedTenantId={selectedTenantId}
              selectedTenant={selectedTenant}
              activeIndustry={activeIndustry}
              dailyTokenBudget={dailyTokenBudget}
              clientAgents={clientAgents}
              defaultFastModel={defaultFastModel}
              defaultReasoningModel={defaultReasoningModel}
              platformSettingsForm={platformSettingsForm}
              setPlatformSettingsForm={setPlatformSettingsForm}
              savingSettings={savingSettings}
              resettingCircuit={resettingCircuit}
              voiceCredsStatus={voiceCredsStatus}
              voiceCredsForm={voiceCredsForm}
              setVoiceCredsForm={setVoiceCredsForm}
              savingVoiceCreds={savingVoiceCreds}
              onSelectClient={handleSelectClient}
              onOpenConnectIntegration={handleOpenConnectIntegration}
              onIntegrationAction={handleIntegrationAction}
              onToggleAgentActive={handleToggleAgentActive}
              onSavePlatformSettings={handleSavePlatformSettings}
              onResetCircuit={handleResetCircuit}
              onSaveVoiceCredentials={handleSaveVoiceCredentials}
            />
          )}

          {activeTab === "monitoring" && <AdminMonitoringSection ops={ops} />}
        </main>
      </div>

      {/* Integration Connect Modal */}
      {integrationModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-950 p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Link2 className="h-5 w-5 text-emerald-400" />
                <h3 className="font-bold text-white text-base">
                  Connect {modalProvider.toUpperCase()}
                </h3>
              </div>
              <button onClick={() => setIntegrationModalOpen(false)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            {modalOAuthUrl && (
              <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/20 p-3 text-xs text-emerald-300 flex items-center justify-between">
                <span>OAuth launched in new tab.</span>
                <a
                  href={modalOAuthUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-bold underline inline-flex items-center gap-1"
                >
                  Re-open <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            )}
            <input
              type="text"
              value={modalAccountIdentifier}
              onChange={(e) => setModalAccountIdentifier(e.target.value)}
              placeholder="Client Email / Phone / Account ID"
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
            />
            {modalProvider === "booking_provider" && (
              <input
                type="password"
                value={modalApiKey}
                onChange={(e) => setModalApiKey(e.target.value)}
                placeholder="Booking API Key (optional)"
                className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white"
              />
            )}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setIntegrationModalOpen(false)}
                className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs text-slate-300"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={connectingIntegration}
                onClick={handleConfirmConnectIntegration}
                className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-500"
              >
                {connectingIntegration ? "Linking..." : "Confirm & Link"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Provision Client Modal */}
      {provisionModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-950 p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="font-bold text-white text-base">Provision New Client Workspace</h3>
              <button onClick={() => setProvisionModalOpen(false)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={handleProvisionClient} className="space-y-3 text-xs">
              <input
                type="text"
                required
                value={provisionForm.name}
                onChange={(e) => setProvisionForm({ ...provisionForm, name: e.target.value })}
                placeholder="Business Name *"
                className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
              />
              <div className="grid grid-cols-2 gap-3">
                <select
                  value={provisionForm.industry}
                  onChange={(e) => setProvisionForm({ ...provisionForm, industry: e.target.value })}
                  className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
                >
                  {AVAILABLE_INDUSTRIES.map((ind) => (
                    <option key={ind} value={ind}>
                      {ind}
                    </option>
                  ))}
                </select>
                <select
                  value={provisionForm.plan_name}
                  onChange={(e) => {
                    const tier = e.target.value;
                    const price = tier === "starter" ? 149 : tier === "scale" ? 499 : 249;
                    setProvisionForm({ ...provisionForm, plan_name: tier, price });
                  }}
                  className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
                >
                  <option value="starter">Starter — $149/mo</option>
                  <option value="growth">Growth — $249/mo</option>
                  <option value="scale">Scale — $499/mo</option>
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <input
                  type="email"
                  required
                  value={provisionForm.owner_email}
                  onChange={(e) => setProvisionForm({ ...provisionForm, owner_email: e.target.value })}
                  placeholder="Client Owner Email *"
                  className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
                />
                <input
                  type="text"
                  value={provisionForm.owner_name}
                  onChange={(e) => setProvisionForm({ ...provisionForm, owner_name: e.target.value })}
                  placeholder="Contact Name"
                  className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setProvisionModalOpen(false)}
                  className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={provisioning}
                  className="rounded-lg bg-emerald-600 px-4 py-2 font-bold text-white hover:bg-emerald-500"
                >
                  {provisioning ? "Creating..." : "Create & Provision"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
