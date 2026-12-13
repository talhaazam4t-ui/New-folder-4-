"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Bell, CheckCircle2, Headphones, PhoneCall, PhoneOutgoing } from "lucide-react";
import { getApiBaseUrl, resolveAccessToken, voiceOsApi } from "@/lib/voice-os/api";
import { LiveCallConsole } from "@/components/voice-os/voice/LiveCallConsole";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import type { VosHandoffItem } from "@/lib/voice-os/types";

export function VoiceOsHandoffSection() {
  const { pushToast } = useVosToast();
  const [queue, setQueue] = useState<VosHandoffItem[]>([]);
  const [activeItem, setActiveItem] = useState<VosHandoffItem | null>(null);
  const [liveToken, setLiveToken] = useState<{ token: string; roomName: string } | null>(null);
  const [businessName, setBusinessName] = useState("");
  const [greeting, setGreeting] = useState("");
  const [timezone, setTimezone] = useState("America/New_York");
  const [soundEnabled, setSoundEnabled] = useState(true);

  const loadQueue = useCallback(async () => {
    try {
      const res = await voiceOsApi.handoff.queue();
      setQueue(res.items);
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Failed to load queue",
        message: err instanceof Error ? err.message : undefined,
      });
    }
  }, [pushToast]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      const token = await resolveAccessToken();
      if (!token) return;
      try {
        const resp = await fetch(`${getApiBaseUrl()}/api/v1/voice-os/handoff/stream`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: controller.signal,
        });
        const reader = resp.body?.getReader();
        if (!reader) return;
        const decoder = new TextDecoder();
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          const chunk = decoder.decode(value, { stream: true });
          if (chunk.includes("event: handoff")) {
            pushToast({
              kind: "urgent",
              title: "New Human Handoff Alert",
              message: "A caller requested a live human specialist.",
            });
            if (soundEnabled && typeof window !== "undefined" && window.AudioContext) {
              try {
                const ctx = new window.AudioContext();
                const osc = ctx.createOscillator();
                osc.frequency.value = 660;
                osc.connect(ctx.destination);
                osc.start();
                osc.stop(ctx.currentTime + 0.15);
              } catch {
                // AudioContext autoplay restriction safe ignore
              }
            }
            void loadQueue();
          }
        }
      } catch {
        // Ignore aborted SSE stream on unmount
      }
    })();
    return () => controller.abort();
  }, [loadQueue, pushToast, soundEnabled]);

  const handleClaim = async (item: VosHandoffItem) => {
    try {
      const claimed = await voiceOsApi.handoff.claim(item.id);
      const merged: VosHandoffItem = { ...item, ...claimed };
      setActiveItem(merged);
      const partial = (item.onboarding_session?.extracted_data || {}) as Record<string, unknown>;
      setBusinessName(String(partial.business_name || ""));
      setGreeting(String(partial.greeting_message || ""));
      setTimezone(String(partial.timezone || "America/New_York"));
      pushToast({ kind: "success", title: "Queue item claimed" });
      await loadQueue();
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Claim failed",
        message: err instanceof Error ? err.message : undefined,
      });
    }
  };

  const handleResolve = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeItem) return;
    try {
      await voiceOsApi.handoff.resolve(activeItem.id, {
        resolution_notes: "Resolved by human representative",
        apply_to_tenant: Boolean(activeItem.onboarding_session_id && businessName),
        extracted_data:
          activeItem.onboarding_session_id && businessName
            ? {
                ...(activeItem.onboarding_session?.extracted_data || {}),
                business_name: businessName,
                greeting_message: greeting || `Thank you for calling ${businessName}.`,
                timezone,
              }
            : undefined,
      });
      pushToast({ kind: "success", title: "Handoff resolved & applied" });
      setActiveItem(null);
      setLiveToken(null);
      await loadQueue();
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Resolve failed",
        message: err instanceof Error ? err.message : undefined,
      });
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-lg font-bold text-white">Live Human Representative Queue</h3>
          <p className="text-xs text-slate-400">
            Real-time SSE notifications for AI mid-call escalations and human onboarding calls.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setSoundEnabled((s) => !s)}
          className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-semibold ${
            soundEnabled
              ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
              : "border-slate-700 bg-slate-900 text-slate-400"
          }`}
        >
          <Bell className="h-4 w-4" />
          Audio Ping: {soundEnabled ? "On" : "Off"}
        </button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 space-y-3">
          <h4 className="text-sm font-bold text-white">Queue ({queue.length})</h4>
          {queue.length === 0 ? (
            <p className="text-xs text-slate-500 py-6 text-center">No pending human handoff requests.</p>
          ) : (
            queue.map((item) => (
              <div key={item.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-bold uppercase ${
                      item.priority === "urgent"
                        ? "bg-rose-500/20 text-rose-300"
                        : "bg-blue-500/20 text-blue-300"
                    }`}
                  >
                    {item.priority} • {item.request_type.replace(/_/g, " ")}
                  </span>
                  <span className="text-xs font-semibold capitalize text-slate-400">{item.status}</span>
                </div>
                <p className="text-xs font-mono text-slate-200">Phone: {item.target_phone_e164}</p>
                <p className="text-xs text-slate-400">{item.context_summary}</p>
                {item.status === "pending" ? (
                  <button
                    type="button"
                    onClick={() => void handleClaim(item)}
                    className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    Claim Request
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => setActiveItem(item)}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800"
                  >
                    Open Workspace
                  </button>
                )}
              </div>
            ))
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 space-y-4">
          {!activeItem ? (
            <div className="py-12 text-center text-sm text-slate-400">
              <Headphones className="h-8 w-8 mx-auto mb-2 text-slate-500" />
              Claim or select a queue item to connect WebRTC audio and apply client profile details.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap gap-2">
                {activeItem.livekit_room_name && (
                  <button
                    type="button"
                    onClick={async () => {
                      const tk = await voiceOsApi.handoff.joinRoom(activeItem.id);
                      setLiveToken({ token: tk.token, roomName: tk.room_name });
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    <PhoneCall className="h-4 w-4" />
                    Join Live Call (Takeover AI)
                  </button>
                )}
                <button
                  type="button"
                  onClick={async () => {
                    const tk = await voiceOsApi.handoff.dialClient(activeItem.id);
                    setLiveToken({ token: tk.token, roomName: tk.room_name });
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-500"
                >
                  <PhoneOutgoing className="h-4 w-4" />
                  Dial Client Now
                </button>
              </div>

              {liveToken && (
                <LiveCallConsole
                  token={liveToken.token}
                  roomName={liveToken.roomName}
                  onDisconnect={() => setLiveToken(null)}
                />
              )}

              <form onSubmit={handleResolve} className="space-y-3 border-t border-slate-800 pt-4">
                <h4 className="text-sm font-bold text-white">Onboarding Form &amp; Resolution</h4>
                <input
                  type="text"
                  value={businessName}
                  onChange={(e) => setBusinessName(e.target.value)}
                  placeholder="Business Name"
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
                />
                <input
                  type="text"
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  placeholder="Timezone (e.g. America/New_York)"
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
                />
                <textarea
                  rows={2}
                  value={greeting}
                  onChange={(e) => setGreeting(e.target.value)}
                  placeholder="Approved Opening Greeting (with TCPA notice)"
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
                />
                <button
                  type="submit"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  Save &amp; Resolve Handoff
                </button>
              </form>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
