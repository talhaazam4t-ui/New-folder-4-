"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { Room, RoomEvent, Track } from "livekit-client";
import { Loader2, Mic, MicOff, Plus, Search, SlidersHorizontal, Trash2, X } from "lucide-react";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { ConfirmDestructiveModal } from "@/components/voice-os/modals/ConfirmDestructiveModal";
import { AgentPromptSetupForm } from "@/components/voice-os/prompts/AgentPromptSetupForm";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosPlanTier, VosTenantConfig } from "@/lib/voice-os/types";

export function VoiceOsTenantsSection() {
  const { pushToast } = useVosToast();
  const [tenants, setTenants] = useState<VosTenantConfig[]>([]);
  const [query, setQuery] = useState("");
  const [tierFilter, setTierFilter] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [selected, setSelected] = useState<VosTenantConfig | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<VosTenantConfig | null>(null);
  const [testingTenantId, setTestingTenantId] = useState<string | null>(null);
  const [testCallState, setTestCallState] = useState<"idle" | "connecting" | "live">("idle");
  const livekitRoomRef = useRef<Room | null>(null);
  const audioHostRef = useRef<HTMLDivElement | null>(null);

  const [newName, setNewName] = useState("");
  const [newSlug, setNewSlug] = useState("");
  const [newTier, setNewTier] = useState<VosPlanTier>("starter");
  const [newLimit, setNewLimit] = useState(300);

  const loadTenants = useCallback(async () => {
    try {
      const res = await voiceOsApi.admin.listTenants(tierFilter ? { plan_tier: tierFilter } : undefined);
      setTenants(res.items);
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Failed to load Voice OS tenants",
        message: err instanceof Error ? err.message : undefined,
      });
    }
  }, [pushToast, tierFilter]);

  useEffect(() => {
    void loadTenants();
  }, [loadTenants]);

  const stopTenantMicTest = useCallback(() => {
    if (livekitRoomRef.current) {
      void livekitRoomRef.current.disconnect();
      livekitRoomRef.current = null;
    }
    if (audioHostRef.current) {
      audioHostRef.current.innerHTML = "";
    }
    setTestingTenantId(null);
    setTestCallState("idle");
  }, []);

  useEffect(() => {
    return () => {
      stopTenantMicTest();
    };
  }, [stopTenantMicTest]);

  const handleToggleTenantMicTest = async (tenant: VosTenantConfig) => {
    if (testingTenantId === tenant.tenant_id && testCallState !== "idle") {
      stopTenantMicTest();
      pushToast({ kind: "info", title: `Ended test call for ${tenant.business_name}` });
      return;
    }
    stopTenantMicTest();
    setTestingTenantId(tenant.tenant_id);
    setTestCallState("connecting");
    try {
      const res = await voiceOsApi.admin.startTenantWebTestSession(tenant.tenant_id);
      const room = new Room({ adaptiveStream: true, dynacast: true });
      livekitRoomRef.current = room;
      room.on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind === Track.Kind.Audio && audioHostRef.current) {
          const el = track.attach();
          el.autoplay = true;
          audioHostRef.current.appendChild(el);
        }
      });
      room.on(RoomEvent.Disconnected, () => {
        setTestingTenantId(null);
        setTestCallState("idle");
      });
      await room.connect(res.livekit_url, res.token);
      await room.localParticipant.setMicrophoneEnabled(true);
      setTestCallState("live");
      pushToast({
        kind: "success",
        title: `Live Mic Connected: ${tenant.business_name}`,
        message: "Speak now as a caller to test this client's exact prompt ($0 cost).",
      });
    } catch (err) {
      stopTenantMicTest();
      pushToast({
        kind: "error",
        title: "Browser Mic Test Failed",
        message: err instanceof Error ? err.message : "Allow microphone permission and retry.",
      });
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await voiceOsApi.admin.createTenant({
        business_name: newName,
        slug: newSlug,
        plan_tier: newTier,
        monthly_minute_limit: newLimit,
      });
      pushToast({ kind: "success", title: "Voice OS tenant provisioned" });
      setShowCreate(false);
      setNewName("");
      setNewSlug("");
      await loadTenants();
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Create failed",
        message: err instanceof Error ? err.message : undefined,
      });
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
      pushToast({
        kind: "error",
        title: "Update failed",
        message: err instanceof Error ? err.message : undefined,
      });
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
          <h3 className="text-lg font-bold text-white">Voice OS Tenants &amp; Industry Prompts</h3>
          <p className="text-xs text-slate-400">
            Manage tiers, Open-Source vs Retell engine selection, STT/TTS, minute quotas, and industry prompts.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition"
        >
          <Plus className="h-4 w-4" />
          Add Voice OS Client
        </button>
      </div>

      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-slate-500 absolute left-3 top-2.5" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search tenant name or slug..."
            className="w-full rounded-lg border border-slate-800 bg-slate-950 text-white pl-9 pr-3 py-2 text-sm placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
          />
        </div>
        <select
          value={tierFilter}
          onChange={(e) => setTierFilter(e.target.value)}
          className="rounded-lg border border-slate-800 bg-slate-950 text-slate-200 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
        >
          <option value="">All Tiers</option>
          <option value="starter">Starter</option>
          <option value="growth">Growth</option>
          <option value="enterprise">Enterprise</option>
        </select>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-950 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-900/70 border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Business</th>
              <th className="px-4 py-3">Plan</th>
              <th className="px-4 py-3">Engine</th>
              <th className="px-4 py-3">Minutes</th>
              <th className="px-4 py-3">Onboarding</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-500 text-xs">
                  No matching Voice OS tenants found.
                </td>
              </tr>
            ) : (
              filtered.map((t) => (
                <tr key={t.id} className="hover:bg-slate-900/50">
                  <td className="px-4 py-3">
                    <p className="font-semibold text-white">{t.business_name}</p>
                    <p className="text-xs text-slate-400">{t.slug}</p>
                  </td>
                  <td className="px-4 py-3 capitalize font-medium text-slate-200">{t.plan_tier}</td>
                  <td className="px-4 py-3">
                    <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-xs font-semibold text-emerald-300">
                      {t.primary_voice_provider}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-300">
                    {t.minutes_used} / {t.monthly_minute_limit}
                  </td>
                  <td className="px-4 py-3 capitalize text-xs text-slate-300">{t.onboarding_status}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button
                      type="button"
                      onClick={() => void handleToggleTenantMicTest(t)}
                      className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                        testingTenantId === t.tenant_id && testCallState === "live"
                          ? "bg-red-600 text-white hover:bg-red-500"
                          : "border border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-600 hover:text-white"
                      }`}
                    >
                      {testingTenantId === t.tenant_id && testCallState === "connecting" ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : testingTenantId === t.tenant_id && testCallState === "live" ? (
                        <MicOff className="h-3.5 w-3.5" />
                      ) : (
                        <Mic className="h-3.5 w-3.5" />
                      )}
                      {testingTenantId === t.tenant_id && testCallState === "live"
                        ? "End Call"
                        : testingTenantId === t.tenant_id && testCallState === "connecting"
                        ? "Connecting..."
                        : "Test Mic"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelected({ ...t })}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs font-semibold text-slate-200 hover:bg-slate-800"
                    >
                      <SlidersHorizontal className="h-3.5 w-3.5" />
                      Configure
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeleteTarget(t)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-xs font-semibold text-rose-300 hover:bg-rose-500/20"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
        <div ref={audioHostRef} className="hidden" />
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4">
          <form
            onSubmit={handleCreate}
            className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-950 p-6 space-y-4 shadow-2xl text-slate-100"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-white">Provision New Voice OS Tenant</h3>
              <button type="button" onClick={() => setShowCreate(false)}>
                <X className="h-5 w-5 text-slate-400 hover:text-white" />
              </button>
            </div>
            <input
              type="text"
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Business Name"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <input
              type="text"
              required
              pattern="^[a-z0-9][a-z0-9\-]{1,62}[a-z0-9]$"
              value={newSlug}
              onChange={(e) => setNewSlug(e.target.value)}
              placeholder="slug-lowercase"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <div className="grid grid-cols-2 gap-3">
              <select
                value={newTier}
                onChange={(e) => setNewTier(e.target.value as VosPlanTier)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              >
                <option value="starter">Starter</option>
                <option value="growth">Growth</option>
                <option value="enterprise">Enterprise</option>
              </select>
              <input
                type="number"
                value={newLimit}
                onChange={(e) => setNewLimit(Number(e.target.value))}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-emerald-600 py-2.5 text-sm font-semibold text-white hover:bg-emerald-500"
            >
              Provision Tenant
            </button>
          </form>
        </div>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/70">
          <form
            onSubmit={handleSaveSelected}
            className="w-full max-w-lg bg-slate-950 border-l border-slate-800 h-full overflow-y-auto p-6 space-y-4 shadow-2xl text-slate-100"
          >
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-lg font-bold text-white">{selected.business_name}</h3>
              <button type="button" onClick={() => setSelected(null)}>
                <X className="h-5 w-5 text-slate-400 hover:text-white" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <label className="text-xs font-semibold text-slate-300">
                Plan Tier
                <select
                  value={selected.plan_tier}
                  onChange={(e) => setSelected({ ...selected, plan_tier: e.target.value as VosPlanTier })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm text-white"
                >
                  <option value="starter">Starter</option>
                  <option value="growth">Growth</option>
                  <option value="enterprise">Enterprise</option>
                </select>
              </label>
              <label className="text-xs font-semibold text-slate-300">
                Minute Limit
                <input
                  type="number"
                  value={selected.monthly_minute_limit}
                  onChange={(e) => setSelected({ ...selected, monthly_minute_limit: Number(e.target.value) })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm text-white"
                />
              </label>
              <label className="text-xs font-semibold text-slate-300">
                STT Engine
                <select
                  value={selected.stt_engine}
                  onChange={(e) => setSelected({ ...selected, stt_engine: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm text-white"
                >
                  <option value="groq_whisper">Groq Whisper</option>
                  <option value="faster_whisper">Faster-Whisper (CPU)</option>
                </select>
              </label>
              <label className="text-xs font-semibold text-slate-300">
                TTS Engine
                <select
                  value={selected.tts_engine}
                  onChange={(e) => setSelected({ ...selected, tts_engine: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm text-white"
                >
                  <option value="piper">Piper TTS (Fast)</option>
                  <option value="kokoro">Kokoro-82M ONNX</option>
                  <option value="edge_tts">Edge-TTS</option>
                  <option value="xtts">XTTS-v2 (GPU)</option>
                </select>
              </label>
            </div>
            <div className="flex gap-4 text-xs font-medium text-slate-300">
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
            <div className="space-y-1.5">
              <label
                htmlFor="admin_human_fallback_phone_e164"
                className="block text-xs font-semibold text-slate-300"
              >
                Emergency / Deal-Done / Human Fallback Phone (E.164)
              </label>
              <input
                id="admin_human_fallback_phone_e164"
                type="tel"
                inputMode="tel"
                placeholder="+15125550199"
                value={selected.human_fallback_phone_e164 || ""}
                onChange={(e) =>
                  setSelected({ ...selected, human_fallback_phone_e164: e.target.value })
                }
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
              />
              <p className="text-[11px] text-slate-400">
                Client ka apna number jahan AI Receptionist emergency, deal done, ya human handoff par call transfer karega (e.g.{" "}
                <span className="font-mono text-emerald-400">+15125550199</span>).
              </p>
            </div>
            <label className="block text-xs font-semibold text-slate-300">
              Custom System Prompt
              <textarea
                rows={5}
                value={selected.custom_system_prompt || ""}
                onChange={(e) => setSelected({ ...selected, custom_system_prompt: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-mono text-slate-100"
              />
            </label>
            <button
              type="submit"
              className="w-full rounded-lg bg-emerald-600 py-2.5 text-sm font-semibold text-white hover:bg-emerald-500"
            >
              Save Changes
            </button>
            <div className="rounded-xl bg-white p-4 text-slate-900">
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
