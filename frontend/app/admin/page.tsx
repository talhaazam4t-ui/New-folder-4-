"use client";

import React, { useEffect, useState } from "react";
import { AdminNavbar } from "@/components/admin/AdminNavbar";
import { AdminSidebar } from "@/components/admin/AdminSidebar";
import { AdminEnterpriseGovernancePanel } from "@/components/admin/AdminEnterpriseGovernancePanel";
import { PromptManagerPanel } from "@/components/admin/PromptManagerPanel";
import {
  VoiceOsAdminWorkspace,
  type VoiceOsSection,
} from "@/components/admin/voice-os/VoiceOsAdminWorkspace";
import { StatCard } from "@/components/dashboard/StatCard";
import { apiRequest } from "@/lib/api";
import { getAuthToken, isSuperAdminUser } from "@/lib/auth";
import {
  ShieldAlert,
  Building2,
  CircleDollarSign,
  Cpu,
  Activity,
  Ban,
  CheckCircle,
  Layers,
  Link2,
  Megaphone,
  CheckCheck,
  RefreshCw,
  ExternalLink,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Sparkles,
  MapPin,
  PhoneCall,
  KeyRound,
  X,
} from "lucide-react";

type AdminTab =
  | "platform"
  | "agents"
  | "leads"
  | "integrations"
  | "monitoring"
  | "governance"
  | "prompts"
  | "voice_os";

const AVAILABLE_INDUSTRIES = [
  "Financing",
  "Clinics / Hospitals",
  "Real Estate / Property",
  "E-Commerce",
];

// Mapping of industry/package to tailored AI agent profiles
const INDUSTRY_AGENT_PROFILES: Record<string, string[]> = {
  "Financing": [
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

export default function AdminDashboardPage() {
  const [activeTab, setActiveTab] = useState<AdminTab>("platform");
  const [sidebarItem, setSidebarItem] = useState<string>("platform");
  const [voiceOsSection, setVoiceOsSection] = useState<VoiceOsSection>("overview");
  const [ops, setOps] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<boolean>(false);

  const showStatus = (msg: string, isError = false) => {
    setActionError(isError);
    setActionMessage(msg);
  };

  // Global Client / Workspace Selection across tabs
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

  // Admin Master Voice AI Credentials (Retell AI, Telnyx, Cal.com)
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

  const handleProvisionClient = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!provisionForm.name.trim() || !provisionForm.owner_email.trim()) {
      showStatus("Error: Business name and client owner email are required.", true);
      return;
    }
    setProvisioning(true);
    showStatus(`Provisioning client workspace "${provisionForm.name}"...`);
    try {
      const res = await apiRequest("/api/v1/admin/tenants/provision", {
        method: "POST",
        body: JSON.stringify(provisionForm),
      });
      if (res.success) {
        showStatus(`Workspace "${res.data?.name || provisionForm.name}" provisioned and activated successfully!`);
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
        fetchOperationsData();
      } else {
        showStatus(`Error provisioning workspace: ${res.error?.message || "Failed"}`, true);
      }
    } catch (err: any) {
      showStatus(`Error: ${err.message || "Failed to provision workspace"}`, true);
    } finally {
      setProvisioning(false);
    }
  };

  // Platform Runtime Settings Editor (/api/v1/admin/settings)
  const [platformSettingsForm, setPlatformSettingsForm] = useState({
    default_fast_model: "",
    default_reasoning_model: "",
    default_tenant_daily_token_budget: 150000,
    rate_limit_agent_rpm: 60,
    mandatory_approval_for_campaigns: true,
    mandatory_approval_for_bulk_outreach: true,
  });
  const [savingSettings, setSavingSettings] = useState(false);
  const [resettingCircuit, setResettingCircuit] = useState(false);
  const [editingCampaign, setEditingCampaign] = useState<any | null>(null);
  const [campaignMetricsForm, setCampaignMetricsForm] = useState({
    impressions: "0",
    clicks: "0",
    leads: "0",
    conversions: "0",
    spend: "0",
    revenue: "0",
  });
  const [savingMetrics, setSavingMetrics] = useState(false);

  const fetchVoiceCredentials = async () => {
    const res = await apiRequest("/api/v1/admin/voice-credentials");
    if (res.success && res.data) {
      setVoiceCredsStatus(res.data);
      setVoiceCredsForm((prev) => ({
        ...prev,
        telnyx_connection_id: res.data.telnyx?.connection_id || prev.telnyx_connection_id,
        telnyx_default_number: res.data.telnyx?.default_number || prev.telnyx_default_number,
        telnyx_default_country: res.data.telnyx?.default_country || prev.telnyx_default_country || "US",
      }));
    }
  };

  const handleSaveVoiceCredentials = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingVoiceCreds(true);
    try {
      const payload: Record<string, string> = {};
      if (voiceCredsForm.retell_api_key.trim()) {
        payload.retell_api_key = voiceCredsForm.retell_api_key.trim();
      }
      if (voiceCredsForm.retell_webhook_secret.trim()) {
        payload.retell_webhook_secret = voiceCredsForm.retell_webhook_secret.trim();
      }
      if (voiceCredsForm.telnyx_api_key.trim()) {
        payload.telnyx_api_key = voiceCredsForm.telnyx_api_key.trim();
      }
      if (voiceCredsForm.telnyx_connection_id.trim()) {
        payload.telnyx_connection_id = voiceCredsForm.telnyx_connection_id.trim();
      }
      if (voiceCredsForm.telnyx_default_number.trim()) {
        payload.telnyx_default_number = voiceCredsForm.telnyx_default_number.trim();
      }
      if (voiceCredsForm.telnyx_default_country.trim()) {
        payload.telnyx_default_country = voiceCredsForm.telnyx_default_country.trim().toUpperCase();
      }
      if (voiceCredsForm.calcom_api_key.trim()) {
        payload.calcom_api_key = voiceCredsForm.calcom_api_key.trim();
      }

      const res = await apiRequest("/api/v1/admin/voice-credentials", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      if (res.success && res.data) {
        setVoiceCredsStatus(res.data);
        setVoiceCredsForm({
          retell_api_key: "",
          retell_webhook_secret: "",
          telnyx_api_key: "",
          telnyx_connection_id: res.data.telnyx?.connection_id || "",
          telnyx_default_number: res.data.telnyx?.default_number || "",
          telnyx_default_country: res.data.telnyx?.default_country || "US",
          calcom_api_key: "",
        });
        showStatus("Master Voice AI credentials (Retell AI, Telnyx, Cal.com) encrypted and saved!");
      } else {
        showStatus(
          `Error: ${res.error?.message || "Failed to save master voice credentials."}`,
          true
        );
      }
    } finally {
      setSavingVoiceCreds(false);
    }
  };

  const handleAdminProvisionVoice = async (tenantId: string, tenantName: string) => {
    setProvisioningVoiceTenantId(tenantId);
    showStatus(`Provisioning Telnyx number & Retell AI Voice Receptionist for "${tenantName}"...`);
    try {
      const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/receptionist/provision`, {
        method: "POST",
      });
      if (res.success && res.data) {
        showStatus(
          `Office Receptionist provisioned for "${tenantName}" — AI Number: ${
            res.data.telnyx_phone_number || "Assigned"
          } (${res.data.provisioning_status}).`
        );
        fetchOperationsData();
      } else {
        showStatus(`Error: ${res.error?.message || "Failed to provision voice agent."}`, true);
      }
    } finally {
      setProvisioningVoiceTenantId(null);
    }
  };

  const fetchOperationsData = async () => {
    try {
      const res = await apiRequest("/api/v1/admin/operations");
      if (res.error?.code === "PERMISSION_DENIED") {
        window.location.href = "/dashboard";
        return;
      }
      if (res.data) {
        setOps(res.data);
        if (res.data.platform_settings) {
          setPlatformSettingsForm({
            default_fast_model: res.data.platform_settings.default_fast_model || "",
            default_reasoning_model: res.data.platform_settings.default_reasoning_model || "",
            default_tenant_daily_token_budget: Number(
              res.data.platform_settings.default_tenant_daily_token_budget ?? 150000
            ),
            rate_limit_agent_rpm: Number(res.data.platform_settings.rate_limit_agent_rpm ?? 60),
            mandatory_approval_for_campaigns: Boolean(
              res.data.platform_settings.mandatory_approval_for_campaigns ?? true
            ),
            mandatory_approval_for_bulk_outreach: Boolean(
              res.data.platform_settings.mandatory_approval_for_bulk_outreach ?? true
            ),
          });
        }
        const tenants = res.data.tenants || [];
        if (tenants.length > 0) {
          // If no client selected or selected client no longer exists, default to first tenant
          const currentExists = tenants.some((t: any) => t.id === selectedTenantId);
          const activeId = currentExists ? selectedTenantId : tenants[0].id;
          if (!currentExists) {
            setSelectedTenantId(activeId);
            setSelectedTenantForLeadGen(activeId);
            const activeTenant = tenants.find((t: any) => t.id === activeId);
            if (activeTenant?.industry) {
              setLeadGenIndustry(activeTenant.industry);
            }
          }
        }
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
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
        handleSidebarTabChange(tabParam);
        window.history.replaceState({}, document.title, window.location.pathname);
      }
      if (oauthError) {
        showStatus(`Error: OAuth integration failed: ${oauthError}`, true);
        setActiveTab("integrations");
        setSidebarItem("integrations");
        window.history.replaceState({}, document.title, window.location.pathname);
      } else if (connectedProvider && statusParam === "success") {
        showStatus(
          `${connectedProvider.replace(/_/g, " ").toUpperCase()} connected and verified via OAuth 2.0.`
        );
        setActiveTab("integrations");
        setSidebarItem("integrations");
        window.history.replaceState({}, document.title, window.location.pathname);
      }
    }

    fetchOperationsData();
    fetchVoiceCredentials();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSidebarTabChange = (itemId: string) => {
    setSidebarItem(itemId);
    if (itemId === "platform" || itemId === "tenants" || itemId === "services") {
      setActiveTab("platform");
      if (itemId === "tenants" || itemId === "services") {
        setTimeout(() => {
          document
            .getElementById(itemId === "tenants" ? "admin-tenants-section" : "admin-services-section")
            ?.scrollIntoView({ behavior: "smooth", block: "start" });
        }, 60);
      } else if (typeof window !== "undefined") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    } else if (itemId === "agents" || itemId === "approvals") {
      setActiveTab("agents");
      if (itemId === "approvals") {
        setTimeout(() => {
          document
            .getElementById("admin-approvals-section")
            ?.scrollIntoView({ behavior: "smooth", block: "start" });
        }, 60);
      } else if (typeof window !== "undefined") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    } else if (itemId === "leads") {
      setActiveTab("leads");
      if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
    } else if (itemId === "integrations" || itemId === "voice_settings") {
      setActiveTab("integrations");
      if (itemId === "voice_settings") {
        setTimeout(() => {
          document
            .getElementById("admin-voice-settings-section")
            ?.scrollIntoView({ behavior: "smooth", block: "start" });
        }, 60);
      } else if (typeof window !== "undefined") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    } else if (itemId === "governance") {
      setActiveTab("governance");
      if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
    } else if (itemId === "prompts") {
      setActiveTab("prompts");
      if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
    } else if (itemId === "voice_os") {
      setActiveTab("voice_os");
      if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
    } else {
      setActiveTab("monitoring");
      if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  // Handle switching global client context
  const handleSelectClient = (tenantId: string) => {
    setSelectedTenantId(tenantId);
    setSelectedTenantForLeadGen(tenantId);
    const tenant = (ops?.tenants || []).find((t: any) => t.id === tenantId);
    if (tenant?.industry) {
      setLeadGenIndustry(tenant.industry);
    }
    showStatus(`Switched active management context to "${tenant?.name || tenantId}".`);
  };

  const handleUpdateTenantStatus = async (tenantId: string, newStatus: string) => {
    showStatus(`Updating tenant status to "${newStatus}"...`);
    const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status: newStatus }),
    });
    if (res.success) {
      showStatus(
        newStatus === "active"
          ? "Account payment confirmed and workspace activated successfully."
          : `Tenant status set to "${newStatus}".`
      );
      fetchOperationsData();
    } else {
      showStatus(`Error: ${res.error?.message || "Failed to update status"}`, true);
    }
  };

  const handleAssignIndustry = async (tenantId: string, industry: string) => {
    showStatus(`Assigning industry "${industry}"...`);
    const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/assign`, {
      method: "PATCH",
      body: JSON.stringify({ industry }),
    });
    if (res.success) {
      showStatus(`Assigned industry "${industry}" to workspace.`);
      if (tenantId === selectedTenantId) {
        setLeadGenIndustry(industry);
      }
      fetchOperationsData();
    } else {
      showStatus(`Error: ${res.error?.message || "Failed to assign industry"}`, true);
    }
  };

  const handleToggleServiceActive = async (serviceId: string, active: boolean) => {
    const res = await apiRequest(`/api/v1/services/${serviceId}`, {
      method: "PATCH",
      body: JSON.stringify({ active: !active }),
    });
    if (!res.error && (res.id || res.data?.id || res.success)) {
      showStatus("Service availability updated.");
      fetchOperationsData();
    } else {
      showStatus(`Error: ${res.error?.message || "Failed to update service availability"}`, true);
    }
  };

  const handleToggleAgentActive = async (agentName: string, active: boolean) => {
    const res = await apiRequest(`/api/v1/admin/agents/${agentName}`, {
      method: "PATCH",
      body: JSON.stringify({ active: !active }),
    });
    if (res.success) {
      showStatus(`Agent "${agentName}" operational state updated.`);
      fetchOperationsData();
    } else {
      showStatus(`Error: ${res.error?.message || "Failed to toggle agent status"}`, true);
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
        fetchOperationsData();
      } else {
        showStatus(`Error: ${res.error?.message || "Failed to save platform settings"}`, true);
      }
    } finally {
      setSavingSettings(false);
    }
  };

  const handleResetCircuit = async (tenantId: string) => {
    if (!tenantId) return;
    setResettingCircuit(true);
    try {
      const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/reset-circuit`, {
        method: "POST",
      });
      if (res.success) {
        showStatus(
          res.message ||
            `Circuit breaker reset to ${res.data?.circuit_state || "CLOSED"} for workspace.`
        );
        fetchOperationsData();
      } else {
        showStatus(`Error: ${res.error?.message || "Failed to reset circuit breaker"}`, true);
      }
    } finally {
      setResettingCircuit(false);
    }
  };

  const handleApprovePayment = async (tenantId: string) => {
    setActionMessage("Verifying bank transfer and activating client AI services...");
    const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/approve-payment`, {
      method: "POST",
      body: JSON.stringify({ notes: "Verified and approved by Platform Owner" }),
    });
    if (res.success) {
      setActionMessage("Bank transfer approved! Client AI services are now activated.");
      fetchOperationsData();
    }
  };

  const handleReviewApproval = async (approvalId: string, decision: "approved" | "rejected") => {
    const res = await apiRequest(`/api/v1/admin/approvals/${approvalId}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, reason: `Reviewed by Platform Owner (${decision})` }),
    });
    if (res.success) {
      showStatus(`Approval ${decision}.`);
      fetchOperationsData();
    } else {
      showStatus(`Error: ${res.error?.message || "Failed to process approval review"}`, true);
    }
  };

  const handleTriggerLeadGen = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetId =
      selectedTenantForLeadGen && selectedTenantForLeadGen !== "all"
        ? selectedTenantForLeadGen
        : selectedTenantId;
    if (!targetId) return;

    const tenant = (ops?.tenants || []).find((t: any) => t.id === targetId);
    if (tenant?.status === "suspended") {
      showStatus("Error: Lead generation cannot execute on a suspended client workspace.", true);
      return;
    }

    showStatus(
      `Triggering live Google Maps lead generation in "${leadGenLocation}" for ${tenant?.name || "client"}...`
    );
    const res = await apiRequest(
      `/api/v1/admin/tenants/${targetId}/run-lead-gen`,
      {
        method: "POST",
        body: JSON.stringify({
          industry: leadGenIndustry,
          location: leadGenLocation,
          limit: 5,
        }),
      }
    );
    if (res.success) {
      showStatus(
        `Lead generation complete: ${res.data?.created_count || 0} verified leads generated in "${leadGenLocation}" (${res.data?.skipped_duplicates || 0} duplicates skipped).`
      );
      fetchOperationsData();
    } else {
      showStatus(`Error: Lead generation failed: ${res.error?.message || "Error"}`, true);
    }
  };

  const handleAdminQualifyLead = async (tenantId: string, leadId: string, leadName: string) => {
    showStatus(`AI-scoring lead "${leadName}" via Groq AI...`);
    const res = await apiRequest(`/api/v1/admin/tenants/${tenantId}/leads/${leadId}/qualify`, {
      method: "POST",
    });
    if (res.success) {
      const score = res.data?.qualification_score ?? 95;
      showStatus(
        `Lead "${leadName}" AI-scored at ${score}% (${res.data?.status || "qualified"}) — now live on client's dashboard!`
      );
      fetchOperationsData();
    } else {
      showStatus(`Error scoring lead "${leadName}": ${res.error?.message || "Failed"}`, true);
    }
  };

  const handleSaveCampaignMetrics = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingCampaign) return;
    setSavingMetrics(true);
    showStatus(`Updating real ad performance results for "${editingCampaign.name}"...`);
    try {
      const res = await apiRequest(
        `/api/v1/admin/tenants/${editingCampaign.tenant_id}/campaigns/${editingCampaign.id}/metrics`,
        {
          method: "POST",
          body: JSON.stringify({
            impressions: parseInt(campaignMetricsForm.impressions, 10) || 0,
            clicks: parseInt(campaignMetricsForm.clicks, 10) || 0,
            leads: parseInt(campaignMetricsForm.leads, 10) || 0,
            conversions: parseInt(campaignMetricsForm.conversions, 10) || 0,
            spend: parseFloat(campaignMetricsForm.spend) || 0,
            revenue: parseFloat(campaignMetricsForm.revenue) || 0,
          }),
        }
      );
      if (res.success) {
        showStatus(
          `Saved real ad results for "${editingCampaign.name}" (ROI: ${res.data?.roi_percentage ?? 0}%) — synced to client's Marketing & Dashboard!`
        );
        setEditingCampaign(null);
        fetchOperationsData();
      } else {
        showStatus(`Error saving ad metrics: ${res.error?.message || "Failed"}`, true);
      }
    } finally {
      setSavingMetrics(false);
    }
  };

  const handleOpenConnectIntegration = async (tenantId: string, provider: string) => {
    setModalTenantId(tenantId);
    setModalProvider(provider);
    setModalAccountIdentifier("");
    setModalApiKey("");
    setModalOAuthUrl(null);
    setIntegrationModalOpen(true);
    showStatus(`Preparing connection for ${provider.toUpperCase()}...`);

    try {
      const res = await apiRequest(
        `/api/v1/admin/tenants/${tenantId}/integrations/oauth-url?provider=${encodeURIComponent(provider)}&return_to=/admin`
      );
      if (res.success && res.data?.authorization_url) {
        setModalOAuthUrl(res.data.authorization_url);
        window.open(res.data.authorization_url, "_blank", "width=600,height=700");
        showStatus(
          `Redirecting to ${provider.toUpperCase()} authentication. Complete sign-in or enter account identifier below to link.`
        );
      } else if (res.success && res.data?.auth_method === "api_key") {
        showStatus(
          `Enter the ${res.data?.display_name || provider} account identifier below to link this provider.`
        );
      } else if (res.error) {
        showStatus(
          `Error: ${res.error.message} — You can still link an account identifier manually below.`,
          true
        );
      }
    } catch (err: any) {
      showStatus(`Error: ${err.message || "Failed to generate OAuth URL"}`, true);
    }
  };

  const handleConfirmConnectIntegration = async () => {
    if (!modalTenantId || !modalProvider) return;
    setConnectingIntegration(true);
    showStatus(`Linking and approving ${modalProvider.toUpperCase()} integration...`);

    try {
      const res = await apiRequest(
        `/api/v1/admin/tenants/${modalTenantId}/integrations/connect`,
        {
          method: "POST",
          body: JSON.stringify({
            provider: modalProvider,
            account_identifier: modalAccountIdentifier || `${modalProvider}_verified_account`,
            api_key: modalApiKey.trim() || undefined,
            status: "connected",
          }),
        }
      );
      if (res.success) {
        showStatus(`Integration ${modalProvider.toUpperCase()} successfully linked and approved!`);
        setIntegrationModalOpen(false);
        fetchOperationsData();
      } else {
        showStatus(`Error: ${res.error?.message || "Failed to link integration"}`, true);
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
      const tId = parts[1];
      const prov = parts.slice(2).join("_");
      handleOpenConnectIntegration(tId, prov);
      return;
    }

    showStatus(`Executing integration action "${action}"...`);
    const res = await apiRequest(`/api/v1/admin/integrations/${integrationId}/action`, {
      method: "POST",
      body: JSON.stringify({ action }),
    });
    if (res.success) {
      showStatus(`Integration action "${action}" completed successfully.`);
      fetchOperationsData();
    } else {
      showStatus(`Error: Action failed: ${res.error?.message || "Error"}`, true);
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

  // Dynamic filter for Tab 2 AI agents based on selected client's industry and subscribed packages
  const activeIndustry = selectedTenant?.industry || "Financing";
  const permittedAgentNames = INDUSTRY_AGENT_PROFILES[activeIndustry] || INDUSTRY_AGENT_PROFILES["Financing"];
  const clientAgents = (ops?.ai_agents?.agents || []).filter((ag: any) =>
    permittedAgentNames.includes(ag.name)
  );
  const allLeads: any[] = ops?.lead_gen_outreach?.leads || [];
  const filteredLeads = allLeads.filter(
    (l: any) =>
      !selectedTenantForLeadGen ||
      selectedTenantForLeadGen === "all" ||
      l.tenant_id === selectedTenantForLeadGen
  );
  const failedTasks: any[] = ops?.ai_agents?.failed_tasks || [];
  const dlqEntries: any[] = ops?.ai_agents?.dlq || [];
  const dailyTokenBudget = Number(
    ops?.platform_settings?.default_tenant_daily_token_budget ?? 150000
  );
  const defaultFastModel = ops?.platform_settings?.default_fast_model || "fast";
  const defaultReasoningModel = ops?.platform_settings?.default_reasoning_model || "reasoning";

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 flex flex-col font-sans">
      <AdminNavbar />

      <div className="flex flex-1">
        <AdminSidebar
          currentPath="/admin"
          activeTab={sidebarItem}
          onTabChange={handleSidebarTabChange}
        />

        <main className="flex-1 min-w-0 p-4 sm:p-6 md:p-8 space-y-8 max-w-7xl mx-auto w-full">
          {/* Header Banner */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-800 pb-6">
            <div>
              <div className="flex items-center gap-2">
                <ShieldAlert className="h-6 w-6 text-emerald-400" />
                <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
                  Owner / Super Admin Operations Console
                </h1>
              </div>
              <p className="mt-1 text-xs sm:text-sm text-slate-400">
                Complete operational control over client workspaces, industry assignments, bounded AI agents, managed lead generation, integrations, and audit logs.
              </p>
            </div>

            <div className="flex items-center gap-3">
              {/* Global Client Switcher in Header */}
              {tenants.length > 0 && (
                <div className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs">
                  <Building2 className="h-4 w-4 text-emerald-400" />
                  <span className="text-slate-400 hidden md:inline">Client Context:</span>
                  <select
                    value={selectedTenantId}
                    onChange={(e) => handleSelectClient(e.target.value)}
                    className="bg-transparent font-semibold text-white focus:outline-none cursor-pointer"
                  >
                    {tenants.map((t: any) => (
                      <option key={t.id} value={t.id} className="bg-slate-900 text-white">
                        {t.name} ({t.industry})
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <a
                href="/revenue-intelligence"
                className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-500 shadow-md shadow-emerald-900/30 transition"
              >
                <Sparkles className="h-3.5 w-3.5" />
                <span>Revenue Intelligence &amp; Demo Studio</span>
              </a>

              <button
                onClick={fetchOperationsData}
                className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700 transition"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                <span>Refresh Telemetry</span>
              </button>
            </div>
          </div>

          {actionMessage && (
            <div
              className={`rounded-lg border p-3 text-xs flex items-center justify-between ${
                actionError
                  ? "bg-red-500/10 border-red-500/30 text-red-300"
                  : "bg-emerald-500/10 border-emerald-500/20 text-emerald-300"
              }`}
            >
              <span>{actionMessage}</span>
              <button
                onClick={() => setActionMessage(null)}
                className="text-slate-400 hover:text-white text-xs ml-4"
              >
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
              badge={{
                text: `${ops?.ai_agents?.total_tokens_consumed || 0} Tokens`,
                variant: "neutral",
              }}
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

          {/* Sticky Operational Control Tabs (1..9) */}
          <div className="sticky top-16 z-20 -mx-4 sm:-mx-6 px-4 sm:px-6 py-3 bg-slate-900/95 backdrop-blur flex flex-wrap gap-2 border-b border-slate-800 shadow-sm">
            {[
              { id: "platform", label: "1. Platform & Clients", icon: Layers },
              { id: "agents", label: "2. AI Agent Management", icon: Cpu },
              { id: "leads", label: "3. Lead Gen & Outreach", icon: Megaphone },
              { id: "integrations", label: "4. Integration Management", icon: Link2 },
              { id: "monitoring", label: "5. Monitoring & Audit Logs", icon: Activity },
              { id: "governance", label: "6. Enterprise, Quotas & Skills", icon: Sparkles },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  onClick={() => {
                    setActiveTab(t.id as AdminTab);
                    setSidebarItem(t.id);
                  }}
                  className={`flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-semibold transition ${
                    activeTab === t.id
                      ? "bg-emerald-600 text-white shadow-md shadow-emerald-900/30"
                      : "bg-slate-950 text-slate-400 hover:text-white border border-slate-800"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{t.label}</span>
                </button>
              );
            })}
            <a
              href="/revenue-intelligence"
              className="flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/40 hover:bg-emerald-600 hover:text-white transition"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>7. Revenue Intel, Competitor SWOT &amp; PDF/Video Demo Studio &rarr;</span>
            </a>
            <button
              onClick={() => {
                setActiveTab("prompts");
                setSidebarItem("prompts");
              }}
              className={`flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-semibold transition ${
                activeTab === "prompts"
                  ? "bg-emerald-600 text-white shadow-md shadow-emerald-900/30"
                  : "bg-slate-950 text-slate-400 hover:text-white border border-slate-800"
              }`}
            >
              <ShieldAlert className="h-3.5 w-3.5" />
              <span>8. Prompt Manager</span>
            </button>
            <button
              onClick={() => {
                setActiveTab("voice_os");
                setSidebarItem("voice_os");
              }}
              className={`flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-bold transition ${
                activeTab === "voice_os"
                  ? "bg-emerald-600 text-white shadow-md shadow-emerald-900/30"
                  : "bg-emerald-500/15 text-emerald-300 border border-emerald-500/40 hover:bg-emerald-600 hover:text-white"
              }`}
            >
              <PhoneCall className="h-3.5 w-3.5" />
              <span>9. Voice OS Operations</span>
            </button>
          </div>

          {/* TAB 1: PLATFORM & CLIENTS MANAGEMENT */}
          {activeTab === "platform" && (
            <div className="space-y-6">
              {/* Primary Open-Source Voice OS Operations Console */}
              <div className="rounded-xl border border-emerald-500/40 bg-gradient-to-r from-emerald-950/60 via-slate-950 to-slate-950 p-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[10px] font-bold uppercase text-emerald-300 border border-emerald-500/30">
                      Primary Voice Engine
                    </span>
                    <h2 className="text-base font-bold text-white">Open-Source Voice OS Operations</h2>
                  </div>
                  <p className="text-xs text-slate-400">
                    Manage SignalWire SIP numbers (+12056099466), provision Voice OS tenants, handle live human handoffs, and inspect audit logs.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setVoiceOsSection("overview");
                      setActiveTab("voice_os");
                      setSidebarItem("voice_os");
                    }}
                    className="rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition"
                  >
                    Voice OS Overview
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setVoiceOsSection("tenants");
                      setActiveTab("voice_os");
                      setSidebarItem("voice_os");
                    }}
                    className="rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25 transition"
                  >
                    + Provision Tenant
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setVoiceOsSection("numbers");
                      setActiveTab("voice_os");
                      setSidebarItem("voice_os");
                    }}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 transition"
                  >
                    Manage SIP DIDs
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setVoiceOsSection("handoff");
                      setActiveTab("voice_os");
                      setSidebarItem("voice_os");
                    }}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 transition"
                  >
                    Live Handoff Queue
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setVoiceOsSection("audit");
                      setActiveTab("voice_os");
                      setSidebarItem("voice_os");
                    }}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 transition"
                  >
                    Audit Logs
                  </button>
                </div>
              </div>

              {/* Bank Transfer Payment Approvals Queue */}
              <div className="rounded-xl border border-emerald-500/30 bg-slate-950 p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/20 text-emerald-400">
                      <CircleDollarSign className="h-5 w-5" />
                    </div>
                    <div>
                      <h2 className="text-base font-bold text-white">
                        Bank Transfer Payment Approvals & Service Activation
                      </h2>
                      <p className="text-xs text-slate-400">
                        Verify incoming bank transfers (Faysal Bank) and 1-click activate client managed AI services.
                      </p>
                    </div>
                  </div>
                  <span className="rounded-full bg-emerald-500/20 px-3 py-1 text-xs font-bold text-emerald-300 border border-emerald-500/30">
                    {ops?.pending_payments?.length || 0} Pending Approvals
                  </span>
                </div>

                {!ops?.pending_payments || ops.pending_payments.length === 0 ? (
                  <p className="text-xs text-slate-500 py-3 text-center border border-dashed border-slate-800 rounded-lg">
                    No pending bank transfer notifications awaiting verification. All client payments are up to date.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-800 border border-slate-800 rounded-lg overflow-hidden">
                    {ops.pending_payments.map((p: any) => (
                      <div
                        key={p.id}
                        className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 p-3.5 bg-slate-900/40 text-xs"
                      >
                        <div>
                          <p className="font-bold text-white text-sm">{p.tenant_name}</p>
                          <p className="text-slate-400 text-[11px] font-mono mt-0.5">
                            Reference: <strong className="text-emerald-400">{p.provider_reference}</strong> •{" "}
                            Method: {p.payment_method}
                          </p>
                          {p.created_at && (
                            <p className="text-[10px] text-slate-500 mt-0.5">
                              Submitted: {new Date(p.created_at).toLocaleString()}
                            </p>
                          )}
                        </div>

                        <div className="flex items-center gap-4">
                          <span className="font-mono text-sm font-extrabold text-white">
                            ${p.amount.toFixed(2)} {p.currency}
                          </span>
                          <button
                            onClick={() => handleApprovePayment(p.tenant_id)}
                            className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-500 shadow-md shadow-emerald-600/20 transition"
                          >
                            <CheckCheck className="h-3.5 w-3.5" />
                            <span>Verify & Activate Services</span>
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Registered Clients Table */}
              <div id="admin-tenants-section" className="scroll-mt-36 rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <h2 className="text-base font-bold text-white flex items-center gap-2">
                      <Building2 className="h-4 w-4 text-emerald-400" />
                      Registered Clients & Tenant Workspaces
                    </h2>
                    <p className="text-xs text-slate-400">
                      Click any client to switch management context. Control onboarding approvals, payment activation, industry assignment, and subscription tiers.
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <button
                      onClick={() => setProvisionModalOpen(true)}
                      className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-emerald-500 transition shadow-sm shadow-emerald-900/30"
                    >
                      <span>➕ Add Client Workspace</span>
                    </button>
                    <span className="text-xs font-mono text-slate-400">
                      {tenants.length} Registered Companies
                    </span>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400 uppercase font-semibold">
                        <th className="py-3 px-3">Client / Workspace</th>
                        <th className="py-3 px-3">Industry Assignment</th>
                        <th className="py-3 px-3">Subscription & Spend</th>
                        <th className="py-3 px-3">Integrations Status</th>
                        <th className="py-3 px-3">Account Status</th>
                        <th className="py-3 px-3 text-right">Owner Control</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-900 text-slate-300">
                      {tenants.map((t: any) => {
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
                            className={`transition cursor-pointer ${
                              isSelected
                                ? "bg-emerald-950/20 border-l-2 border-emerald-500"
                                : "hover:bg-slate-900/50"
                            }`}
                            onClick={() => handleSelectClient(t.id)}
                          >
                            {/* 1. Client / Workspace Selector */}
                            <td className="py-3 px-3">
                              <div className="flex items-center gap-2">
                                <div>
                                  <div className="flex items-center gap-1.5">
                                    <p className="font-bold text-white hover:text-emerald-400 transition">
                                      {t.name}
                                    </p>
                                    {isSelected && (
                                      <span className="rounded bg-emerald-500/20 text-emerald-300 text-[9px] px-1.5 py-0.2 font-mono uppercase">
                                        Active Context
                                      </span>
                                    )}
                                  </div>
                                  <p className="text-[10px] font-mono text-slate-500">
                                    /{t.slug} • {t.members_count || 1} seat(s)
                                  </p>
                                </div>
                              </div>
                            </td>

                            {/* 2. Industry Assignment */}
                            <td className="py-3 px-3" onClick={(e) => e.stopPropagation()}>
                              <select
                                value={t.industry}
                                onChange={(e) => handleAssignIndustry(t.id, e.target.value)}
                                className="rounded bg-slate-900 border border-slate-700 px-2.5 py-1 text-xs text-white focus:border-emerald-500 focus:outline-none"
                              >
                                {AVAILABLE_INDUSTRIES.map((ind) => (
                                  <option key={ind} value={ind}>
                                    {ind}
                                  </option>
                                ))}
                              </select>
                            </td>

                            {/* 3. Subscription & Spend */}
                            <td className="py-3 px-3">
                              <div className="space-y-0.5">
                                <div className="flex items-center gap-1.5">
                                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold uppercase text-emerald-300 border border-slate-700">
                                    {planTier}
                                  </span>
                                  <span className="font-mono font-bold text-emerald-400">
                                    ${t.monthly_spend?.toFixed(2) || "0.00"}/mo
                                  </span>
                                </div>
                                <p className="text-[10px] text-slate-400 truncate max-w-[180px]">
                                  {subName}
                                </p>
                              </div>
                            </td>

                            {/* 4. Integrations Status */}
                            <td className="py-3 px-3">
                              {t.integrations_connected > 0 ? (
                                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-2 py-0.5 text-[10px] font-semibold text-emerald-400">
                                  <CheckCircle2 className="h-3 w-3" />
                                  {t.integrations_connected} connected & approved
                                </span>
                              ) : t.integrations_pending > 0 ? (
                                <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/10 border border-amber-500/20 px-2 py-0.5 text-[10px] font-semibold text-amber-300">
                                  <Clock className="h-3 w-3" />
                                  {t.integrations_pending} pending approval
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 rounded-full bg-slate-800 border border-slate-700 px-2 py-0.5 text-[10px] font-medium text-slate-400">
                                  Disconnected / Pending
                                </span>
                              )}
                              {t.integrations_failed > 0 && (
                                <span className="ml-1 text-[10px] text-red-400 font-semibold">
                                  ({t.integrations_failed} failed)
                                </span>
                              )}
                              {t.receptionist?.telnyx_phone_number && (
                                <div className="mt-1">
                                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-2 py-0.5 text-[10px] font-mono text-emerald-300">
                                    <PhoneCall className="h-2.5 w-2.5" />
                                    {t.receptionist.telnyx_phone_number}
                                  </span>
                                </div>
                              )}
                            </td>

                            {/* 5. Account Status */}
                            <td className="py-3 px-3">
                              {t.status === "active" ? (
                                <span className="rounded-full bg-emerald-500/20 text-emerald-400 px-2.5 py-0.5 text-[10px] font-bold uppercase inline-flex items-center gap-1">
                                  <CheckCircle className="h-3 w-3" /> Active
                                </span>
                              ) : t.status === "pending_approval" ? (
                                <span className="rounded-full bg-amber-500/20 text-amber-300 px-2.5 py-0.5 text-[10px] font-bold uppercase inline-flex items-center gap-1">
                                  <Clock className="h-3 w-3" /> Pending Approval / Unpaid
                                </span>
                              ) : (
                                <span className="rounded-full bg-red-500/20 text-red-400 px-2.5 py-0.5 text-[10px] font-bold uppercase inline-flex items-center gap-1">
                                  <Ban className="h-3 w-3" /> Suspended
                                </span>
                              )}
                            </td>

                            {/* 6. Owner Control Actions */}
                            <td className="py-3 px-3 text-right" onClick={(e) => e.stopPropagation()}>
                              <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                                {t.status === "active" &&
                                  (activeSubs.some((s: any) =>
                                    [
                                      "lead-crm-qualification",
                                      "ai-marketing-growth",
                                      "whatsapp-business-concierge",
                                    ].includes(String(s.service_slug || "").toLowerCase()) ||
                                    String(s.service_name || "").toLowerCase().includes("lead")
                                  ) ||
                                    hasActiveSub) && (
                                    <button
                                      onClick={() => {
                                        setSelectedTenantId(t.id);
                                        setSelectedTenantForLeadGen(t.id);
                                        if (t.industry) setLeadGenIndustry(t.industry);
                                        setActiveTab("leads");
                                      }}
                                      className="inline-flex items-center gap-1 rounded bg-indigo-600/20 text-indigo-300 border border-indigo-500/30 px-2.5 py-1 text-xs font-semibold hover:bg-indigo-600/30 transition"
                                      title="Generate and AI-score leads for this client"
                                    >
                                      <Sparkles className="h-3 w-3" />
                                      <span>Find &amp; Score Leads</span>
                                    </button>
                                  )}
                                {t.status === "active" &&
                                  (activeSubs.some(
                                    (s: any) =>
                                      String(s.service_slug || "").toLowerCase() ===
                                        "office-receptionist" ||
                                      String(s.service_name || "")
                                        .toLowerCase()
                                        .includes("receptionist")
                                  ) ||
                                    Boolean(t.receptionist)) && (
                                    <button
                                      onClick={() => handleAdminProvisionVoice(t.id, t.name)}
                                      disabled={provisioningVoiceTenantId === t.id}
                                      className="inline-flex items-center gap-1 rounded bg-emerald-600/20 text-emerald-300 border border-emerald-500/30 px-2.5 py-1 text-xs font-semibold hover:bg-emerald-600/30 disabled:opacity-50 transition"
                                      title="Provision or re-sync Telnyx AI number & Retell AI Voice Receptionist"
                                    >
                                      <PhoneCall className="h-3 w-3" />
                                      <span>
                                        {provisioningVoiceTenantId === t.id
                                          ? "Provisioning..."
                                          : "Sync Voice AI"}
                                      </span>
                                    </button>
                                  )}
                                <button
                                  onClick={() => {
                                    setSelectedTenantId(t.id);
                                    setActiveTab("governance");
                                    setSidebarItem("governance");
                                  }}
                                  className="inline-flex items-center gap-1 rounded bg-purple-600/20 text-purple-300 border border-purple-500/30 px-2.5 py-1 text-xs font-semibold hover:bg-purple-600/30 transition"
                                  title="Toggle 7 services per tenant, manage 80%/100% tier quotas, and run Enterprise audits"
                                >
                                  <Layers className="h-3 w-3" />
                                  <span>Modules &amp; Quota</span>
                                </button>
                                {t.status === "pending_approval" ? (
                                  <button
                                    onClick={() => handleUpdateTenantStatus(t.id, "active")}
                                    className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-500 transition shadow-sm"
                                    title="Confirm payment receipt and activate all automated services"
                                  >
                                    <CheckCircle className="h-3 w-3" />
                                    <span>Confirm Payment & Activate</span>
                                  </button>
                                ) : t.status === "active" ? (
                                  <button
                                    onClick={() => handleUpdateTenantStatus(t.id, "suspended")}
                                    className="inline-flex items-center gap-1 rounded bg-red-500/10 text-red-400 border border-red-500/20 px-2.5 py-1 text-xs font-semibold hover:bg-red-500/20 transition"
                                  >
                                    <Ban className="h-3 w-3" />
                                    <span>Suspend</span>
                                  </button>
                                ) : (
                                  <button
                                    onClick={() => handleUpdateTenantStatus(t.id, "active")}
                                    className="inline-flex items-center gap-1 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 px-2.5 py-1 text-xs font-semibold hover:bg-emerald-500/20 transition"
                                  >
                                    <CheckCircle className="h-3 w-3" />
                                    <span>Reactivate</span>
                                  </button>
                                )}
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Arranged Service Catalog, Pricing Control & Live Services Performance Overview */}
              <div id="admin-services-section" className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-5">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-800 pb-4">
                  <div>
                    <h2 className="text-base font-bold text-white flex items-center gap-2">
                      <Layers className="h-4 w-4 text-emerald-400" />
                      Arranged Service Catalog (7 Core Tiers) &amp; Live Services Performance
                    </h2>
                    <p className="text-xs text-slate-400">
                      Canonical services ordered #1–#7 with real subscriber counts, monthly MRR, live platform activity, and API key readiness.
                    </p>
                  </div>
                  {ops?.services_performance && (
                    <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                      <span className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-emerald-300">
                        Services Ready: {ops.services_performance.ready_services}/{ops.services_performance.total_services}
                      </span>
                      <span className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-slate-200">
                        Active Subs: {ops.services_performance.total_active_subscriptions}
                      </span>
                      <span className="rounded-lg border border-emerald-500/30 bg-slate-900 px-2.5 py-1 text-emerald-400 font-bold">
                        MRR: ${Number(ops.services_performance.total_service_mrr || 0).toFixed(2)}/mo
                      </span>
                      <span className="rounded-lg border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-1 text-indigo-300">
                        Master Keys: {ops.services_performance.keys_configured_count}/{ops.services_performance.keys_total_count}
                      </span>
                    </div>
                  )}
                </div>

                {/* Live Services Performance Overview Table */}
                <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 bg-slate-900 text-[11px] uppercase tracking-wider text-slate-400">
                        <th className="py-2.5 px-3"># / Service Tier</th>
                        <th className="py-2.5 px-3">Category &amp; Provider Stack</th>
                        <th className="py-2.5 px-3 text-right">Active Subs</th>
                        <th className="py-2.5 px-3 text-right">Monthly MRR</th>
                        <th className="py-2.5 px-3">Live Performance / Activity</th>
                        <th className="py-2.5 px-3 text-right">Readiness</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/80">
                      {(ops?.services || []).map((srv: any, idx: number) => (
                        <tr key={`perf-${srv.id}`} className="hover:bg-slate-900/80 transition">
                          <td className="py-2.5 px-3">
                            <div className="flex items-center gap-2">
                              <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-emerald-500/15 border border-emerald-500/30 text-[10px] font-bold text-emerald-300">
                                {srv.tier_number && srv.tier_number < 99 ? srv.tier_number : idx + 1}
                              </span>
                              <div>
                                <p className="font-bold text-white">{srv.name}</p>
                                <p className="text-[10px] font-mono text-slate-500">{srv.slug}</p>
                              </div>
                            </div>
                          </td>
                          <td className="py-2.5 px-3">
                            <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase font-semibold text-slate-300">
                              {srv.category}
                            </span>
                            <p className="text-[10px] text-slate-400 mt-0.5">
                              {srv.provider_stack || "Managed AI Service"}
                            </p>
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono font-bold text-white">
                            {srv.active_subscribers ?? 0}
                            <span className="text-[10px] font-normal text-slate-500">
                              {" "}
                              / {srv.total_subscriptions ?? 0}
                            </span>
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono font-bold text-emerald-400">
                            ${Number(srv.monthly_mrr || 0).toFixed(2)}
                          </td>
                          <td className="py-2.5 px-3 text-slate-300">
                            {srv.activity_label || "Operational"}
                          </td>
                          <td className="py-2.5 px-3 text-right">
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                                srv.readiness_status === "ready"
                                  ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                                  : "bg-amber-500/20 text-amber-300 border border-amber-500/30"
                              }`}
                              title={srv.readiness_note || ""}
                            >
                              {srv.readiness_status === "ready" ? "Ready" : "Check Keys"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* Arranged Service Catalog Cards (#1 to #7) */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {(ops?.services || []).map((srv: any, idx: number) => {
                    const schema = srv.configuration_schema || {};
                    const packages = schema.packages || [];
                    const tierNum = srv.tier_number && srv.tier_number < 99 ? srv.tier_number : idx + 1;
                    return (
                      <div
                        key={srv.id}
                        className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-2.5"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-xs font-bold text-emerald-300">
                              #{tierNum}
                            </span>
                            <div>
                              <span className="text-sm font-bold text-white block">{srv.name}</span>
                              <span className="text-[10px] uppercase tracking-wider text-slate-400">
                                {srv.category} • {srv.readiness_note || "Live"}
                              </span>
                            </div>
                          </div>
                          <button
                            onClick={() => handleToggleServiceActive(srv.id, srv.active)}
                            className={`rounded px-2.5 py-0.5 text-[10px] font-bold uppercase shrink-0 ${
                              srv.active
                                ? "bg-emerald-500/20 text-emerald-300"
                                : "bg-slate-800 text-slate-400"
                            }`}
                          >
                            {srv.active ? "Active" : "Disabled"}
                          </button>
                        </div>
                        <p className="text-xs text-slate-400">{srv.description}</p>
                        <div className="flex flex-wrap gap-1.5 text-[10px]">
                          {(schema.industries || []).map((ind: string) => (
                            <span
                              key={ind}
                              className="rounded bg-slate-800 px-2 py-0.5 text-emerald-300"
                            >
                              {ind}
                            </span>
                          ))}
                        </div>
                        {packages.length > 0 && (
                          <div className="flex flex-wrap gap-2 pt-1 text-[11px] font-mono text-slate-300">
                            {packages.map((p: any) => (
                              <span
                                key={p.plan_name}
                                className="rounded bg-slate-950 px-2 py-1 border border-slate-800"
                              >
                                {p.display_name || p.plan_name}: ${p.price}/mo
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: AI AGENT MANAGEMENT & PENDING APPROVALS */}
          {activeTab === "agents" && (
            <div className="space-y-6">
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-800 pb-4">
                  <div>
                    <h2 className="text-base font-bold text-white flex items-center gap-2">
                      <Cpu className="h-4 w-4 text-emerald-400" />
                      Client-Specific AI Agents, Model Selection & Execution Permissions
                    </h2>
                    <p className="text-xs text-slate-400">
                      Dynamically displays the active AI agents and model configurations tailored specifically to the selected client workspace ({selectedTenant?.name || "None"}).
                    </p>
                  </div>

                  {/* Client Context Switcher inside Tab 2 */}
                  <div className="flex items-center gap-2 bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs">
                    <span className="text-slate-400">Client:</span>
                    <select
                      value={selectedTenantId}
                      onChange={(e) => handleSelectClient(e.target.value)}
                      className="bg-transparent font-bold text-emerald-400 focus:outline-none"
                    >
                      {tenants.map((t: any) => (
                        <option key={t.id} value={t.id} className="bg-slate-900 text-white">
                          {t.name} ({t.industry})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="rounded-lg bg-slate-900/50 border border-slate-800 p-3 text-xs flex flex-wrap items-center justify-between gap-4 text-slate-300">
                  <div className="flex flex-wrap items-center gap-4">
                    <span>
                      Industry Package:{" "}
                      <strong className="text-white font-mono">{activeIndustry}</strong>
                    </span>
                    <span>
                      Subscribed Tier:{" "}
                      <strong className="text-emerald-400 font-mono uppercase">
                        {selectedTenant?.selected_package_tier || "Growth Autonomous Suite"}
                      </strong>
                    </span>
                    <span>
                      Daily Token Budget:{" "}
                      <strong className="text-white font-mono">
                        {dailyTokenBudget.toLocaleString()} tokens
                      </strong>
                    </span>
                    <span>
                      Status:{" "}
                      <strong
                        className={
                          selectedTenant?.status === "active" ? "text-emerald-400" : "text-amber-400"
                        }
                      >
                        {selectedTenant?.status?.toUpperCase()}
                      </strong>
                    </span>
                  </div>

                  <div className="flex items-center gap-2">
                    {selectedTenant?.id && (
                      <button
                        type="button"
                        disabled={resettingCircuit}
                        onClick={() => handleResetCircuit(selectedTenant.id)}
                        className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-semibold text-amber-300 hover:bg-amber-500/20 disabled:opacity-50 transition"
                      >
                        {resettingCircuit ? "Resetting..." : "Reset Circuit Breaker"}
                      </button>
                    )}
                    <a
                      href="/agents"
                      className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/20 transition flex items-center gap-1"
                    >
                      <span>Open Agent Orchestrator</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>

                {/* Dynamic Agents Grid */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {clientAgents.map((ag: any) => {
                    const isReasoning = ag.tier === "reasoning";
                    const modelName = isReasoning ? defaultReasoningModel : defaultFastModel;

                    return (
                      <div
                        key={ag.id}
                        className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-2.5"
                      >
                        <div className="flex items-center justify-between">
                          <div>
                            <span className="font-mono text-sm font-bold text-white">{ag.name}</span>
                            <span className="ml-2 rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-emerald-400 border border-slate-700">
                              {ag.tier || "fast"} tier ({modelName})
                            </span>
                          </div>
                          <button
                            onClick={() => handleToggleAgentActive(ag.name, ag.active)}
                            className={`rounded px-2.5 py-1 text-[10px] font-bold uppercase transition ${
                              ag.active
                                ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                                : "bg-red-500/20 text-red-300 border border-red-500/30"
                            }`}
                          >
                            {ag.active ? "Operational" : "Paused"}
                          </button>
                        </div>
                        <p className="text-xs text-slate-400">{ag.description}</p>
                        <div className="flex flex-wrap gap-1 pt-1">
                          {(ag.allowed_tools || []).map((tool: string) => (
                            <span
                              key={tool}
                              className="rounded bg-slate-950 px-2 py-0.5 text-[10px] font-mono text-slate-400 border border-slate-800"
                            >
                              {tool}
                            </span>
                          ))}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Global Platform AI & Governance Settings (PATCH /api/v1/admin/settings) */}
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-800 pb-3">
                  <div>
                    <h2 className="text-base font-bold text-white flex items-center gap-2">
                      <ShieldAlert className="h-4 w-4 text-emerald-400" />
                      Platform AI Routing &amp; Governance Settings
                    </h2>
                    <p className="text-xs text-slate-400">
                      Configure runtime default models, tenant daily token budgets, agent rate limits, and mandatory approval gates.
                    </p>
                  </div>
                  <span className="text-[11px] font-mono text-slate-400">
                    Mode: {ops?.platform_settings?.managed_service_mode || "done_for_you"}
                  </span>
                </div>

                <form onSubmit={handleSavePlatformSettings} className="space-y-4">
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                        Default Fast Model
                      </label>
                      <input
                        type="text"
                        value={platformSettingsForm.default_fast_model}
                        onChange={(e) =>
                          setPlatformSettingsForm((prev) => ({
                            ...prev,
                            default_fast_model: e.target.value,
                          }))
                        }
                        className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                        Default Reasoning Model
                      </label>
                      <input
                        type="text"
                        value={platformSettingsForm.default_reasoning_model}
                        onChange={(e) =>
                          setPlatformSettingsForm((prev) => ({
                            ...prev,
                            default_reasoning_model: e.target.value,
                          }))
                        }
                        className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                        Daily Tenant Token Budget
                      </label>
                      <input
                        type="number"
                        min={1000}
                        step={1000}
                        value={platformSettingsForm.default_tenant_daily_token_budget}
                        onChange={(e) =>
                          setPlatformSettingsForm((prev) => ({
                            ...prev,
                            default_tenant_daily_token_budget: Number(e.target.value) || 0,
                          }))
                        }
                        className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                        Agent Rate Limit (RPM)
                      </label>
                      <input
                        type="number"
                        min={1}
                        value={platformSettingsForm.rate_limit_agent_rpm}
                        onChange={(e) =>
                          setPlatformSettingsForm((prev) => ({
                            ...prev,
                            rate_limit_agent_rpm: Number(e.target.value) || 1,
                          }))
                        }
                        className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-4 pt-1">
                    <div className="flex flex-wrap items-center gap-6 text-xs text-slate-300">
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={platformSettingsForm.mandatory_approval_for_campaigns}
                          onChange={(e) =>
                            setPlatformSettingsForm((prev) => ({
                              ...prev,
                              mandatory_approval_for_campaigns: e.target.checked,
                            }))
                          }
                          className="h-4 w-4 rounded border-slate-700 bg-slate-900 text-emerald-500"
                        />
                        <span>Mandatory Approval for Campaigns</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={platformSettingsForm.mandatory_approval_for_bulk_outreach}
                          onChange={(e) =>
                            setPlatformSettingsForm((prev) => ({
                              ...prev,
                              mandatory_approval_for_bulk_outreach: e.target.checked,
                            }))
                          }
                          className="h-4 w-4 rounded border-slate-700 bg-slate-900 text-emerald-500"
                        />
                        <span>Mandatory Approval for Bulk Outreach</span>
                      </label>
                    </div>

                    <button
                      type="submit"
                      disabled={savingSettings}
                      className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 transition"
                    >
                      {savingSettings ? "Saving Settings..." : "Save Platform Settings"}
                    </button>
                  </div>
                </form>
              </div>

              {/* Failed Tasks & Dead-Letter Queue */}
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold text-white flex items-center gap-2">
                    <AlertTriangle className="h-4 w-4 text-amber-400" />
                    Failed Tasks &amp; Dead-Letter Queue ({failedTasks.length} Failed / {dlqEntries.length} DLQ)
                  </h2>
                </div>
                {failedTasks.length === 0 && dlqEntries.length === 0 ? (
                  <p className="text-xs text-slate-500 italic">
                    No failed agent tasks or dead-letter queue entries.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                    <div className="space-y-2">
                      <h3 className="text-[11px] font-semibold uppercase text-slate-400">
                        Failed Tasks ({failedTasks.length})
                      </h3>
                      {failedTasks.length === 0 ? (
                        <p className="text-slate-500 italic">None</p>
                      ) : (
                        failedTasks.map((ft: any) => (
                          <div
                            key={ft.id}
                            className="rounded-lg border border-red-900/50 bg-slate-900 p-3 flex items-center justify-between"
                          >
                            <div>
                              <span className="font-mono font-bold text-red-300">
                                {ft.task_type}
                              </span>
                              <p className="text-[10px] font-mono text-slate-500">
                                Tenant: {ft.tenant_id}
                              </p>
                            </div>
                            <span className="rounded bg-red-500/20 px-2 py-0.5 text-[10px] font-bold text-red-300">
                              {ft.attempts} attempt(s)
                            </span>
                          </div>
                        ))
                      )}
                    </div>
                    <div className="space-y-2">
                      <h3 className="text-[11px] font-semibold uppercase text-slate-400">
                        Dead-Letter Queue ({dlqEntries.length})
                      </h3>
                      {dlqEntries.length === 0 ? (
                        <p className="text-slate-500 italic">None</p>
                      ) : (
                        dlqEntries.map((entry: any, idx: number) => (
                          <div
                            key={entry.task_id || idx}
                            className="rounded-lg border border-amber-900/50 bg-slate-900 p-3 space-y-1"
                          >
                            <div className="font-mono font-bold text-amber-300">
                              {entry.task_type || entry.task_id || `DLQ #${idx + 1}`}
                            </div>
                            <p className="text-[11px] text-slate-400 break-all">
                              {entry.error || JSON.stringify(entry)}
                            </p>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </div>

              {/* Pending Human Approvals Gate */}
              <div id="admin-approvals-section" className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div className="flex items-center gap-2">
                  <CheckCheck className="h-5 w-5 text-amber-400" />
                  <h2 className="text-base font-bold text-white">
                    Human-in-the-Loop Approval Gate ({ops?.approvals?.length || 0})
                  </h2>
                </div>
                <div className="space-y-2">
                  {(ops?.approvals || []).length === 0 ? (
                    <p className="text-xs text-slate-500 italic py-2">
                      No pending human approval requests across client workspaces.
                    </p>
                  ) : (
                    (ops?.approvals || []).map((ap: any) => (
                      <div
                        key={ap.id}
                        className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900 p-4 text-xs"
                      >
                        <div>
                          <span className="font-bold text-white uppercase">{ap.action_type}</span>
                          <span className="ml-2 text-slate-400">by {ap.requested_by}</span>
                          <p className="text-[11px] font-mono text-slate-400 mt-1">
                            {JSON.stringify(ap.proposed_action)}
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          {ap.status === "pending" ? (
                            <>
                              <button
                                onClick={() => handleReviewApproval(ap.id, "approved")}
                                className="rounded bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-500"
                              >
                                Approve
                              </button>
                              <button
                                onClick={() => handleReviewApproval(ap.id, "rejected")}
                                className="rounded bg-red-600 px-3 py-1.5 font-semibold text-white hover:bg-red-500"
                              >
                                Reject
                              </button>
                            </>
                          ) : (
                            <span className="rounded bg-slate-800 px-2.5 py-1 uppercase font-bold text-slate-300">
                              {ap.status}
                            </span>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}

          {/* TAB 3: LEAD GENERATION & OUTREACH */}
          {activeTab === "leads" && (
            <div className="space-y-6">
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div>
                  <h2 className="text-base font-bold text-white flex items-center gap-2">
                    <Megaphone className="h-4 w-4 text-emerald-400" />
                    Managed Lead Generation (Google Maps / Places)
                  </h2>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Select a client to auto-sync their assigned industry. Enter any city/region worldwide in the Admin-Only Target Location field to trigger real-time Google Maps lead harvesting.
                  </p>
                </div>

                <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/20 p-3 text-xs text-emerald-300 flex items-center gap-2">
                  <MapPin className="h-4 w-4 shrink-0" />
                  <span>
                    <strong>Admin-Only Location Control:</strong> Target location is controlled exclusively here by the Super Admin based on client onboarding intake. Client dashboards have this setting hidden to keep client UI simple.
                  </span>
                </div>

                <form
                  onSubmit={handleTriggerLeadGen}
                  className="grid grid-cols-1 md:grid-cols-4 gap-3 pt-2"
                >
                  {/* 1. Client Workspace Dropdown */}
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Target Client Workspace
                    </label>
                    <select
                      value={
                        selectedTenantForLeadGen && selectedTenantForLeadGen !== "all"
                          ? selectedTenantForLeadGen
                          : selectedTenantId
                      }
                      onChange={(e) => {
                        setSelectedTenantForLeadGen(e.target.value);
                        setSelectedTenantId(e.target.value);
                        const t = tenants.find((x: any) => x.id === e.target.value);
                        if (t?.industry) {
                          setLeadGenIndustry(t.industry);
                        }
                      }}
                      className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
                    >
                      {tenants.map((t: any) => (
                        <option key={t.id} value={t.id}>
                          {t.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  {/* 2. Synced Industry Display/Selector */}
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Assigned Industry (Synced)
                    </label>
                    <select
                      value={leadGenIndustry}
                      onChange={(e) => setLeadGenIndustry(e.target.value)}
                      className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
                    >
                      {AVAILABLE_INDUSTRIES.map((ind) => (
                        <option key={ind} value={ind}>
                          {ind}
                        </option>
                      ))}
                    </select>
                  </div>

                  {/* 3. Global Target Location Input (Admin-Only) */}
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Target Location (Worldwide City / Region)
                    </label>
                    <input
                      type="text"
                      value={leadGenLocation}
                      onChange={(e) => setLeadGenLocation(e.target.value)}
                      placeholder="e.g. Dubai, Riyadh, London, Toronto"
                      className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                      required
                    />
                  </div>

                  {/* 4. Trigger Execution */}
                  <div className="flex items-end">
                    <button
                      type="submit"
                      className="w-full rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition shadow-md shadow-emerald-900/30 flex items-center justify-center gap-1.5"
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      <span>Generate & Qualify Leads</span>
                    </button>
                  </div>
                </form>
              </div>

              {/* Lead Qualification & Outreach Table */}
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                  <h2 className="text-base font-bold text-white">
                    Tenant-Wide Lead Qualification & Outreach Activity
                  </h2>
                  <div className="flex items-center gap-3">
                    <select
                      value={selectedTenantForLeadGen || "all"}
                      onChange={(e) => setSelectedTenantForLeadGen(e.target.value)}
                      className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-xs text-white focus:border-emerald-500 focus:outline-none"
                    >
                      <option value="all">All Tenants</option>
                      {tenants.map((t: any) => (
                        <option key={t.id} value={t.id}>
                          {t.name}
                        </option>
                      ))}
                    </select>
                    <span className="text-xs text-slate-400 font-mono">
                      {filteredLeads.length} Lead(s) Shown
                    </span>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400 uppercase font-semibold">
                        <th className="py-2.5 px-3">Lead Name</th>
                        <th className="py-2.5 px-3">Client</th>
                        <th className="py-2.5 px-3">Contact</th>
                        <th className="py-2.5 px-3">Location & Industry</th>
                        <th className="py-2.5 px-3">Source</th>
                        <th className="py-2.5 px-3">Score</th>
                        <th className="py-2.5 px-3">Status</th>
                        <th className="py-2.5 px-3 text-right">Admin AI Scoring</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-900 text-slate-300">
                      {filteredLeads.length === 0 ? (
                        <tr>
                          <td colSpan={8} className="py-6 text-center text-slate-500 italic">
                            No leads captured for this selection. Run Live Maps lead generation above.
                          </td>
                        </tr>
                      ) : (
                        filteredLeads.map((l: any) => {
                          const meta = l.metadata || {};
                          const leadTenant = tenants.find((t: any) => t.id === l.tenant_id);
                          return (
                            <tr key={l.id} className="hover:bg-slate-900/50">
                              <td className="py-2.5 px-3 font-semibold text-white">{l.name}</td>
                              <td className="py-2.5 px-3 text-slate-400">
                                {leadTenant?.name || l.tenant_id}
                              </td>
                              <td className="py-2.5 px-3 text-slate-400">
                                {l.email || l.phone || "N/A"}
                              </td>
                              <td className="py-2.5 px-3 text-slate-400">
                                <span>{meta.location || "Global"}</span>
                                <span className="text-[10px] text-slate-500 block">
                                  {meta.industry || "General"}
                                </span>
                              </td>
                              <td className="py-2.5 px-3 font-mono uppercase text-[10px] text-emerald-400">
                                {l.source}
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
                                  onClick={() => handleAdminQualifyLead(l.tenant_id, l.id, l.name)}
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

              {/* Client Ad Campaigns & Genuine Meta/Google Ads Results Tracker */}
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div>
                  <h2 className="text-base font-bold text-white">
                    Client Ad Campaigns &amp; Real Ad Results Tracker
                  </h2>
                  <p className="text-xs text-slate-400 mt-0.5">
                    After launching an approved campaign in Meta Ads Manager or Google Ads, log the real Impressions, Clicks, Ad Spend, and Revenue here so clients see 100% genuine ROI on their dashboard (never fabricated numbers).
                  </p>
                </div>

                {editingCampaign && (
                  <form
                    onSubmit={handleSaveCampaignMetrics}
                    className="rounded-xl border border-emerald-500/40 bg-emerald-950/20 p-4 space-y-3"
                  >
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-bold text-emerald-300">
                        Updating Real Ad Results: {editingCampaign.name} ({editingCampaign.platform})
                      </p>
                      <button
                        type="button"
                        onClick={() => setEditingCampaign(null)}
                        className="text-xs text-slate-400 hover:text-white"
                      >
                        Cancel
                      </button>
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-2.5">
                      <div>
                        <label className="block text-[10px] text-slate-400 mb-1">Impressions</label>
                        <input
                          type="number"
                          min="0"
                          value={campaignMetricsForm.impressions}
                          onChange={(e) =>
                            setCampaignMetricsForm({ ...campaignMetricsForm, impressions: e.target.value })
                          }
                          className="w-full rounded bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="block text-[10px] text-slate-400 mb-1">Clicks</label>
                        <input
                          type="number"
                          min="0"
                          value={campaignMetricsForm.clicks}
                          onChange={(e) =>
                            setCampaignMetricsForm({ ...campaignMetricsForm, clicks: e.target.value })
                          }
                          className="w-full rounded bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="block text-[10px] text-slate-400 mb-1">Leads</label>
                        <input
                          type="number"
                          min="0"
                          value={campaignMetricsForm.leads}
                          onChange={(e) =>
                            setCampaignMetricsForm({ ...campaignMetricsForm, leads: e.target.value })
                          }
                          className="w-full rounded bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="block text-[10px] text-slate-400 mb-1">Conversions</label>
                        <input
                          type="number"
                          min="0"
                          value={campaignMetricsForm.conversions}
                          onChange={(e) =>
                            setCampaignMetricsForm({ ...campaignMetricsForm, conversions: e.target.value })
                          }
                          className="w-full rounded bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="block text-[10px] text-slate-400 mb-1">Real Spend ($)</label>
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={campaignMetricsForm.spend}
                          onChange={(e) =>
                            setCampaignMetricsForm({ ...campaignMetricsForm, spend: e.target.value })
                          }
                          className="w-full rounded bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="block text-[10px] text-slate-400 mb-1">Revenue ($)</label>
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={campaignMetricsForm.revenue}
                          onChange={(e) =>
                            setCampaignMetricsForm({ ...campaignMetricsForm, revenue: e.target.value })
                          }
                          className="w-full rounded bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                    </div>
                    <div className="flex justify-end">
                      <button
                        type="submit"
                        disabled={savingMetrics}
                        className="rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 px-4 py-1.5 text-xs font-semibold text-white transition"
                      >
                        {savingMetrics ? "Saving..." : "Save Real Ad Results"}
                      </button>
                    </div>
                  </form>
                )}

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400 uppercase font-semibold">
                        <th className="py-2.5 px-3">Campaign</th>
                        <th className="py-2.5 px-3">Client</th>
                        <th className="py-2.5 px-3">Platform</th>
                        <th className="py-2.5 px-3">Planned Budget</th>
                        <th className="py-2.5 px-3">Status</th>
                        <th className="py-2.5 px-3 text-right">Real Results</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-900 text-slate-300">
                      {((ops?.lead_gen?.campaigns || []) as any[])
                        .filter(
                          (c: any) =>
                            !selectedTenantForLeadGen ||
                            selectedTenantForLeadGen === "all" ||
                            c.tenant_id === selectedTenantForLeadGen
                        )
                        .map((c: any) => {
                          const campTenant = tenants.find((t: any) => t.id === c.tenant_id);
                          return (
                            <tr key={c.id} className="hover:bg-slate-900/50">
                              <td className="py-2.5 px-3 font-semibold text-white">{c.name}</td>
                              <td className="py-2.5 px-3 text-slate-400">
                                {campTenant?.name || c.tenant_id}
                              </td>
                              <td className="py-2.5 px-3 font-mono uppercase text-[10px] text-indigo-300">
                                {c.platform}
                              </td>
                              <td className="py-2.5 px-3 font-mono text-emerald-400">
                                ${Number(c.budget || 0).toLocaleString()}
                              </td>
                              <td className="py-2.5 px-3">
                                <span
                                  className={`rounded px-2 py-0.5 text-[10px] uppercase font-bold ${
                                    c.status === "active"
                                      ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                                      : "bg-amber-950 text-amber-300 border border-amber-800"
                                  }`}
                                >
                                  {c.status}
                                </span>
                              </td>
                              <td className="py-2.5 px-3 text-right">
                                <button
                                  type="button"
                                  onClick={() => {
                                    setEditingCampaign(c);
                                    setCampaignMetricsForm({
                                      impressions: "0",
                                      clicks: "0",
                                      leads: "0",
                                      conversions: "0",
                                      spend: "0",
                                      revenue: "0",
                                    });
                                  }}
                                  className="inline-flex items-center gap-1 rounded bg-indigo-600/20 text-indigo-300 border border-indigo-500/30 px-2.5 py-1 text-[11px] font-semibold hover:bg-indigo-600/30 transition"
                                >
                                  <span>Update Real Ad Results</span>
                                </button>
                              </td>
                            </tr>
                          );
                        })}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* TAB 4: INTEGRATION MANAGEMENT & MASTER VOICE AI SETTINGS */}
          {activeTab === "integrations" && (
            <div className="space-y-6">
              {/* Complete Platform Master Keys & Credentials Readiness Grid */}
              {(ops?.platform_keys_status || []).length > 0 && (
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-800 pb-3">
                    <div>
                      <h2 className="text-base font-bold text-white flex items-center gap-2">
                        <KeyRound className="h-4 w-4 text-emerald-400" />
                        All Platform Master API Keys &amp; Environment Readiness
                      </h2>
                      <p className="text-xs text-slate-400">
                        Live verification of every required server credential powering all 7 services (masked status only — zero plaintext secrets exposed).
                      </p>
                    </div>
                    <span className="rounded-full bg-emerald-500/15 border border-emerald-500/30 px-3 py-1 text-[11px] font-bold text-emerald-300">
                      {ops?.services_performance?.keys_configured_count ?? 0} /{" "}
                      {ops?.services_performance?.keys_total_count ?? 0} Master Keys Ready
                    </span>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                    {(ops?.platform_keys_status || []).map((k: any) => (
                      <div
                        key={k.key}
                        className={`rounded-xl border p-3.5 space-y-1.5 ${
                          k.configured
                            ? "border-emerald-500/25 bg-slate-900"
                            : "border-amber-500/30 bg-amber-950/10"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-white text-[12px]">{k.label}</span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[9px] font-bold uppercase shrink-0 ${
                              k.configured
                                ? "bg-emerald-500/20 text-emerald-300"
                                : "bg-amber-500/20 text-amber-300"
                            }`}
                          >
                            {k.configured ? "Configured" : "Pending"}
                          </span>
                        </div>
                        <p className="text-[11px] font-mono text-slate-400 truncate">{k.detail}</p>
                        <p className="text-[10px] text-slate-500">
                          Powers: {(k.services || []).join(", ")}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Legacy / Fallback Receptionist Settings (Retell AI + Telnyx TeXML — Disabled by Default) */}
              <details
                id="admin-voice-settings-section"
                className="rounded-xl border border-slate-800 bg-slate-950/70 p-5 space-y-5"
              >
                <summary className="cursor-pointer list-none flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-bold text-slate-300 flex items-center gap-2">
                      <PhoneCall className="h-4 w-4 text-slate-400" />
                      Legacy / Fallback Receptionist (Retell AI + Telnyx TeXML + Cal.com)
                    </h2>
                    <p className="text-xs text-slate-500">
                      Disabled by default (`LEGACY_RECEPTIONIST_ENABLED=false`). Expand only for emergency fallback.
                    </p>
                  </div>
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-800 border border-slate-700 px-3 py-1 text-[11px] font-semibold text-slate-300">
                    <KeyRound className="h-3.5 w-3.5" />
                    Legacy Fallback (Click to Expand)
                  </span>
                </summary>
                <div className="pt-4 border-t border-slate-800 space-y-5">

                {/* Live Masked Status Cards */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                  <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-white">Retell AI</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          voiceCredsStatus?.retell?.configured
                            ? "bg-emerald-500/20 text-emerald-300"
                            : "bg-amber-500/20 text-amber-300"
                        }`}
                      >
                        {voiceCredsStatus?.retell?.configured ? "Configured" : "Not Set"}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-400 font-mono">
                      Key: {voiceCredsStatus?.retell?.api_key_masked || "—"}
                    </p>
                    <p className="text-[10px] text-slate-500">
                      Source: {voiceCredsStatus?.retell?.source || "unconfigured"} • Webhook Secret:{" "}
                      {voiceCredsStatus?.retell?.webhook_secret_configured ? "Active" : "Optional"}
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-white">Telnyx Voice</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          voiceCredsStatus?.telnyx?.configured
                            ? "bg-emerald-500/20 text-emerald-300"
                            : "bg-amber-500/20 text-amber-300"
                        }`}
                      >
                        {voiceCredsStatus?.telnyx?.configured ? "Configured" : "Not Set"}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-400 font-mono">
                      Key: {voiceCredsStatus?.telnyx?.api_key_masked || "—"}
                    </p>
                    <p className="text-[10px] text-slate-500">
                      Source: {voiceCredsStatus?.telnyx?.source || "unconfigured"} • Pool:{" "}
                      {voiceCredsStatus?.telnyx?.default_number || "Auto-buy (" + (voiceCredsStatus?.telnyx?.default_country || "US") + ")"}
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-white">Cal.com Master</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          voiceCredsStatus?.calcom?.configured
                            ? "bg-emerald-500/20 text-emerald-300"
                            : "bg-slate-800 text-slate-400"
                        }`}
                      >
                        {voiceCredsStatus?.calcom?.configured ? "Configured" : "Per-Client / Optional"}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-400 font-mono">
                      Key: {voiceCredsStatus?.calcom?.api_key_masked || "—"}
                    </p>
                    <p className="text-[10px] text-slate-500">
                      Source: {voiceCredsStatus?.calcom?.source || "unconfigured"}
                    </p>
                  </div>
                </div>

                <form onSubmit={handleSaveVoiceCredentials} className="space-y-4 text-xs">
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        Retell AI API Key (RETELL_API_KEY)
                      </label>
                      <input
                        type="password"
                        value={voiceCredsForm.retell_api_key}
                        onChange={(e) =>
                          setVoiceCredsForm((prev) => ({
                            ...prev,
                            retell_api_key: e.target.value,
                          }))
                        }
                        placeholder="key_... (leave blank to keep existing)"
                        className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs font-mono text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        Retell Webhook Secret (optional)
                      </label>
                      <input
                        type="password"
                        value={voiceCredsForm.retell_webhook_secret}
                        onChange={(e) =>
                          setVoiceCredsForm((prev) => ({
                            ...prev,
                            retell_webhook_secret: e.target.value,
                          }))
                        }
                        placeholder="whsec_... (HMAC verification)"
                        className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs font-mono text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        Cal.com Master API Key (optional fallback)
                      </label>
                      <input
                        type="password"
                        value={voiceCredsForm.calcom_api_key}
                        onChange={(e) =>
                          setVoiceCredsForm((prev) => ({
                            ...prev,
                            calcom_api_key: e.target.value,
                          }))
                        }
                        placeholder="cal_live_..."
                        className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs font-mono text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        Telnyx API v2 Key (TELNYX_API_KEY)
                      </label>
                      <input
                        type="password"
                        value={voiceCredsForm.telnyx_api_key}
                        onChange={(e) =>
                          setVoiceCredsForm((prev) => ({
                            ...prev,
                            telnyx_api_key: e.target.value,
                          }))
                        }
                        placeholder="KEYxxxxxxxxxxxxxxxxxxxxxxxx (leave blank to keep)"
                        className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs font-mono text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        Telnyx TeXML / SIP Connection ID (optional)
                      </label>
                      <input
                        type="text"
                        value={voiceCredsForm.telnyx_connection_id}
                        onChange={(e) =>
                          setVoiceCredsForm((prev) => ({
                            ...prev,
                            telnyx_connection_id: e.target.value,
                          }))
                        }
                        placeholder="Auto-created TeXML App if left blank"
                        className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs font-mono text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      <div className="col-span-2">
                        <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                          Default Telnyx Number
                        </label>
                        <input
                          type="text"
                          value={voiceCredsForm.telnyx_default_number}
                          onChange={(e) =>
                            setVoiceCredsForm((prev) => ({
                              ...prev,
                              telnyx_default_number: e.target.value,
                            }))
                          }
                          placeholder="+14155550100"
                          className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs font-mono text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                          Country
                        </label>
                        <input
                          type="text"
                          maxLength={5}
                          value={voiceCredsForm.telnyx_default_country}
                          onChange={(e) =>
                            setVoiceCredsForm((prev) => ({
                              ...prev,
                              telnyx_default_country: e.target.value.toUpperCase(),
                            }))
                          }
                          placeholder="US"
                          className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs font-mono text-white focus:border-emerald-500 focus:outline-none"
                        />
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-800">
                    <span className="text-[11px] text-slate-400">
                      Only non-empty fields are updated. Secrets are never returned in plaintext after saving.
                    </span>
                    <button
                      type="submit"
                      disabled={savingVoiceCreds}
                      className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 transition"
                    >
                      <KeyRound className="h-3.5 w-3.5" />
                      <span>
                        {savingVoiceCreds
                          ? "Encrypting & Saving..."
                          : "Save Master Voice AI Credentials"}
                      </span>
                    </button>
                  </div>
                </form>
                </div>
              </details>

              <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-800 pb-4">
                  <div>
                    <h2 className="text-base font-bold text-white flex items-center gap-2">
                      <Link2 className="h-4 w-4 text-emerald-400" />
                      Client Integration Connections & Credential Governance
                    </h2>
                    <p className="text-xs text-slate-400">
                      Link and approve genuine OAuth credentials for Gmail, Google Calendar, WhatsApp Business, Google Business, and Booking providers.
                    </p>
                  </div>

                  {/* Client Selector for Integrations */}
                  <div className="flex items-center gap-2 bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs">
                    <span className="text-slate-400">Client:</span>
                    <select
                      value={selectedTenantId}
                      onChange={(e) => handleSelectClient(e.target.value)}
                      className="bg-transparent font-bold text-emerald-400 focus:outline-none"
                    >
                      {tenants.map((t: any) => (
                        <option key={t.id} value={t.id} className="bg-slate-900 text-white">
                          {t.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Enforce Integration Dependency Warning */}
                <div className="rounded-lg bg-amber-500/10 border border-amber-500/20 p-3 text-xs text-amber-300 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>
                    <strong>Enforced Outreach Dependency:</strong> Client outreach workflows strictly require verified and Super Admin-approved Gmail and WhatsApp integrations before executing. Unconnected workspaces will have automated messaging blocked.
                  </span>
                </div>

                {/* Filter integrations for selected tenant */}
                <div className="space-y-3">
                  {(ops?.integrations || [])
                    .filter(
                      (integ: any) =>
                        !selectedTenantId || integ.tenant_id === selectedTenantId
                    )
                    .map((integ: any) => {
                      const isConnected = integ.status === "connected";
                      const isPending = integ.status === "pending_approval";
                      const isError = integ.status === "error";
                      const isUnlinked = integ.status === "disconnected" || integ.id.startsWith("unlinked_");

                      return (
                        <div
                          key={integ.id}
                          className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900 p-4 text-xs"
                        >
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="font-bold text-white uppercase text-sm">
                                {integ.provider.replace(/_/g, " ")}
                              </span>
                              <span className="text-slate-400 font-mono text-[11px]">
                                ({integ.integration_type})
                              </span>
                              <span className="text-slate-500">— Client: {integ.tenant_name}</span>
                              <span
                                className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase inline-flex items-center gap-1 ${
                                  isConnected
                                    ? "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30"
                                    : isPending
                                    ? "bg-amber-500/20 text-amber-300 border border-amber-500/30"
                                    : isError
                                    ? "bg-red-500/20 text-red-400 border border-red-500/30"
                                    : "bg-slate-800 text-slate-400 border border-slate-700"
                                }`}
                              >
                                {isConnected ? (
                                  <>
                                    <CheckCircle2 className="h-3 w-3" /> Connected & Approved
                                  </>
                                ) : isPending ? (
                                  <>
                                    <Clock className="h-3 w-3" /> Pending Admin Approval
                                  </>
                                ) : isError ? (
                                  <>
                                    <AlertTriangle className="h-3 w-3" /> Connection Error
                                  </>
                                ) : (
                                  <>
                                    <Ban className="h-3 w-3" /> Disconnected
                                  </>
                                )}
                              </span>
                            </div>
                            <p className="text-[11px] font-mono text-slate-500 mt-1">
                              Account Identifier: {integ.external_account_id || "Unlinked / Not configured"}
                            </p>
                          </div>

                          <div className="flex items-center gap-2">
                            {/* Connect / Authorize Flow */}
                            {isUnlinked && (
                              <button
                                onClick={() =>
                                  handleOpenConnectIntegration(integ.tenant_id, integ.provider)
                                }
                                className="rounded bg-emerald-600 px-3.5 py-1.5 font-semibold text-white hover:bg-emerald-500 transition shadow-sm flex items-center gap-1"
                              >
                                <ExternalLink className="h-3 w-3" />
                                <span>Connect & Authorize</span>
                              </button>
                            )}

                            {/* Admin Approval for pending connections */}
                            {isPending && (
                              <button
                                onClick={() => handleIntegrationAction(integ.id, "approve")}
                                className="rounded bg-emerald-600 px-3.5 py-1.5 font-semibold text-white hover:bg-emerald-500 transition flex items-center gap-1"
                              >
                                <CheckCircle className="h-3 w-3" />
                                <span>Approve Integration</span>
                              </button>
                            )}

                            {/* Connected or Error actions */}
                            {(isConnected || isError) && (
                              <>
                                <button
                                  onClick={() => handleIntegrationAction(integ.id, "test")}
                                  className="rounded border border-slate-700 bg-slate-800 px-3 py-1.5 text-slate-200 hover:bg-slate-700 transition"
                                >
                                  Test Live
                                </button>
                                <button
                                  onClick={() =>
                                    handleOpenConnectIntegration(integ.tenant_id, integ.provider)
                                  }
                                  className="rounded border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-emerald-300 hover:bg-emerald-500/20 transition"
                                >
                                  Reconnect
                                </button>
                                <button
                                  onClick={() => handleIntegrationAction(integ.id, "revoke")}
                                  className="rounded border border-red-500/30 bg-red-500/10 px-3 py-1.5 text-red-300 hover:bg-red-500/20 transition"
                                >
                                  Revoke
                                </button>
                              </>
                            )}
                          </div>
                        </div>
                      );
                    })}
                </div>
              </div>
            </div>
          )}

          {/* TAB 5: MONITORING, AI COSTS & IMMUTABLE AUDIT LOGS */}
          {activeTab === "monitoring" && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Telemetry */}
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold text-white flex items-center gap-2">
                    <Activity className="h-4 w-4 text-emerald-400" />
                    AI Model Usage & Token Cost Telemetry
                  </h2>
                  <span className="font-mono text-xs text-emerald-400">
                    Total: ${(ops?.ai_agents?.total_ai_cost_usd || 0).toFixed(4)}
                  </span>
                </div>
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  {(ops?.monitoring?.usage_records || []).length === 0 ? (
                    <p className="text-xs text-slate-500 italic py-4">
                      No model consumption recorded yet.
                    </p>
                  ) : (
                    (ops?.monitoring?.usage_records || []).map((u: any) => (
                      <div
                        key={u.id}
                        className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900 p-3 text-xs"
                      >
                        <div>
                          <p className="font-mono font-bold text-white">{u.model}</p>
                          <p className="text-[10px] text-slate-400">
                            In: {u.input_tokens} • Out: {u.output_tokens} tokens
                          </p>
                        </div>
                        <span className="font-mono text-emerald-400">
                          ${u.estimated_cost?.toFixed(6) || "0.000000"}
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </div>

              {/* Immutable Audit Logs */}
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold text-white flex items-center gap-2">
                    <ShieldAlert className="h-4 w-4 text-emerald-400" />
                    Immutable Platform Audit Logs
                  </h2>
                  <span className="text-xs text-slate-400 font-mono">
                    {ops?.monitoring?.audit_logs?.length || 0} Events
                  </span>
                </div>
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  {(ops?.monitoring?.audit_logs || []).length === 0 ? (
                    <p className="text-xs text-slate-500 italic py-4">
                      No audit events recorded yet.
                    </p>
                  ) : (
                    (ops?.monitoring?.audit_logs || []).map((al: any) => {
                      const isActivation =
                        al.action.includes("activated") || al.action.includes("approved");
                      const isSuspension = al.action.includes("suspended") || al.action.includes("revoked");

                      return (
                        <div
                          key={al.id}
                          className="flex items-start justify-between rounded-lg border border-slate-800 bg-slate-900 p-3 text-xs"
                        >
                          <div className="space-y-1">
                            <div className="flex items-center gap-2">
                              <span
                                className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase font-mono ${
                                  isActivation
                                    ? "bg-emerald-500/20 text-emerald-300"
                                    : isSuspension
                                    ? "bg-red-500/20 text-red-300"
                                    : "bg-slate-800 text-slate-300"
                                }`}
                              >
                                {al.action}
                              </span>
                              <span className="text-[10px] text-slate-400">by {al.actor_type}</span>
                            </div>
                            <p className="text-[10px] text-slate-400 font-mono">
                              Resource: {al.resource_type}
                              {al.metadata ? ` • ${JSON.stringify(al.metadata)}` : ""}
                            </p>
                          </div>
                          <span className="text-[10px] text-slate-500 whitespace-nowrap ml-2">
                            {al.created_at ? new Date(al.created_at).toLocaleString() : ""}
                          </span>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            </div>
          )}

          {/* TAB 6: PHASES 1-5 ENTERPRISE GOVERNANCE, PER-CLIENT SERVICE TOGGLES, QUOTAS & SKILLS */}
          {activeTab === "governance" && (
            <AdminEnterpriseGovernancePanel
              selectedTenantId={selectedTenantId}
              selectedTenantName={selectedTenant?.name || "Selected Workspace"}
              tenants={tenants}
              onSelectClient={handleSelectClient}
              onStatusMessage={showStatus}
              onRefreshParent={fetchOperationsData}
            />
          )}

          {activeTab === "prompts" && <PromptManagerPanel />}

          {activeTab === "voice_os" && (
            <VoiceOsAdminWorkspace initialSection={voiceOsSection} />
          )}

          {/* Sticky Bottom Quick-Navigation Bar (always accessible at bottom of Service Catalog / long pages) */}
          <div className="sticky bottom-0 z-20 -mx-4 sm:-mx-6 px-4 sm:px-6 py-2.5 mt-6 border-t border-slate-800 bg-slate-950/95 backdrop-blur flex flex-wrap items-center justify-between gap-2 shadow-lg">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 mr-1 hidden sm:inline">
                Quick Nav:
              </span>
              {[
                { id: "platform", label: "Global Overview" },
                { id: "tenants", label: "Tenant Directory" },
                { id: "services", label: "Service Catalog" },
                { id: "voice_os", label: "Voice OS" },
                { id: "agents", label: "Agents" },
                { id: "leads", label: "Leads" },
                { id: "integrations", label: "Integrations" },
                { id: "prompts", label: "Prompts" },
                { id: "monitoring", label: "Health & Logs" },
              ].map((nav) => {
                const isCurrent =
                  sidebarItem === nav.id || (activeTab === nav.id && sidebarItem !== "tenants" && sidebarItem !== "services");
                return (
                  <button
                    key={nav.id}
                    type="button"
                    onClick={() => handleSidebarTabChange(nav.id)}
                    className={`rounded-md px-2.5 py-1 text-[11px] font-semibold transition ${
                      isCurrent
                        ? "bg-emerald-600 text-white"
                        : "bg-slate-900 text-slate-300 border border-slate-800 hover:bg-slate-800 hover:text-white"
                    }`}
                  >
                    {nav.label}
                  </button>
                );
              })}
              <a
                href="/revenue-intelligence"
                className="rounded-md px-2.5 py-1 text-[11px] font-semibold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 hover:bg-emerald-600 hover:text-white transition"
              >
                Revenue Intel
              </a>
            </div>
            <button
              type="button"
              onClick={() => {
                if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
              }}
              className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-slate-200 hover:bg-slate-800 transition shrink-0"
            >
              &uarr; Top
            </button>
          </div>
        </main>
      </div>

      {/* Integration Connect / OAuth Confirmation Modal */}
      {integrationModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-950 p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Link2 className="h-5 w-5 text-emerald-400" />
                <h3 className="font-bold text-white text-base">
                  Connect {modalProvider.toUpperCase()} Integration
                </h3>
              </div>
              <button
                onClick={() => setIntegrationModalOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <p className="text-xs text-slate-400">
              Authenticate with {modalProvider.toUpperCase()} using the official OAuth pop-up, or confirm the client account identifier below to link credentials.
            </p>

            {modalOAuthUrl && (
              <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/20 p-3 text-xs text-emerald-300 flex items-center justify-between">
                <span>OAuth authentication launched in new tab.</span>
                <a
                  href={modalOAuthUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-bold underline flex items-center gap-1 text-emerald-400"
                >
                  Re-open OAuth <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            )}

            <div className="space-y-1.5">
              <label className="text-[11px] font-semibold text-slate-300">
                Client Account Identifier (Email / Phone / Account ID)
              </label>
              <input
                type="text"
                value={modalAccountIdentifier}
                onChange={(e) => setModalAccountIdentifier(e.target.value)}
                placeholder={
                  modalProvider === "whatsapp"
                    ? "+971501234567"
                    : modalProvider === "booking_provider"
                    ? "booking-account-id"
                    : "client.business@gmail.com"
                }
                className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
              />
            </div>

            {modalProvider === "booking_provider" && (
              <div className="space-y-1.5">
                <label className="text-[11px] font-semibold text-slate-300">
                  Booking Provider API Key (Optional, encrypted at rest)
                </label>
                <input
                  type="password"
                  value={modalApiKey}
                  onChange={(e) => setModalApiKey(e.target.value)}
                  placeholder="Paste provider API key..."
                  className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                />
              </div>
            )}

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-800">
              <button
                type="button"
                onClick={() => setIntegrationModalOpen(false)}
                className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-700 transition"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmConnectIntegration}
                disabled={connectingIntegration}
                className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition shadow-sm"
              >
                {connectingIntegration ? "Linking & Approving..." : "Confirm & Connect Integration"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Provision Client Workspace Modal */}
      {provisionModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-950 p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Building2 className="h-5 w-5 text-emerald-400" />
                <h3 className="text-sm font-bold text-white">
                  Add New Client Workspace
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setProvisionModalOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <p className="text-xs text-slate-400">
              Instantly provision a managed client workspace with an owner profile, industry-specific AI agents, and active subscription.
            </p>

            <form onSubmit={handleProvisionClient} className="space-y-3">
              <div className="space-y-1">
                <label className="text-[11px] font-semibold text-slate-300">
                  Client Business / Company Name *
                </label>
                <input
                  type="text"
                  required
                  value={provisionForm.name}
                  onChange={(e) => setProvisionForm({ ...provisionForm, name: e.target.value })}
                  placeholder="e.g. Apex Financial Partners"
                  className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                />
              </div>

              <div className="space-y-1">
                <label className="text-[11px] font-semibold text-slate-300">
                  Primary Service Tier *
                </label>
                <select
                  value={provisionForm.service_slug}
                  onChange={(e) => {
                    const slug = e.target.value;
                    const price = slug === "office-receptionist" ? 399 : 249;
                    setProvisionForm({ ...provisionForm, service_slug: slug, price });
                  }}
                  className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
                >
                  <option value="office-receptionist">
                    Office Receptionist (AI Voice Agent) — Retell AI + Telnyx + Cal.com
                  </option>
                  {(ops?.services || [])
                    .filter((s: any) => s.slug !== "office-receptionist")
                    .map((s: any) => (
                      <option key={s.slug} value={s.slug}>
                        {s.name}
                      </option>
                    ))}
                </select>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-[11px] font-semibold text-slate-300">
                    Industry Vertical *
                  </label>
                  <select
                    value={provisionForm.industry}
                    onChange={(e) => setProvisionForm({ ...provisionForm, industry: e.target.value })}
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
                  >
                    {AVAILABLE_INDUSTRIES.map((ind) => (
                      <option key={ind} value={ind}>
                        {ind}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <label className="text-[11px] font-semibold text-slate-300">
                    Package Tier & Price
                  </label>
                  <select
                    value={provisionForm.plan_name}
                    onChange={(e) => {
                      const tier = e.target.value;
                      const price = tier === "starter" ? 149 : tier === "scale" ? 499 : 249;
                      setProvisionForm({ ...provisionForm, plan_name: tier, price });
                    }}
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
                  >
                    <option value="starter">Starter — $149/mo</option>
                    <option value="growth">Growth — $249/mo</option>
                    <option value="scale">Scale — $499/mo</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-[11px] font-semibold text-slate-300">
                    Client Contact Email *
                  </label>
                  <input
                    type="email"
                    required
                    value={provisionForm.owner_email}
                    onChange={(e) => setProvisionForm({ ...provisionForm, owner_email: e.target.value })}
                    placeholder="client@company.com"
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-[11px] font-semibold text-slate-300">
                    Client Contact Full Name
                  </label>
                  <input
                    type="text"
                    value={provisionForm.owner_name}
                    onChange={(e) => setProvisionForm({ ...provisionForm, owner_name: e.target.value })}
                    placeholder="e.g. John Doe"
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                  />
                </div>
              </div>

              <div className="space-y-1">
                <label className="text-[11px] font-semibold text-slate-300">
                  Initial Workspace Status
                </label>
                <div className="flex gap-4 text-xs text-slate-300 pt-1">
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="radio"
                      name="status"
                      value="active"
                      checked={provisionForm.status === "active"}
                      onChange={(e) => setProvisionForm({ ...provisionForm, status: e.target.value })}
                      className="text-emerald-500 focus:ring-0"
                    />
                    <span>Active (Pre-approved / Paid)</span>
                  </label>
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="radio"
                      name="status"
                      value="pending_approval"
                      checked={provisionForm.status === "pending_approval"}
                      onChange={(e) => setProvisionForm({ ...provisionForm, status: e.target.value })}
                      className="text-emerald-500 focus:ring-0"
                    />
                    <span>Pending Approval (Unpaid)</span>
                  </label>
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setProvisionModalOpen(false)}
                  className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-700 transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={provisioning}
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-500 transition shadow-sm shadow-emerald-900/30"
                >
                  {provisioning ? "Creating Workspace..." : "Create & Provision Workspace"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
