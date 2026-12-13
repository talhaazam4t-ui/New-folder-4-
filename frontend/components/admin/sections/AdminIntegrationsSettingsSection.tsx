"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  Ban,
  CheckCircle,
  CheckCircle2,
  Clock,
  Cpu,
  ExternalLink,
  KeyRound,
  Link2,
  PhoneCall,
  ShieldAlert,
} from "lucide-react";

type IntSubTab = "keys" | "oauth" | "ai_settings";

export function AdminIntegrationsSettingsSection({
  ops,
  tenants,
  selectedTenantId,
  selectedTenant,
  activeIndustry,
  dailyTokenBudget,
  clientAgents,
  defaultFastModel,
  defaultReasoningModel,
  platformSettingsForm,
  setPlatformSettingsForm,
  savingSettings,
  resettingCircuit,
  voiceCredsStatus,
  voiceCredsForm,
  setVoiceCredsForm,
  savingVoiceCreds,
  onSelectClient,
  onOpenConnectIntegration,
  onIntegrationAction,
  onToggleAgentActive,
  onSavePlatformSettings,
  onResetCircuit,
  onSaveVoiceCredentials,
}: {
  ops: any;
  tenants: any[];
  selectedTenantId: string;
  selectedTenant: any;
  activeIndustry: string;
  dailyTokenBudget: number;
  clientAgents: any[];
  defaultFastModel: string;
  defaultReasoningModel: string;
  platformSettingsForm: {
    default_fast_model: string;
    default_reasoning_model: string;
    default_tenant_daily_token_budget: number;
    rate_limit_agent_rpm: number;
    mandatory_approval_for_campaigns: boolean;
    mandatory_approval_for_bulk_outreach: boolean;
  };
  setPlatformSettingsForm: React.Dispatch<
    React.SetStateAction<{
      default_fast_model: string;
      default_reasoning_model: string;
      default_tenant_daily_token_budget: number;
      rate_limit_agent_rpm: number;
      mandatory_approval_for_campaigns: boolean;
      mandatory_approval_for_bulk_outreach: boolean;
    }>
  >;
  savingSettings: boolean;
  resettingCircuit: boolean;
  voiceCredsStatus: any;
  voiceCredsForm: {
    retell_api_key: string;
    retell_webhook_secret: string;
    telnyx_api_key: string;
    telnyx_connection_id: string;
    telnyx_default_number: string;
    telnyx_default_country: string;
    calcom_api_key: string;
  };
  setVoiceCredsForm: React.Dispatch<
    React.SetStateAction<{
      retell_api_key: string;
      retell_webhook_secret: string;
      telnyx_api_key: string;
      telnyx_connection_id: string;
      telnyx_default_number: string;
      telnyx_default_country: string;
      calcom_api_key: string;
    }>
  >;
  savingVoiceCreds: boolean;
  onSelectClient: (tenantId: string) => void;
  onOpenConnectIntegration: (tenantId: string, provider: string) => void;
  onIntegrationAction: (integrationId: string, action: "approve" | "revoke" | "test") => void;
  onToggleAgentActive: (agentName: string, currentActive: boolean) => void;
  onSavePlatformSettings: (e: React.FormEvent) => void;
  onResetCircuit: (tenantId: string) => void;
  onSaveVoiceCredentials: (e: React.FormEvent) => void;
}) {
  const [subTab, setSubTab] = useState<IntSubTab>("oauth");

  return (
    <div className="space-y-6">
      {/* Clean Sub-Tab Header */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-white flex items-center gap-2">
            <Link2 className="h-4 w-4 text-emerald-400" />
            Integrations, Master Keys &amp; Global AI Settings
          </h2>
          <p className="text-xs text-slate-400">
            WhatsApp &amp; Google OAuth connections, Master API keys readiness, AI agent controls, and Legacy Retell fallback.
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "oauth", label: "WhatsApp & Client OAuth" },
            { id: "keys", label: "Master API Keys" },
            { id: "ai_settings", label: "AI Agents, Settings & Legacy Retell" },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setSubTab(t.id as IntSubTab)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                subTab === t.id
                  ? "bg-emerald-600 text-white"
                  : "border border-slate-800 bg-slate-900 text-slate-300 hover:bg-slate-800 hover:text-white"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* SUBTAB 1: WHATSAPP & CLIENT OAUTH */}
      {subTab === "oauth" && (
        <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-800 pb-4">
            <div>
              <h3 className="text-sm font-bold text-white">
                Client Integration Connections (WhatsApp, Gmail, Google Calendar, Google Business)
              </h3>
              <p className="text-xs text-slate-400">
                Connect, approve, test, or revoke OAuth credentials per client workspace.
              </p>
            </div>
            <div className="flex items-center gap-2 bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs">
              <span className="text-slate-400">Client:</span>
              <select
                value={selectedTenantId}
                onChange={(e) => onSelectClient(e.target.value)}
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

          <div className="rounded-lg bg-amber-500/10 border border-amber-500/20 p-3 text-xs text-amber-300 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>
              <strong>Enforced Outreach Dependency:</strong> Automated WhatsApp &amp; Gmail workflows require verified and Super Admin-approved integrations.
            </span>
          </div>

          <div className="space-y-3">
            {(ops?.integrations || [])
              .filter((integ: any) => !selectedTenantId || integ.tenant_id === selectedTenantId)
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
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-white uppercase text-sm">
                          {integ.provider.replace(/_/g, " ")}
                        </span>
                        <span className="text-slate-400 font-mono text-[11px]">({integ.integration_type})</span>
                        <span className="text-slate-500">— {integ.tenant_name}</span>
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
                              <CheckCircle2 className="h-3 w-3" /> Connected
                            </>
                          ) : isPending ? (
                            <>
                              <Clock className="h-3 w-3" /> Pending Approval
                            </>
                          ) : isError ? (
                            <>
                              <AlertTriangle className="h-3 w-3" /> Error
                            </>
                          ) : (
                            <>
                              <Ban className="h-3 w-3" /> Disconnected
                            </>
                          )}
                        </span>
                      </div>
                      <p className="text-[11px] font-mono text-slate-500 mt-1">
                        Account: {integ.external_account_id || "Not linked"}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {isUnlinked && (
                        <button
                          type="button"
                          onClick={() => onOpenConnectIntegration(integ.tenant_id, integ.provider)}
                          className="rounded-lg bg-emerald-600 px-3.5 py-1.5 font-semibold text-white hover:bg-emerald-500 flex items-center gap-1"
                        >
                          <ExternalLink className="h-3 w-3" />
                          <span>Connect &amp; Authorize</span>
                        </button>
                      )}
                      {isPending && (
                        <button
                          type="button"
                          onClick={() => onIntegrationAction(integ.id, "approve")}
                          className="rounded-lg bg-emerald-600 px-3.5 py-1.5 font-semibold text-white hover:bg-emerald-500 flex items-center gap-1"
                        >
                          <CheckCircle className="h-3 w-3" />
                          <span>Approve</span>
                        </button>
                      )}
                      {(isConnected || isError) && (
                        <>
                          <button
                            type="button"
                            onClick={() => onIntegrationAction(integ.id, "test")}
                            className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-slate-200 hover:bg-slate-700"
                          >
                            Test Live
                          </button>
                          <button
                            type="button"
                            onClick={() => onOpenConnectIntegration(integ.tenant_id, integ.provider)}
                            className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-emerald-300 hover:bg-emerald-500/20"
                          >
                            Reconnect
                          </button>
                          <button
                            type="button"
                            onClick={() => onIntegrationAction(integ.id, "revoke")}
                            className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-1.5 text-red-300 hover:bg-red-500/20"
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
      )}

      {/* SUBTAB 2: MASTER API KEYS */}
      {subTab === "keys" && (
        <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-emerald-400" />
                Platform Master API Keys &amp; Environment Readiness
              </h3>
              <p className="text-xs text-slate-400">
                Masked readiness status for every server key powering all 7 services.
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
                  k.configured ? "border-emerald-500/25 bg-slate-900" : "border-amber-500/30 bg-amber-950/10"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-white text-[12px]">{k.label}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[9px] font-bold uppercase shrink-0 ${
                      k.configured ? "bg-emerald-500/20 text-emerald-300" : "bg-amber-500/20 text-amber-300"
                    }`}
                  >
                    {k.configured ? "Configured" : "Pending"}
                  </span>
                </div>
                <p className="text-[11px] font-mono text-slate-400 truncate">{k.detail}</p>
                <p className="text-[10px] text-slate-500">Powers: {(k.services || []).join(", ")}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* SUBTAB 3: AI AGENTS, PLATFORM SETTINGS & LEGACY RETELL */}
      {subTab === "ai_settings" && (
        <div className="space-y-6">
          {/* Client-Specific Agents */}
          <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-800 pb-4">
              <div>
                <h3 className="text-sm font-bold text-white flex items-center gap-2">
                  <Cpu className="h-4 w-4 text-emerald-400" />
                  Client AI Agents &amp; Circuit Breaker ({selectedTenant?.name || "None"})
                </h3>
                <p className="text-xs text-slate-400">
                  Industry: <strong>{activeIndustry}</strong> • Daily Budget:{" "}
                  <strong>{dailyTokenBudget.toLocaleString()} tokens</strong>
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {selectedTenant?.id && (
                  <button
                    type="button"
                    disabled={resettingCircuit}
                    onClick={() => onResetCircuit(selectedTenant.id)}
                    className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-semibold text-amber-300 hover:bg-amber-500/20 disabled:opacity-50"
                  >
                    {resettingCircuit ? "Resetting..." : "Reset Circuit Breaker"}
                  </button>
                )}
                <a
                  href="/agents"
                  className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/20 inline-flex items-center gap-1"
                >
                  <span>Agent Orchestrator</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {clientAgents.map((ag: any) => {
                const isReasoning = ag.tier === "reasoning";
                const modelName = isReasoning ? defaultReasoningModel : defaultFastModel;
                return (
                  <div key={ag.id} className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-2">
                    <div className="flex items-center justify-between">
                      <div>
                        <span className="font-mono text-sm font-bold text-white">{ag.name}</span>
                        <span className="ml-2 rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-emerald-400 border border-slate-700">
                          {ag.tier || "fast"} ({modelName})
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => onToggleAgentActive(ag.name, ag.active)}
                        className={`rounded px-2.5 py-1 text-[10px] font-bold uppercase ${
                          ag.active
                            ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                            : "bg-red-500/20 text-red-300 border border-red-500/30"
                        }`}
                      >
                        {ag.active ? "Operational" : "Paused"}
                      </button>
                    </div>
                    <p className="text-xs text-slate-400">{ag.description}</p>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Global Platform AI & Governance Settings */}
          <div className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 text-emerald-400" />
                Platform AI Routing &amp; Governance Settings
              </h3>
              <span className="text-[11px] font-mono text-slate-400">
                Mode: {ops?.platform_settings?.managed_service_mode || "done_for_you"}
              </span>
            </div>

            <form onSubmit={onSavePlatformSettings} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">Default Fast Model</label>
                  <input
                    type="text"
                    value={platformSettingsForm.default_fast_model}
                    onChange={(e) =>
                      setPlatformSettingsForm((prev) => ({ ...prev, default_fast_model: e.target.value }))
                    }
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono"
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
                      setPlatformSettingsForm((prev) => ({ ...prev, default_reasoning_model: e.target.value }))
                    }
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">Daily Token Budget</label>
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
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">Agent Rate Limit (RPM)</label>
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
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-4">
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
                      className="h-4 w-4 rounded border-slate-700 bg-slate-900"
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
                      className="h-4 w-4 rounded border-slate-700 bg-slate-900"
                    />
                    <span>Mandatory Approval for Bulk Outreach</span>
                  </label>
                </div>

                <button
                  type="submit"
                  disabled={savingSettings}
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  {savingSettings ? "Saving Settings..." : "Save Platform Settings"}
                </button>
              </div>
            </form>
          </div>

          {/* Legacy Retell Fallback (Collapsed) */}
          <details
            id="admin-voice-settings-section"
            className="rounded-xl border border-slate-800 bg-slate-950/70 p-5 space-y-4"
          >
            <summary className="cursor-pointer list-none flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-300 flex items-center gap-2">
                  <PhoneCall className="h-4 w-4 text-slate-400" />
                  Legacy Fallback Receptionist (Retell AI + Telnyx TeXML + Cal.com)
                </h3>
                <p className="text-xs text-slate-500">
                  Disabled by default. Expand only for emergency legacy fallback credentials.
                </p>
              </div>
              <span className="rounded-full bg-slate-800 border border-slate-700 px-3 py-1 text-[11px] font-semibold text-slate-300">
                Click to Expand
              </span>
            </summary>

            <form onSubmit={onSaveVoiceCredentials} className="pt-4 border-t border-slate-800 space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="rounded-lg border border-slate-800 bg-slate-900 p-3">
                  <span className="font-bold text-white">Retell AI: </span>
                  <span className="text-slate-400">
                    {voiceCredsStatus?.retell?.configured ? "Configured" : "Not Set"}
                  </span>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-900 p-3">
                  <span className="font-bold text-white">Telnyx: </span>
                  <span className="text-slate-400">
                    {voiceCredsStatus?.telnyx?.configured ? "Configured" : "Not Set"}
                  </span>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-900 p-3">
                  <span className="font-bold text-white">Cal.com: </span>
                  <span className="text-slate-400">
                    {voiceCredsStatus?.calcom?.configured ? "Configured" : "Not Set"}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <input
                  type="password"
                  value={voiceCredsForm.retell_api_key}
                  onChange={(e) => setVoiceCredsForm((p) => ({ ...p, retell_api_key: e.target.value }))}
                  placeholder="Retell API Key (optional)"
                  className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono"
                />
                <input
                  type="password"
                  value={voiceCredsForm.telnyx_api_key}
                  onChange={(e) => setVoiceCredsForm((p) => ({ ...p, telnyx_api_key: e.target.value }))}
                  placeholder="Telnyx API Key (optional)"
                  className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono"
                />
                <input
                  type="text"
                  value={voiceCredsForm.telnyx_default_number}
                  onChange={(e) => setVoiceCredsForm((p) => ({ ...p, telnyx_default_number: e.target.value }))}
                  placeholder="Default Number (+1...)"
                  className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono"
                />
                <input
                  type="password"
                  value={voiceCredsForm.calcom_api_key}
                  onChange={(e) => setVoiceCredsForm((p) => ({ ...p, calcom_api_key: e.target.value }))}
                  placeholder="Cal.com API Key (optional)"
                  className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-white font-mono"
                />
              </div>
              <button
                type="submit"
                disabled={savingVoiceCreds}
                className="rounded-lg bg-slate-800 border border-slate-700 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-700 disabled:opacity-50"
              >
                {savingVoiceCreds ? "Saving..." : "Save Legacy Fallback Keys"}
              </button>
            </form>
          </details>
        </div>
      )}
    </div>
  );
}
