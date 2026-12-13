"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus, Search, SlidersHorizontal, Trash2, X } from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { ConfirmDestructiveModal } from "@/components/voice-os/modals/ConfirmDestructiveModal";
import { AgentPromptSetupForm } from "@/components/voice-os/prompts/AgentPromptSetupForm";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosPlanTier, VosTenantConfig } from "@/lib/voice-os/types";

export default function VoiceOsAdminTenantsPage() {
  const { user } = useVoiceOsAuth();
  const { pushToast } = useVosToast();
  const [tenants, setTenants] = useState<VosTenantConfig[]>([]);
  const [query, setQuery] = useState("");
  const [tierFilter, setTierFilter] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [selected, setSelected] = useState<VosTenantConfig | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<VosTenantConfig | null>(null);

  const [newName, setNewName] = useState("");
  const [newSlug, setNewSlug] = useState("");
  const [newTier, setNewTier] = useState<VosPlanTier>("starter");
  const [newLimit, setNewLimit] = useState(300);

  const loadTenants = useCallback(async () => {
    try {
      const res = await voiceOsApi.admin.listTenants(tierFilter ? { plan_tier: tierFilter } : undefined);
      setTenants(res.items);
    } catch (err) {
      pushToast({ kind: "error", title: "Failed to load tenants", message: err instanceof Error ? err.message : undefined });
    }
  }, [pushToast, tierFilter]);

  useEffect(() => {
    if (user?.is_super_admin) {
      void loadTenants();
    }
  }, [loadTenants, user]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await voiceOsApi.admin.createTenant({
        business_name: newName,
        slug: newSlug,
        plan_tier: newTier,
        monthly_minute_limit: newLimit,
      });
      pushToast({ kind: "success", title: "Tenant provisioned" });
      setShowCreate(false);
      setNewName("");
      setNewSlug("");
      await loadTenants();
    } catch (err) {
      pushToast({ kind: "error", title: "Create failed", message: err instanceof Error ? err.message : undefined });
    }
  };

  const handleSaveSelected = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    try {
      const updated = await voiceOsApi.admin.updateTenant(selected.tenant_id, {
        plan_tier: selected.plan_tier,
        monthly_minute_limit: selected.monthly_minute_limit,
        status: selected.status,
        active_mode: selected.active_mode,
        primary_voice_provider: selected.primary_voice_provider,
        human_fallback_phone_e164: selected.human_fallback_phone_e164 || undefined,
        stt_engine: selected.stt_engine,
        tts_engine: selected.tts_engine,
        voice_id: selected.voice_id,
        llm_model: selected.llm_model,
        enable_rnnoise: selected.enable_rnnoise,
        enable_silero_vad: selected.enable_silero_vad,
        custom_system_prompt: selected.custom_system_prompt || undefined,
      });
      setSelected(updated);
      pushToast({ kind: "success", title: "Tenant configuration saved" });
      await loadTenants();
    } catch (err) {
      pushToast({ kind: "error", title: "Update failed", message: err instanceof Error ? err.message : undefined });
    }
  };

  const filtered = tenants.filter(
    (t) =>
      t.business_name.toLowerCase().includes(query.toLowerCase()) ||
      t.slug.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Voice OS Tenants</h2>
          <p className="text-sm text-slate-600">Manage tiers, Open-Source vs Retell engine selection, STT/TTS, and minute quotas.</p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
        >
          <Plus className="h-4 w-4" />
          Add New Client
        </button>
      </div>

      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search tenant name or slug..."
            className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-2 text-sm"
          />
        </div>
        <select
          value={tierFilter}
          onChange={(e) => setTierFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Tiers</option>
          <option value="starter">Starter</option>
          <option value="growth">Growth</option>
          <option value="enterprise">Enterprise</option>
        </select>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Business</th>
              <th className="px-4 py-3">Plan</th>
              <th className="px-4 py-3">Engine</th>
              <th className="px-4 py-3">Minutes</th>
              <th className="px-4 py-3">Onboarding</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                  No matching tenants found.
                </td>
              </tr>
            ) : (
              filtered.map((t) => (
                <tr key={t.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3">
                    <p className="font-semibold text-slate-900">{t.business_name}</p>
                    <p className="text-xs text-slate-500">{t.slug}</p>
                  </td>
                  <td className="px-4 py-3 capitalize font-medium">{t.plan_tier}</td>
                  <td className="px-4 py-3">
                    <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
                      {t.primary_voice_provider}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {t.minutes_used} / {t.monthly_minute_limit}
                  </td>
                  <td className="px-4 py-3 capitalize text-xs">{t.onboarding_status}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button
                      type="button"
                      onClick={() => setSelected({ ...t })}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-semibold hover:bg-slate-100"
                    >
                      <SlidersHorizontal className="h-3.5 w-3.5" />
                      Configure
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeleteTarget(t)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form onSubmit={handleCreate} className="w-full max-w-md rounded-2xl bg-white p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold">Provision New Tenant</h3>
              <button type="button" onClick={() => setShowCreate(false)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <input
              type="text"
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Business Name"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              required
              pattern="^[a-z0-9][a-z0-9\-]{1,62}[a-z0-9]$"
              value={newSlug}
              onChange={(e) => setNewSlug(e.target.value)}
              placeholder="slug-lowercase"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="grid grid-cols-2 gap-3">
              <select
                value={newTier}
                onChange={(e) => setNewTier(e.target.value as VosPlanTier)}
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="starter">Starter</option>
                <option value="growth">Growth</option>
                <option value="enterprise">Enterprise</option>
              </select>
              <input
                type="number"
                value={newLimit}
                onChange={(e) => setNewLimit(Number(e.target.value))}
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button type="submit" className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white">
              Provision Tenant
            </button>
          </form>
        </div>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/50">
          <form
            onSubmit={handleSaveSelected}
            className="w-full max-w-lg bg-white h-full overflow-y-auto p-6 space-y-4 shadow-2xl"
          >
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="text-lg font-bold">{selected.business_name}</h3>
              <button type="button" onClick={() => setSelected(null)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <label className="text-xs font-semibold">
                Plan Tier
                <select
                  value={selected.plan_tier}
                  onChange={(e) => setSelected({ ...selected, plan_tier: e.target.value as VosPlanTier })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                >
                  <option value="starter">Starter</option>
                  <option value="growth">Growth</option>
                  <option value="enterprise">Enterprise</option>
                </select>
              </label>
              <label className="text-xs font-semibold">
                Minute Limit
                <input
                  type="number"
                  value={selected.monthly_minute_limit}
                  onChange={(e) => setSelected({ ...selected, monthly_minute_limit: Number(e.target.value) })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                />
              </label>
              <label className="text-xs font-semibold">
                STT Engine
                <select
                  value={selected.stt_engine}
                  onChange={(e) => setSelected({ ...selected, stt_engine: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                >
                  <option value="groq_whisper">Groq Whisper</option>
                  <option value="faster_whisper">Faster-Whisper (CPU)</option>
                </select>
              </label>
              <label className="text-xs font-semibold">
                TTS Engine
                <select
                  value={selected.tts_engine}
                  onChange={(e) => setSelected({ ...selected, tts_engine: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                >
                  <option value="kokoro">Kokoro-82M ONNX</option>
                  <option value="piper">Piper TTS</option>
                  <option value="edge_tts">Edge-TTS</option>
                  <option value="xtts">XTTS-v2 (GPU)</option>
                </select>
              </label>
            </div>
            <div className="flex gap-4 text-xs font-medium">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={selected.enable_rnnoise}
                  onChange={(e) => setSelected({ ...selected, enable_rnnoise: e.target.checked })}
                />
                RNNoise Denoiser
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={selected.enable_silero_vad}
                  onChange={(e) => setSelected({ ...selected, enable_silero_vad: e.target.checked })}
                />
                Silero VAD Barge-in
              </label>
            </div>
            <label className="block text-xs font-semibold">
              Custom System Prompt
              <textarea
                rows={5}
                value={selected.custom_system_prompt || ""}
                onChange={(e) => setSelected({ ...selected, custom_system_prompt: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs font-mono"
              />
            </label>
            <button type="submit" className="w-full rounded-xl bg-emerald-600 py-2.5 text-sm font-semibold text-white">
              Save Changes
            </button>
            <div className="pt-2 border-t border-slate-200">
              <AgentPromptSetupForm
                tenantConfig={selected}
                mode="admin"
                onSaved={async (compiledPrompt, updatedConfig) => {
                  setSelected({ ...updatedConfig, custom_system_prompt: compiledPrompt });
                  await loadTenants();
                }}
              />
            </div>
          </form>
        </div>
      )}

      <ConfirmDestructiveModal
        open={Boolean(deleteTarget)}
        title="Delete Voice OS Tenant"
        description={`Delete Voice OS configuration for "${deleteTarget?.business_name || ""}"? This removes call routing and prompts.`}
        confirmLabel="Delete Tenant"
        onClose={() => setDeleteTarget(null)}
        onConfirm={async (reason) => {
          if (!deleteTarget) return;
          await voiceOsApi.admin.deleteTenant(deleteTarget.tenant_id, reason);
          pushToast({ kind: "success", title: "Tenant deleted" });
          await loadTenants();
        }}
      />
    </div>
  );
}
