"use client";

import React, { useEffect, useState } from "react";
import { Copy, Save } from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { BusinessHoursEditor } from "@/components/voice-os/forms/BusinessHoursEditor";
import { FaqsEditor } from "@/components/voice-os/forms/FaqsEditor";
import { ServicesEditor } from "@/components/voice-os/forms/ServicesEditor";
import { AgentPromptSetupForm } from "@/components/voice-os/prompts/AgentPromptSetupForm";
import { InboundPromptBoxBuilder } from "@/components/voice-os/InboundPromptBoxBuilder";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosTenantConfig } from "@/lib/voice-os/types";

type TabKey = "business" | "prompt" | "services" | "audio" | "booking";

export default function VoiceOsClientSettingsPage() {
  const { tenantConfig, refresh } = useVoiceOsAuth();
  const { pushToast } = useVosToast();
  const [tab, setTab] = useState<TabKey>("business");
  const [draft, setDraft] = useState<VosTenantConfig | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (tenantConfig) {
      setDraft({ ...tenantConfig });
    }
  }, [tenantConfig]);

  if (!draft) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Loading business settings...
      </div>
    );
  }

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await voiceOsApi.client.updateSettings({
        business_name: draft.business_name,
        timezone: draft.timezone,
        language: draft.language,
        human_fallback_phone_e164: draft.human_fallback_phone_e164 || undefined,
        business_hours: draft.business_hours,
        services: draft.services,
        faqs: draft.faqs,
        greeting_message: draft.greeting_message || undefined,
        enable_rnnoise: draft.enable_rnnoise,
        enable_silero_vad: draft.enable_silero_vad,
        booking_enabled: draft.booking_enabled,
        booking_slot_duration_minutes: draft.booking_slot_duration_minutes,
        booking_buffer_minutes: draft.booking_buffer_minutes,
        booking_max_advance_days: draft.booking_max_advance_days,
        caldav_enabled: draft.caldav_enabled,
        caldav_calendar_url: draft.caldav_calendar_url || undefined,
        caldav_username: draft.caldav_username || undefined,
      });
      pushToast({ kind: "success", title: "Settings updated" });
      await refresh();
    } catch (err) {
      pushToast({ kind: "error", title: "Failed to save", message: err instanceof Error ? err.message : undefined });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5 max-w-4xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Business Profile & Open-Source Settings</h2>
          <p className="text-xs text-slate-500 mt-1">
            Plan: <span className="font-semibold capitalize">{draft.plan_tier}</span> • Monthly Limit:{" "}
            <span className="font-semibold">{draft.monthly_minute_limit} mins</span>
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {(
          [
            ["business", "Business Info & Hours"],
            ["prompt", "Agent Prompt Setup"],
            ["services", "Services & FAQs"],
            ["audio", "Voice & Audio Quality"],
            ["booking", "Open-Source Calendar & CalDAV"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`rounded-xl px-3.5 py-2 text-xs font-semibold ${
              tab === key ? "bg-slate-900 text-white" : "bg-white border border-slate-200 text-slate-700"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "prompt" ? (
        <div className="space-y-6">
          <InboundPromptBoxBuilder mode="client" />
          <AgentPromptSetupForm
            tenantConfig={draft}
            mode="client"
            onSaved={async (compiledPrompt, updatedConfig) => {
              setDraft({ ...updatedConfig, custom_system_prompt: compiledPrompt });
              await refresh();
            }}
          />
        </div>
      ) : (
        <form onSubmit={handleSave} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-5">
        {tab === "business" && (
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="text-xs font-semibold">
                Business Name
                <input
                  type="text"
                  value={draft.business_name}
                  onChange={(e) => setDraft({ ...draft, business_name: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </label>
              <label className="text-xs font-semibold">
                Timezone (IANA)
                <input
                  type="text"
                  value={draft.timezone}
                  onChange={(e) => setDraft({ ...draft, timezone: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </label>
              <label className="text-xs font-semibold">
                Language Code
                <input
                  type="text"
                  value={draft.language}
                  onChange={(e) => setDraft({ ...draft, language: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </label>
              <label className="text-xs font-semibold">
                Human Fallback Phone (E.164)
                <input
                  type="text"
                  value={draft.human_fallback_phone_e164 || ""}
                  onChange={(e) => setDraft({ ...draft, human_fallback_phone_e164: e.target.value })}
                  placeholder="+14155550199"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
                />
              </label>
            </div>
            <div>
              <p className="text-xs font-semibold mb-2">Weekly Operating Hours</p>
              <BusinessHoursEditor
                value={draft.business_hours || {}}
                onChange={(next) => setDraft({ ...draft, business_hours: next })}
              />
            </div>
          </div>
        )}

        {tab === "services" && (
          <div className="space-y-5">
            <label className="block text-xs font-semibold">
              Opening Greeting & Recording Disclosure
              <textarea
                rows={2}
                value={draft.greeting_message || ""}
                onChange={(e) => setDraft({ ...draft, greeting_message: e.target.value })}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </label>
            <div>
              <p className="text-xs font-semibold mb-2">Services & Starting Prices</p>
              <ServicesEditor
                value={draft.services || []}
                onChange={(next) => setDraft({ ...draft, services: next })}
              />
            </div>
            <div>
              <p className="text-xs font-semibold mb-2">Frequently Asked Questions</p>
              <FaqsEditor value={draft.faqs || []} onChange={(next) => setDraft({ ...draft, faqs: next })} />
            </div>
          </div>
        )}

        {tab === "audio" && (
          <div className="space-y-4">
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 text-xs text-slate-600">
              Active Engine: <span className="font-semibold text-slate-900">{draft.primary_voice_provider}</span> (STT:{" "}
              {draft.stt_engine}, TTS: {draft.tts_engine})
            </div>
            <label className="flex items-center gap-3 text-sm font-medium cursor-pointer">
              <input
                type="checkbox"
                checked={draft.enable_rnnoise}
                onChange={(e) => setDraft({ ...draft, enable_rnnoise: e.target.checked })}
                className="h-4 w-4 rounded"
              />
              Enable RNNoise Background Noise Cancellation
            </label>
            <label className="flex items-center gap-3 text-sm font-medium cursor-pointer">
              <input
                type="checkbox"
                checked={draft.enable_silero_vad}
                onChange={(e) => setDraft({ ...draft, enable_silero_vad: e.target.checked })}
                className="h-4 w-4 rounded"
              />
              Enable Silero VAD Real-Time Barge-in / Interruption
            </label>
          </div>
        )}

        {tab === "booking" && (
          <div className="space-y-4">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
              Engine: <span className="font-bold">100% Open-Source Native Calendar</span> (PostgreSQL GIST double-booking protection + RFC-5545 .ics + optional Radicale CalDAV).
            </div>
            <label className="flex items-center gap-2 text-sm font-medium">
              <input
                type="checkbox"
                checked={draft.booking_enabled}
                onChange={(e) => setDraft({ ...draft, booking_enabled: e.target.checked })}
              />
              Allow AI Receptionist to Book Appointments
            </label>
            <div className="grid gap-4 sm:grid-cols-3">
              <label className="text-xs font-semibold">
                Slot Duration (mins)
                <select
                  value={draft.booking_slot_duration_minutes}
                  onChange={(e) => setDraft({ ...draft, booking_slot_duration_minutes: Number(e.target.value) })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value={15}>15 minutes</option>
                  <option value={30}>30 minutes</option>
                  <option value={45}>45 minutes</option>
                  <option value={60}>60 minutes</option>
                </select>
              </label>
              <label className="text-xs font-semibold">
                Buffer (mins)
                <input
                  type="number"
                  value={draft.booking_buffer_minutes}
                  onChange={(e) => setDraft({ ...draft, booking_buffer_minutes: Number(e.target.value) })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </label>
              <label className="text-xs font-semibold">
                Max Advance (days)
                <input
                  type="number"
                  value={draft.booking_max_advance_days}
                  onChange={(e) => setDraft({ ...draft, booking_max_advance_days: Number(e.target.value) })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </label>
            </div>
            <label className="flex items-center gap-2 text-sm font-medium pt-2">
              <input
                type="checkbox"
                checked={draft.caldav_enabled}
                onChange={(e) => setDraft({ ...draft, caldav_enabled: e.target.checked })}
              />
              Enable Radicale Self-Hosted CalDAV Sync
            </label>
            {draft.caldav_enabled && (
              <div className="grid gap-3 sm:grid-cols-2">
                <input
                  type="text"
                  value={draft.caldav_calendar_url || ""}
                  onChange={(e) => setDraft({ ...draft, caldav_calendar_url: e.target.value })}
                  placeholder="https://cal.yourdomain.com/user/calendar/"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  type="text"
                  value={draft.caldav_username || ""}
                  onChange={(e) => setDraft({ ...draft, caldav_username: e.target.value })}
                  placeholder="CalDAV Username"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            )}
            <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs">
              <span className="truncate font-mono text-slate-700">{voiceOsApi.appointments.feedUrl()}</span>
              <button
                type="button"
                onClick={() => {
                  void navigator.clipboard.writeText(voiceOsApi.appointments.feedUrl());
                  pushToast({ kind: "info", title: "iCal feed URL copied" });
                }}
                className="ml-2 inline-flex items-center gap-1 font-semibold text-slate-700 hover:text-slate-900"
              >
                <Copy className="h-3.5 w-3.5" />
                Copy .ics Feed
              </button>
            </div>
          </div>
        )}

        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
        >
          <Save className="h-4 w-4" />
          {saving ? "Saving..." : "Save Configuration"}
        </button>
        </form>
      )}
    </div>
  );
}
