"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Headphones, Mic, PhoneCall, Sparkles, Wrench } from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { BusinessHoursEditor } from "@/components/voice-os/forms/BusinessHoursEditor";
import { FaqsEditor } from "@/components/voice-os/forms/FaqsEditor";
import { ServicesEditor } from "@/components/voice-os/forms/ServicesEditor";
import { LiveCallConsole } from "@/components/voice-os/voice/LiveCallConsole";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosDaySchedule, VosFaqItem, VosOnboardingSession, VosServiceItem } from "@/lib/voice-os/types";

const INTERVIEW_STAGES = [
  "greeting",
  "identity",
  "hours",
  "services",
  "faqs",
  "booking",
  "fallback_voice",
  "tier_activation",
  "confirmation",
  "completed",
];

export default function VoiceOsOnboardingPage() {
  const { tenantConfig, refresh } = useVoiceOsAuth();
  const { pushToast } = useVosToast();

  const [phone, setPhone] = useState("+14155550100");
  const [consent, setConsent] = useState(false);
  const [mode, setMode] = useState<"ai_call" | "human_call" | "manual_form">("ai_call");
  const [sessions, setSessions] = useState<VosOnboardingSession[]>([]);
  const [starting, setStarting] = useState(false);
  const [webVoiceSession, setWebVoiceSession] = useState<{
    token: string;
    roomName: string;
    livekitUrl: string;
  } | null>(null);

  // Manual form state
  const [businessName, setBusinessName] = useState("");
  const [greeting, setGreeting] = useState("");
  const [timezone, setTimezone] = useState("America/New_York");
  const [hours, setHours] = useState<Record<string, VosDaySchedule>>({
    monday: { open: "09:00", close: "17:00", closed: false },
    tuesday: { open: "09:00", close: "17:00", closed: false },
    wednesday: { open: "09:00", close: "17:00", closed: false },
    thursday: { open: "09:00", close: "17:00", closed: false },
    friday: { open: "09:00", close: "17:00", closed: false },
    saturday: { open: "09:00", close: "17:00", closed: true },
    sunday: { open: "09:00", close: "17:00", closed: true },
  });
  const [services, setServices] = useState<VosServiceItem[]>([{ name: "Consultation", price: "Free", description: "" }]);
  const [faqs, setFaqs] = useState<VosFaqItem[]>([]);

  const loadSessions = useCallback(async () => {
    try {
      const res = await voiceOsApi.onboarding.listSessions();
      setSessions(res.items);
    } catch {
      // Ignore initial empty state
    }
  }, []);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  useEffect(() => {
    if (!tenantConfig) return;
    setBusinessName(tenantConfig.business_name || "");
    setGreeting(tenantConfig.greeting_message || "");
    setTimezone(tenantConfig.timezone || "America/New_York");
    if (tenantConfig.business_hours && Object.keys(tenantConfig.business_hours).length > 0) {
      setHours(tenantConfig.business_hours);
    }
    if (tenantConfig.services && tenantConfig.services.length > 0) {
      setServices(tenantConfig.services);
    }
    if (tenantConfig.faqs) {
      setFaqs(tenantConfig.faqs);
    }
  }, [tenantConfig]);

  const activeSession = sessions[0] || null;
  const isPolling = Boolean(
    webVoiceSession ||
      (activeSession && (activeSession.status === "scheduled" || activeSession.status === "in_progress"))
  );

  useEffect(() => {
    if (!isPolling) return;
    const timer = setInterval(() => void loadSessions(), 4000);
    return () => clearInterval(timer);
  }, [isPolling, loadSessions]);

  const handleStartBrowserVoice = async () => {
    setStarting(true);
    try {
      const res = await voiceOsApi.onboarding.startWebSession({
        target_phone_e164: phone.trim() || undefined,
      });
      setWebVoiceSession({
        token: res.token,
        roomName: res.room_name,
        livekitUrl: res.livekit_url,
      });
      pushToast({
        kind: "success",
        title: "Browser AI Onboarding Connected",
        message: "Allow microphone access and say hello to start setup.",
      });
      await loadSessions();
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Failed to start browser voice onboarding",
        message: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setStarting(false);
    }
  };

  const handleStartCall = async (selectedMode: "ai_call" | "human_call") => {
    if (!consent) {
      pushToast({ kind: "error", title: "Consent Required", message: "Please confirm call consent before dialing." });
      return;
    }
    setStarting(true);
    try {
      const res = await voiceOsApi.onboarding.start({
        requested_mode: selectedMode,
        target_phone_e164: phone.trim(),
        auto_apply_to_profile: true,
        consent_confirmed: true,
      });
      pushToast({
        kind: "success",
        title: selectedMode === "ai_call" ? "AI Onboarding Call Queued" : "Human Representative Notified",
        message: `Target phone: ${res.session.target_phone_e164}`,
      });
      await loadSessions();
    } catch (err) {
      pushToast({ kind: "error", title: "Failed to start onboarding", message: err instanceof Error ? err.message : undefined });
    } finally {
      setStarting(false);
    }
  };

  const handleSaveManual = async (e: React.FormEvent) => {
    e.preventDefault();
    setStarting(true);
    try {
      await voiceOsApi.client.updateSettings({
        business_name: businessName,
        greeting_message: greeting,
        timezone,
        business_hours: hours,
        services: services.filter((s) => s.name.trim().length > 0),
        faqs: faqs.filter((f) => f.question.trim().length > 0 && f.answer.trim().length > 0),
      });
      pushToast({ kind: "success", title: "Business profile saved" });
      await refresh();
    } catch (err) {
      pushToast({ kind: "error", title: "Save failed", message: err instanceof Error ? err.message : undefined });
    } finally {
      setStarting(false);
    }
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-800">
          <Sparkles className="h-3.5 w-3.5" />
          Powered by Open-Source Voice Agent
        </span>
        <h2 className="mt-2 text-2xl font-bold text-slate-900">Voice OS Receptionist Setup</h2>
        <p className="text-sm text-slate-600">
          Talk to our AI Onboarding Specialist directly in your browser ($0/min worldwide), request a phone callback, or configure manually.
        </p>
      </div>

      {/* Primary Free Worldwide Option: Talk to AI Onboarding Agent in Browser */}
      <div className="rounded-2xl border border-emerald-200 bg-gradient-to-r from-emerald-50 to-teal-50 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <Mic className="h-4 w-4 text-emerald-700" />
              <h3 className="text-base font-bold text-slate-900">
                Talk to AI Onboarding Agent in Browser ($0 / Worldwide)
              </h3>
            </div>
            <p className="text-xs text-slate-600">
              Speak directly using your microphone. The AI explains all TeloxTech services, collects your business hours, services &amp; FAQs, and saves everything automatically.
            </p>
          </div>
          <button
            type="button"
            disabled={starting || Boolean(webVoiceSession)}
            onClick={() => void handleStartBrowserVoice()}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 transition"
          >
            <Mic className="h-4 w-4" />
            {webVoiceSession ? "Voice Session Active" : starting ? "Connecting..." : "Start Voice Onboarding in Browser"}
          </button>
        </div>

        {webVoiceSession && (
          <LiveCallConsole
            mode="ai_session"
            title="TeloxTech AI Onboarding Assistant (Speak to Start)"
            token={webVoiceSession.token}
            roomName={webVoiceSession.roomName}
            livekitUrl={webVoiceSession.livekitUrl}
            onDisconnect={() => {
              setWebVoiceSession(null);
              void Promise.all([loadSessions(), refresh()]);
            }}
          />
        )}
      </div>

      {/* Contact phone + 3 setup modes */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-xs font-semibold text-slate-700">
            Best Phone Number (E.164 format)
            <input
              type="text"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+14155550100"
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
            />
          </label>
          <div className="flex items-end">
            <label className="flex items-start gap-2 text-xs text-slate-600 cursor-pointer">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-emerald-600"
              />
              <span>I consent to receive an automated or live representative onboarding phone call at this number.</span>
            </label>
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <button
            type="button"
            onClick={() => setMode("ai_call")}
            className={`text-left rounded-2xl border p-4 transition ${
              mode === "ai_call" ? "border-emerald-500 bg-emerald-50/70" : "border-slate-200 hover:bg-slate-50"
            }`}
          >
            <PhoneCall className="h-5 w-5 text-emerald-600" />
            <h3 className="mt-2 font-bold text-sm text-slate-900">AI Voice Onboarding Call (Default)</h3>
            <p className="mt-1 text-xs text-slate-600">Our open-source AI interviews you and builds your receptionist automatically.</p>
          </button>

          <button
            type="button"
            onClick={() => setMode("human_call")}
            className={`text-left rounded-2xl border p-4 transition ${
              mode === "human_call" ? "border-blue-500 bg-blue-50/70" : "border-slate-200 hover:bg-slate-50"
            }`}
          >
            <Headphones className="h-5 w-5 text-blue-600" />
            <h3 className="mt-2 font-bold text-sm text-slate-900">Talk to a Human Representative</h3>
            <p className="mt-1 text-xs text-slate-600">Place your account in the live specialist queue for a guided setup call.</p>
          </button>

          <button
            type="button"
            onClick={() => setMode("manual_form")}
            className={`text-left rounded-2xl border p-4 transition ${
              mode === "manual_form" ? "border-slate-900 bg-slate-100" : "border-slate-200 hover:bg-slate-50"
            }`}
          >
            <Wrench className="h-5 w-5 text-slate-700" />
            <h3 className="mt-2 font-bold text-sm text-slate-900">Fill Manual Setup Form</h3>
            <p className="mt-1 text-xs text-slate-600">Configure operating hours, services, FAQs, and open-source calendar directly.</p>
          </button>
        </div>

        {mode !== "manual_form" && (
          <button
            type="button"
            disabled={starting}
            onClick={() => void handleStartCall(mode)}
            className="rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
          >
            {starting ? "Starting..." : mode === "ai_call" ? "Call Me with AI Onboarding Agent" : "Request Human Onboarding Call"}
          </button>
        )}
      </div>

      {activeSession && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Latest Session Status</h3>
              <p className="text-xs text-slate-500">
                Mode: {activeSession.requested_mode} • Status: <span className="font-semibold capitalize">{activeSession.status}</span>
              </p>
            </div>
            {activeSession.status === "awaiting_review" && (
              <button
                type="button"
                onClick={async () => {
                  await voiceOsApi.onboarding.applySession(activeSession.id);
                  pushToast({ kind: "success", title: "AI Receptionist Activated" });
                  await Promise.all([loadSessions(), refresh()]);
                }}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white"
              >
                <CheckCircle2 className="h-4 w-4" />
                Approve & Activate My AI Receptionist
              </button>
            )}
          </div>

          <div className="flex flex-wrap gap-1.5">
            {INTERVIEW_STAGES.map((stage) => {
              const reached =
                INTERVIEW_STAGES.indexOf(stage) <= INTERVIEW_STAGES.indexOf(activeSession.current_stage || "greeting");
              return (
                <span
                  key={stage}
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize ${
                    reached ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-500"
                  }`}
                >
                  {stage.replace("_", " ")}
                </span>
              );
            })}
          </div>

          {activeSession.validation_errors && activeSession.validation_errors.length > 0 && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 space-y-1">
              <div className="flex items-center gap-1.5 font-bold">
                <AlertTriangle className="h-4 w-4" />
                Fields Requiring Review
              </div>
              {activeSession.validation_errors.map((err, i) => (
                <p key={i}>• {err}</p>
              ))}
            </div>
          )}
        </div>
      )}

      {mode === "manual_form" && (
        <form onSubmit={handleSaveManual} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-5">
          <h3 className="text-base font-bold text-slate-900">Manual Business Configuration</h3>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="text-xs font-semibold">
              Business Name
              <input
                type="text"
                required
                value={businessName}
                onChange={(e) => setBusinessName(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </label>
            <label className="text-xs font-semibold">
              Timezone (IANA)
              <input
                type="text"
                required
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </label>
          </div>
          <label className="block text-xs font-semibold">
            Opening Greeting (TCPA Recording Disclosure)
            <textarea
              rows={2}
              value={greeting}
              onChange={(e) => setGreeting(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
          <div>
            <p className="text-xs font-semibold text-slate-700 mb-2">Business Hours</p>
            <BusinessHoursEditor value={hours} onChange={setHours} />
          </div>
          <div>
            <p className="text-xs font-semibold text-slate-700 mb-2">Services & Pricing</p>
            <ServicesEditor value={services} onChange={setServices} />
          </div>
          <div>
            <p className="text-xs font-semibold text-slate-700 mb-2">FAQs</p>
            <FaqsEditor value={faqs} onChange={setFaqs} />
          </div>
          <button
            type="submit"
            disabled={starting}
            className="rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white"
          >
            Save Manual Configuration
          </button>
        </form>
      )}
    </div>
  );
}
