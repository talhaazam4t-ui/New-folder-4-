"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Calendar, CreditCard, Mic, PhoneCall, Radio, Settings, Sparkles, Target, BarChart3 } from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { LiveCallConsole } from "@/components/voice-os/voice/LiveCallConsole";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosAgentMode, VosCall } from "@/lib/voice-os/types";

export default function VoiceOsClientHomePage() {
  const { tenantConfig, phoneNumbers, refresh } = useVoiceOsAuth();
  const { pushToast } = useVosToast();
  const [calls, setCalls] = useState<VosCall[]>([]);
  const [liveTakeover, setLiveTakeover] = useState<{
    token: string;
    roomName: string;
    livekitUrl?: string;
    mode?: "takeover" | "ai_session";
    title?: string;
  } | null>(null);
  const [startingTest, setStartingTest] = useState(false);

  const loadCalls = useCallback(async () => {
    try {
      const res = await voiceOsApi.client.listCalls(10);
      setCalls(res.items);
    } catch {
      // Initial unprovisioned tenant state
    }
  }, []);

  useEffect(() => {
    void loadCalls();
  }, [loadCalls]);

  const activeCall = calls.find((c) => c.status === "in_progress") || null;

  const handleModeSwitch = async (mode: VosAgentMode) => {
    try {
      await voiceOsApi.client.toggleMode(mode);
      pushToast({ kind: "success", title: `Switched mode to ${mode.replace("_", " ")}` });
      await refresh();
    } catch (err) {
      pushToast({ kind: "error", title: "Mode toggle failed", message: err instanceof Error ? err.message : undefined });
    }
  };

  if (!tenantConfig) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center space-y-3">
        <h2 className="text-lg font-bold text-slate-900">Voice OS Not Provisioned Yet</h2>
        <p className="text-sm text-slate-600">Select a tenant workspace or ask your administrator to initialize Voice OS.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Quick Managing Bar */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-bold text-slate-900">{tenantConfig.business_name}</h2>
            <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[10px] font-bold uppercase text-emerald-800">
              {tenantConfig.plan_tier}
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            Open-Source Voice OS • {Number(tenantConfig.minutes_used || 0).toFixed(1)} / {tenantConfig.monthly_minute_limit} mins used
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={startingTest}
            onClick={async () => {
              setStartingTest(true);
              try {
                const res = await voiceOsApi.client.startWebTestSession();
                setLiveTakeover({
                  token: res.token,
                  roomName: res.room_name,
                  livekitUrl: res.livekit_url,
                  mode: "ai_session",
                  title: `Live Browser Test — ${tenantConfig.business_name} AI Receptionist`,
                });
                pushToast({
                  kind: "success",
                  title: "Browser AI Test Call Connected",
                  message: "Speak into your microphone to test your AI Receptionist.",
                });
              } catch (err) {
                pushToast({
                  kind: "error",
                  title: "Failed to start browser test",
                  message: err instanceof Error ? err.message : undefined,
                });
              } finally {
                setStartingTest(false);
              }
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-60 transition"
          >
            <Mic className="h-3.5 w-3.5 text-emerald-400" />
            <span>{startingTest ? "Connecting..." : "Test AI Receptionist Live (Browser Mic)"}</span>
          </button>
          <Link
            href="/voice-os/onboarding"
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>AI Onboarding Call</span>
          </Link>
          <Link
            href="/voice-os/client/settings"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 transition"
          >
            <Settings className="h-3.5 w-3.5" />
            <span>Voice, Greeting &amp; Hours</span>
          </Link>
          <Link
            href="/voice-os/client/appointments"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
          >
            <Calendar className="h-3.5 w-3.5 text-emerald-600" />
            <span>Appointments</span>
          </Link>
          <Link
            href="/voice-os/client/calls"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
          >
            <PhoneCall className="h-3.5 w-3.5 text-blue-600" />
            <span>Call Logs</span>
          </Link>
          {tenantConfig.crm_dashboard_enabled && (
            <Link
              href="/voice-os/client/analytics"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
            >
              <BarChart3 className="h-3.5 w-3.5 text-violet-600" />
              <span>Analytics</span>
            </Link>
          )}
          {tenantConfig.payment_links_enabled && (
            <Link
              href="/voice-os/client/payments"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
            >
              <CreditCard className="h-3.5 w-3.5 text-amber-600" />
              <span>Payment Links</span>
            </Link>
          )}
          {tenantConfig.lead_gen_enabled && (
            <Link
              href="/voice-os/client/leads"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
            >
              <Target className="h-3.5 w-3.5 text-rose-600" />
              <span>Lead Hunter</span>
            </Link>
          )}
        </div>
      </div>

      {tenantConfig.onboarding_status !== "completed" && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Sparkles className="h-5 w-5 text-emerald-700 shrink-0" />
            <div>
              <p className="text-sm font-bold text-emerald-950">Finish Open-Source Voice Onboarding</p>
              <p className="text-xs text-emerald-800">
                Current status: {tenantConfig.onboarding_status}. Let our AI Onboarding Agent set up your receptionist in 2 minutes.
              </p>
            </div>
          </div>
          <Link href="/voice-os/onboarding" className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white">
            Open Onboarding Wizard
          </Link>
        </div>
      )}

      {activeCall && (
        <div className="rounded-2xl border border-rose-300 bg-rose-50 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Radio className="h-5 w-5 text-rose-600 animate-pulse" />
            <div>
              <p className="text-sm font-bold text-rose-950">Live Call In Progress — {activeCall.caller_e164}</p>
              <p className="text-xs text-rose-800">Room: {activeCall.livekit_room_name || "SIP Bridged"}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={async () => {
              const tk = await voiceOsApi.client.takeoverToken(activeCall.id);
              setLiveTakeover({ token: tk.token, roomName: tk.room_name });
            }}
            className="rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white"
          >
            Join & Take Over Call
          </button>
        </div>
      )}

      {liveTakeover && (
        <LiveCallConsole
          token={liveTakeover.token}
          roomName={liveTakeover.roomName}
          livekitUrl={liveTakeover.livekitUrl}
          mode={liveTakeover.mode || "takeover"}
          title={liveTakeover.title}
          onDisconnect={() => {
            setLiveTakeover(null);
            void loadCalls();
          }}
        />
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-3">
          <h3 className="text-sm font-bold text-slate-900">AI vs Human Routing Mode</h3>
          <p className="text-xs text-slate-500">Control whether incoming calls go to AI Agent, Hybrid transfer, or direct Human forwarding.</p>
          <div className="grid grid-cols-3 gap-2">
            {(["ai_agent", "hybrid", "human_rep"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => void handleModeSwitch(mode)}
                className={`rounded-xl py-2 text-xs font-semibold capitalize border transition ${
                  tenantConfig.active_mode === mode
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                }`}
              >
                {mode.replace("_", " ")}
              </button>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-2">
          <h3 className="text-sm font-bold text-slate-900">Active Phone Line & Engine</h3>
          <p className="text-sm font-mono font-semibold text-slate-900">
            {phoneNumbers[0]?.e164_number || "No DID Assigned Yet"}
          </p>
          <p className="text-xs text-slate-600">
            Voice Provider: <span className="font-semibold">{tenantConfig.primary_voice_provider}</span> • Calendar:{" "}
            <span className="font-semibold">Native Open-Source (.ics / CalDAV)</span>
          </p>
          <p className="text-xs text-slate-500">
            RNNoise: {tenantConfig.enable_rnnoise ? "Enabled" : "Off"} • Silero VAD Barge-in:{" "}
            {tenantConfig.enable_silero_vad ? "Enabled" : "Off"}
          </p>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <PhoneCall className="h-4 w-4 text-blue-600" />
            Recent Calls
          </h3>
          <Link href="/voice-os/client/calls" className="text-xs font-semibold text-blue-600 hover:underline">
            View All Logs
          </Link>
        </div>
        {calls.length === 0 ? (
          <p className="text-xs text-slate-500 py-6 text-center">No calls recorded yet.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {calls.slice(0, 5).map((call) => (
              <div key={call.id} className="py-2.5 flex items-center justify-between text-xs">
                <div>
                  <span className="font-mono font-semibold text-slate-900">{call.caller_e164}</span>
                  <span className="text-slate-400 mx-1.5">→</span>
                  <span className="font-mono text-slate-600">{call.callee_e164}</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="capitalize text-slate-600">{call.status}</span>
                  <span className="text-slate-500">{call.duration_seconds}s</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
