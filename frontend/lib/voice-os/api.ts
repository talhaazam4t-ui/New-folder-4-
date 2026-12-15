import { clearActiveTenant, getActiveTenant, getAuthToken } from "@/lib/auth";
import { getVoiceOsSupabaseClient } from "@/lib/voice-os/supabase";
import type {
  VosAdminCallMonitoringResponse,
  VosAnalyticsSummary,
  VosAppointment,
  VosAuditLog,
  VosCampaign,
  VosCampaignFunnel,
  VosCall,
  VosDiscoveryJob,
  VosDncEntry,
  VosHandoffItem,
  VosLead,
  VosMeResponse,
  VosOnboardingSession,
  VosOpenSlot,
  VosPaymentLink,
  VosPhoneNumber,
  VosPromptTemplate,
  VosPromptVariables,
  VosSystemHealth,
  VosTenantConfig,
} from "@/lib/voice-os/types";

export class VosApiError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.name = "VosApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function getApiBaseUrl(): string {
  const configured = (process.env.NEXT_PUBLIC_API_BASE_URL || "").trim().replace(/\/+$/, "");
  if (configured) return configured;
  if (typeof window !== "undefined") {
    return window.location.origin;
  }
  return "https://teloxtech.stream";
}

export async function resolveAccessToken(): Promise<string | null> {
  const supa = getVoiceOsSupabaseClient();
  if (supa) {
    try {
      const { data } = await supa.auth.getSession();
      if (data?.session?.access_token) {
        return data.session.access_token;
      }
    } catch {
      // Fallback to legacy token storage
    }
  }
  return getAuthToken();
}

async function request<T>(path: string, init: RequestInit = {}, retried = false): Promise<T> {
  const baseUrl = getApiBaseUrl();
  const url = `${baseUrl}/api/v1/voice-os${path}`;
  const token = await resolveAccessToken();
  const activeTenant = typeof window !== "undefined" ? getActiveTenant() : null;

  const headers = new Headers(init.headers || {});
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const sentTenantHeader = Boolean(activeTenant?.id && !headers.has("X-Tenant-ID"));
  if (sentTenantHeader && activeTenant?.id) {
    headers.set("X-Tenant-ID", activeTenant.id);
  }

  const res = await fetch(url, { ...init, headers });
  if (res.status === 401) {
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
    throw new VosApiError(401, "Authentication required");
  }

  const rawText = await res.text();
  let parsed: Record<string, unknown> | null = null;
  if (rawText) {
    try {
      parsed = JSON.parse(rawText) as Record<string, unknown>;
    } catch {
      parsed = null;
    }
  }

  if (!res.ok) {
    const errObj = parsed?.error as Record<string, unknown> | undefined;
    const msg =
      (errObj?.message as string) ||
      (parsed?.detail as string) ||
      res.statusText ||
      `HTTP ${res.status}`;
    if (
      res.status === 403 &&
      !retried &&
      sentTenantHeader &&
      (errObj?.code === "TENANT_ACCESS_DENIED" || msg.toLowerCase().includes("does not belong to requested tenant"))
    ) {
      clearActiveTenant();
      const nextHeaders = new Headers(init.headers || {});
      nextHeaders.delete("X-Tenant-ID");
      return request<T>(path, { ...init, headers: nextHeaders }, true);
    }
    throw new VosApiError(res.status, msg, errObj?.details ?? parsed?.detail ?? parsed);
  }

  return (parsed ?? rawText) as T;
}

export const voiceOsApi = {
  admin: {
    systemHealth: () => request<VosSystemHealth>("/admin/system-health"),
    callMonitoring: (limit = 50) =>
      request<VosAdminCallMonitoringResponse>(`/admin/call-monitoring?limit=${limit}`),
    listTenants: (params?: { plan_tier?: string; primary_voice_provider?: string }) => {
      const qs = new URLSearchParams();
      if (params?.plan_tier) qs.set("plan_tier", params.plan_tier);
      if (params?.primary_voice_provider) qs.set("primary_voice_provider", params.primary_voice_provider);
      const q = qs.toString() ? `?${qs.toString()}` : "";
      return request<{ items: VosTenantConfig[]; count: number }>(`/admin/tenants${q}`);
    },
    getTenant: (tenantId: string) =>
      request<{ tenant: VosTenantConfig; phone_numbers: VosPhoneNumber[]; recent_calls: VosCall[] }>(
        `/admin/tenants/${encodeURIComponent(tenantId)}`
      ),
    createTenant: (body: Record<string, unknown>) =>
      request<VosTenantConfig>("/admin/tenants", { method: "POST", body: JSON.stringify(body) }),
    updateTenant: (tenantId: string, body: Record<string, unknown>) =>
      request<VosTenantConfig>(`/admin/tenants/${encodeURIComponent(tenantId)}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      }),
    deleteTenant: (tenantId: string, reason: string) =>
      request<{ deleted: boolean }>(`/admin/tenants/${encodeURIComponent(tenantId)}`, {
        method: "DELETE",
        body: JSON.stringify({ confirm_destructive: true, reason }),
      }),
    listNumbers: (tenantId?: string) =>
      request<{ items: VosPhoneNumber[]; count: number }>(
        `/admin/phone-numbers${tenantId ? `?tenant_id=${encodeURIComponent(tenantId)}` : ""}`
      ),
    createNumber: (body: Record<string, unknown>) =>
      request<VosPhoneNumber>("/admin/phone-numbers", { method: "POST", body: JSON.stringify(body) }),
    assignNumber: (numberId: string, tenantId: string, assignedEngine: "open_source" | "retell_ai" = "open_source") =>
      request<VosPhoneNumber>(`/admin/phone-numbers/${encodeURIComponent(numberId)}/assign`, {
        method: "POST",
        body: JSON.stringify({ tenant_id: tenantId, assigned_engine: assignedEngine }),
      }),
    unassignNumber: (numberId: string, reason: string) =>
      request<VosPhoneNumber>(`/admin/phone-numbers/${encodeURIComponent(numberId)}/unassign`, {
        method: "POST",
        body: JSON.stringify({ confirm_destructive: true, reason }),
      }),
    listAuditLogs: (tenantId?: string) =>
      request<{ items: VosAuditLog[]; count: number }>(
        `/admin/audit-logs${tenantId ? `?tenant_id=${encodeURIComponent(tenantId)}` : ""}`
      ),
    saveTenantPromptSetup: (
      tenantId: string,
      body: { template_slug: string; variables: VosPromptVariables; edited_prompt?: string }
    ) =>
      request<{ saved: boolean; custom_system_prompt: string; tenant_config: VosTenantConfig }>(
        `/admin/tenants/${encodeURIComponent(tenantId)}/prompt-setup`,
        { method: "POST", body: JSON.stringify(body) }
      ),
    testRingLinphone: () =>
      request<{ ringing: boolean; linphone_ext: string; room_name: string }>("/admin/linphone/test-ring", {
        method: "POST",
      }),
    testOutboundCloserLinphone: (body: {
      lead_business_name?: string;
      lead_category?: string;
      lead_city?: string;
      custom_pitch?: string;
    }) =>
      request<{
        ringing: boolean;
        linphone_ext: string;
        room_name: string;
        lead_business_name: string;
        lead_category: string;
      }>("/admin/test-outbound-closer-linphone", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    testOutboundCloserWeb: (body: {
      lead_business_name?: string;
      lead_category?: string;
      lead_city?: string;
      custom_pitch?: string;
    }) =>
      request<{
        ready: boolean;
        room_name: string;
        token: string;
        livekit_url: string;
        lead_business_name: string;
        lead_category: string;
      }>("/admin/test-outbound-closer-web", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    startTenantWebTestSession: (tenantId: string) =>
      request<{
        call_id: string;
        room_name: string;
        token: string;
        livekit_url: string;
        tenant_id: string;
        business_name: string;
      }>(`/admin/tenants/${encodeURIComponent(tenantId)}/web-test-session`, {
        method: "POST",
      }),
  },
  promptTemplates: {
    list: () => request<{ items: VosPromptTemplate[]; count: number }>("/prompt-templates"),
    preview: (templateSlug: string, variables: VosPromptVariables) =>
      request<{ template_slug: string; industry_name: string; compiled_prompt: string }>(
        "/prompt-templates/preview",
        {
          method: "POST",
          body: JSON.stringify({ template_slug: templateSlug, variables }),
        }
      ),
    saveClientSetup: (body: { template_slug: string; variables: VosPromptVariables; edited_prompt?: string }) =>
      request<{ saved: boolean; custom_system_prompt: string; tenant_config: VosTenantConfig }>(
        "/client/prompt-setup",
        { method: "POST", body: JSON.stringify(body) }
      ),
    listNiches: (params?: { q?: string; category?: string; limit?: number }) => {
      const sp = new URLSearchParams();
      if (params?.q) sp.set("q", params.q);
      if (params?.category) sp.set("category", params.category);
      if (params?.limit) sp.set("limit", String(params.limit));
      const qs = sp.toString();
      return request<{
        items: Array<{
          niche_name: string;
          slug: string;
          category: string;
          file_path: string;
          source_repo?: string;
        }>;
        count: number;
        total_available: number;
      }>(`/prompt-templates/niches${qs ? `?${qs}` : ""}`);
    },
    getOutboundPlaybooks: (playbookId?: string) => {
      const qs = playbookId ? `?playbook_id=${encodeURIComponent(playbookId)}` : "";
      return request<Record<string, unknown>>(`/prompt-templates/outbound-playbooks${qs}`);
    },
  },
  client: {
    me: () => request<VosMeResponse>("/client/me"),
    updateSettings: (body: Partial<VosTenantConfig>) =>
      request<VosTenantConfig>("/client/settings", { method: "PATCH", body: JSON.stringify(body) }),
    toggleMode: (activeMode: "ai_agent" | "hybrid" | "human_rep") =>
      request<VosTenantConfig>("/client/mode-toggle", {
        method: "POST",
        body: JSON.stringify({ active_mode: activeMode }),
      }),
    listCalls: (limit = 100) => request<{ items: VosCall[]; count: number }>(`/client/calls?limit=${limit}`),
    getCall: (callId: string) => request<VosCall>(`/client/calls/${encodeURIComponent(callId)}`),
    takeoverToken: (callId: string) =>
      request<{ token: string; room_name: string; identity: string }>(
        `/client/calls/${encodeURIComponent(callId)}/takeover-token`,
        { method: "POST" }
      ),
    startWebTestSession: () =>
      request<{ call_id: string; room_name: string; token: string; livekit_url: string }>(
        "/client/web-test-session",
        { method: "POST" }
      ),
    analyticsSummary: () => request<VosAnalyticsSummary>("/client/analytics/summary"),
  },
  onboarding: {
    start: (body: {
      requested_mode: "ai_call" | "human_call" | "manual_form";
      target_phone_e164: string;
      auto_apply_to_profile?: boolean;
      consent_confirmed: true;
    }) =>
      request<{ session: VosOnboardingSession; queued_for_ai_call: boolean; handoff_item_id?: string | null }>(
        "/onboarding/start",
        { method: "POST", body: JSON.stringify(body) }
      ),
    startWebSession: (body?: { target_phone_e164?: string; business_hint?: string }) =>
      request<{
        session: VosOnboardingSession;
        call_id: string;
        room_name: string;
        token: string;
        livekit_url: string;
      }>("/onboarding/web-session", {
        method: "POST",
        body: JSON.stringify(body || {}),
      }),
    listSessions: () => request<{ items: VosOnboardingSession[]; count: number }>("/onboarding/sessions"),
    applySession: (sessionId: string) =>
      request<{ applied: boolean; tenant_config: VosTenantConfig }>(
        `/onboarding/sessions/${encodeURIComponent(sessionId)}/apply`,
        { method: "POST" }
      ),
  },
  appointments: {
    list: () => request<{ items: VosAppointment[]; count: number }>("/appointments/"),
    slots: (date: string, serviceName?: string) =>
      request<{ booking_enabled: boolean; timezone: string; slots: VosOpenSlot[] }>(
        `/appointments/slots?date=${encodeURIComponent(date)}${serviceName ? `&service_name=${encodeURIComponent(serviceName)}` : ""}`
      ),
    create: (body: Record<string, unknown>) =>
      request<{ status: string; appointment: VosAppointment }>("/appointments/", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    update: (id: string, body: Record<string, unknown>) =>
      request<VosAppointment>(`/appointments/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      }),
    cancel: (id: string, reason = "Cancelled from dashboard") =>
      request<VosAppointment>(`/appointments/${encodeURIComponent(id)}?reason=${encodeURIComponent(reason)}`, {
        method: "DELETE",
      }),
    inviteUrl: (id: string) => `${getApiBaseUrl()}/api/v1/voice-os/appointments/${encodeURIComponent(id)}/invite.ics`,
    feedUrl: () => `${getApiBaseUrl()}/api/v1/voice-os/appointments/feed.ics`,
  },
  payments: {
    listLinks: () => request<{ items: VosPaymentLink[]; count: number }>("/payments/links"),
    createLink: (body: Record<string, unknown>) =>
      request<VosPaymentLink>("/payments/create-link", { method: "POST", body: JSON.stringify(body) }),
  },
  handoff: {
    queue: () => request<{ items: VosHandoffItem[]; count: number }>("/handoff/queue"),
    claim: (itemId: string) =>
      request<VosHandoffItem>(`/handoff/queue/${encodeURIComponent(itemId)}/claim`, { method: "POST" }),
    joinRoom: (itemId: string) =>
      request<{ token: string; room_name: string; identity: string }>(
        `/handoff/queue/${encodeURIComponent(itemId)}/join-room`,
        { method: "POST" }
      ),
    dialClient: (itemId: string) =>
      request<{ token: string; room_name: string; identity: string }>(
        `/handoff/queue/${encodeURIComponent(itemId)}/dial-client`,
        { method: "POST" }
      ),
    resolve: (itemId: string, body: { resolution_notes?: string; extracted_data?: Record<string, unknown>; apply_to_tenant?: boolean }) =>
      request<{ resolved: boolean; item: VosHandoffItem; tenant_config?: VosTenantConfig | null }>(
        `/handoff/queue/${encodeURIComponent(itemId)}/resolve`,
        { method: "POST", body: JSON.stringify(body) }
      ),
  },
  leads: {
    huntUsaHotClients: (body: {
      niche_keyword: string;
      city_query: string;
      custom_prompt?: string;
      max_results?: number;
      campaign_id?: string;
      include_existing_hunter_leads?: boolean;
    }) =>
      request<{
        strategy_prompt: string;
        synced_count: number;
        skipped_dnc: number;
        discovery_job: VosDiscoveryJob;
        queued: boolean;
        requires_human_approval: boolean;
      }>("/leads/hunt-usa-hot-clients", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    discover: (body: Record<string, unknown>) =>
      request<{ job: VosDiscoveryJob; queued: boolean }>("/leads/discover", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    discoveryJobs: () => request<{ items: VosDiscoveryJob[]; count: number }>("/leads/discovery-jobs"),
    list: (params?: { status?: string; campaign_id?: string }) => {
      const qs = new URLSearchParams();
      if (params?.status) qs.set("status", params.status);
      if (params?.campaign_id) qs.set("campaign_id", params.campaign_id);
      const q = qs.toString() ? `?${qs.toString()}` : "";
      return request<{ items: VosLead[]; count: number }>(`/leads/${q}`);
    },
    createManual: (body: Record<string, unknown>) =>
      request<VosLead>("/leads/manual", { method: "POST", body: JSON.stringify(body) }),
    importCsv: (file: File, campaignId?: string) => {
      const form = new FormData();
      form.append("file", file);
      const q = campaignId ? `?campaign_id=${encodeURIComponent(campaignId)}` : "";
      return request<{ imported: number; skipped: number }>(`/leads/import-csv${q}`, {
        method: "POST",
        body: form,
      });
    },
    bulkApprove: (leadIds: string[], campaignId?: string) =>
      request<{ approved_count: number; skipped_dnc: string[] }>("/leads/bulk-approve", {
        method: "POST",
        body: JSON.stringify({ lead_ids: leadIds, campaign_id: campaignId || null }),
      }),
    approveAndCall: (
      leadId: string,
      body: {
        edited_script_summary?: string;
        edited_notes?: string;
        whatsapp_contact_number?: string;
        confirm_compliance: boolean;
      }
    ) =>
      request<{
        dispatched: boolean;
        lead_id: string;
        call_id: string;
        room_name: string;
        phone_e164: string;
        whatsapp_contact_number: string;
      }>(`/leads/${encodeURIComponent(leadId)}/approve-and-call`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
    update: (leadId: string, body: Record<string, unknown>) =>
      request<VosLead>(`/leads/${encodeURIComponent(leadId)}`, { method: "PATCH", body: JSON.stringify(body) }),
    listDnc: () => request<{ items: VosDncEntry[]; count: number }>("/leads/dnc"),
    addDnc: (body: { phone_e164: string; reason?: string; source?: string }) =>
      request<VosDncEntry>("/leads/dnc", { method: "POST", body: JSON.stringify(body) }),
    gmapsHealth: () =>
      request<{ reachable: boolean; status_code?: number; error?: string; url?: string }>("/leads/gmaps-health"),
    discoverGmaps: (body: {
      niche: string;
      city: string;
      country_code?: string;
      depth?: number;
      extract_emails?: boolean;
      max_results?: number;
    }) =>
      request<{
        job_id: string;
        query: string;
        saved_count: number;
        skipped_dnc: number;
        skipped_duplicates: number;
        requires_human_approval: boolean;
        leads: VosLead[];
      }>("/leads/discover-gmaps", { method: "POST", body: JSON.stringify(body) }),
  },
  campaigns: {
    list: () => request<{ items: VosCampaign[]; count: number }>("/campaigns/"),
    detail: (id: string) =>
      request<{ campaign: VosCampaign; funnel: VosCampaignFunnel }>(`/campaigns/${encodeURIComponent(id)}`),
    create: (body: Record<string, unknown>) =>
      request<VosCampaign>("/campaigns/", { method: "POST", body: JSON.stringify(body) }),
    update: (id: string, body: Record<string, unknown>) =>
      request<VosCampaign>(`/campaigns/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(body) }),
    submitApproval: (id: string) =>
      request<VosCampaign>(`/campaigns/${encodeURIComponent(id)}/submit-for-approval`, { method: "POST" }),
    approve: (id: string, notes?: string) =>
      request<VosCampaign>(`/campaigns/${encodeURIComponent(id)}/approve`, {
        method: "POST",
        body: JSON.stringify({ confirm_compliance: true, notes: notes || null }),
      }),
    start: (id: string) =>
      request<VosCampaign>(`/campaigns/${encodeURIComponent(id)}/start`, { method: "POST" }),
    pause: (id: string) =>
      request<VosCampaign>(`/campaigns/${encodeURIComponent(id)}/pause`, { method: "POST" }),
    remove: (id: string, reason: string) =>
      request<{ deleted: boolean }>(`/campaigns/${encodeURIComponent(id)}`, {
        method: "DELETE",
        body: JSON.stringify({ confirm_destructive: true, reason }),
      }),
  },
};
