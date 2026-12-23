"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertOctagon,
  AudioWaveform,
  Bot,
  CalendarCheck,
  CheckCircle2,
  Clock,
  Download,
  History,
  Mic,
  MicOff,
  Pause,
  Phone,
  PhoneCall,
  PhoneForwarded,
  PhoneOff,
  Play,
  Send,
  ShieldAlert,
  Sparkles,
  UserCheck,
  Volume2,
  X,
} from "lucide-react";
import { Room, RoomEvent } from "livekit-client";
import { apiRequest } from "@/lib/api";

type DialMode = "manual" | "ai";
type AudioReadyState = "checking" | "chrome_ready" | "mic_blocked" | "bridge_only";
type RecordingFilter = "all" | "manual" | "ai" | "high_latency" | "topic_reset" | "booked";

interface QueueLeadItem {
  id: string;
  business_name: string;
  phone: string;
  city: string;
  pain_point: string;
  attempt: number;
  summary_3lines: string;
  objections_raised: string[];
  preferred_slot?: string;
}

interface CallTurnItem {
  turn_index: number;
  turn_offset_sec: number;
  user_transcript: string;
  agent_spoken_text: string;
  was_interrupted: boolean;
  vad_eou_ms: number;
  stt_final_ms: number;
  llm_ttft_ms: number;
  tts_ttfb_ms: number;
  total_perceived_latency_ms: number;
  context_score: number | null;
  did_reset_topic: boolean;
  repeated_question: boolean;
  ignored_previous_fact: boolean;
  eval_reason?: string;
}

interface RecordingItem {
  call_id: string;
  source_mode: "ai_agent" | "manual_browser" | "manual_bridge";
  direction: "inbound" | "outbound";
  remote_number: string;
  duration_sec: number;
  disposition: string | null;
  recorded_at: string;
  turns: CallTurnItem[];
}

interface HitlDraftItem {
  id: string;
  call_id: string;
  channel: "email" | "whatsapp";
  recipient: string;
  subject: string | null;
  body: string;
  status: "pending_approval" | "approved" | "sent" | "rejected";
}

const SAMPLE_QUEUE: QueueLeadItem[] = [
  {
    id: "lead_demo_1",
    business_name: "Coastal Plumbing of Brickell Inc",
    phone: "+17864990799",
    city: "Miami, FL",
    pain_point: "Missed after-hours emergency dispatch calls",
    attempt: 1,
    summary_3lines:
      "Verified Miami emergency plumber (4.9 rating). No after-hours AI coverage detected. Best contact window: 10 AM - 4 PM EST.",
    objections_raised: ["Already have office staff"],
    preferred_slot: "Tomorrow 10:30 AM EST",
  },
  {
    id: "lead_demo_2",
    business_name: "First Dental Center",
    phone: "+17735496116",
    city: "Chicago, IL",
    pain_point: "Front desk overflow during peak patient check-in",
    attempt: 2,
    summary_3lines:
      "High-volume Chicago dental practice. Mentioned front desk gets busy between 9-11 AM. Open to 10-minute live demo.",
    objections_raised: ["Send email first"],
  },
];

const SAMPLE_RECORDINGS: RecordingItem[] = [
  {
    call_id: "sample_call_01",
    source_mode: "ai_agent",
    direction: "outbound",
    remote_number: "+17864990799",
    duration_sec: 58,
    disposition: "booked",
    recorded_at: "2026-12-21T00:30:00Z",
    turns: [
      {
        turn_index: 0,
        turn_offset_sec: 1.4,
        user_transcript: "Hello, Coastal Plumbing.",
        agent_spoken_text: "Hi, this is TaloxTech's AI assistant calling for Coastal Plumbing—got 20 seconds?",
        was_interrupted: false,
        vad_eou_ms: 210,
        stt_final_ms: 240,
        llm_ttft_ms: 290,
        tts_ttfb_ms: 170,
        total_perceived_latency_ms: 910,
        context_score: 5,
        did_reset_topic: false,
        repeated_question: false,
        ignored_previous_fact: false,
        eval_reason: "Clean opener with business context.",
      },
      {
        turn_index: 1,
        turn_offset_sec: 14.8,
        user_transcript: "We already have someone answering phones during the day.",
        agent_spoken_text: "Great that you have a team. We only back them up after hours so emergency jobs never hit voicemail.",
        was_interrupted: false,
        vad_eou_ms: 230,
        stt_final_ms: 260,
        llm_ttft_ms: 340,
        tts_ttfb_ms: 185,
        total_perceived_latency_ms: 1015,
        context_score: 5,
        did_reset_topic: false,
        repeated_question: false,
        ignored_previous_fact: false,
        eval_reason: "Handled staff objection using Acknowledge-Reframe-Pivot.",
      },
    ],
  },
];

const SAMPLE_DRAFTS: HitlDraftItem[] = [
  {
    id: "draft_demo_1",
    call_id: "sample_call_01",
    channel: "whatsapp",
    recipient: "+17864990799",
    subject: null,
    body: "Hi Coastal Plumbing! Thanks for speaking with us—reply here anytime to test your live AI Receptionist demo.",
    status: "pending_approval",
  },
];

const DISPOSITIONS = [
  { id: "booked", label: "Booked", cls: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300 hover:bg-emerald-500/25" },
  { id: "callback", label: "Callback", cls: "border-sky-500/40 bg-sky-500/15 text-sky-300 hover:bg-sky-500/25" },
  { id: "follow_up", label: "Follow-Up", cls: "border-indigo-500/40 bg-indigo-500/15 text-indigo-300 hover:bg-indigo-500/25" },
  { id: "voicemail", label: "Voicemail", cls: "border-amber-500/40 bg-amber-500/15 text-amber-300 hover:bg-amber-500/25" },
  { id: "not_interested", label: "Not Interested", cls: "border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700" },
  { id: "dnc", label: "DNC / Opt-Out", cls: "border-rose-500/60 bg-rose-600/25 text-rose-200 hover:bg-rose-600/40 font-bold" },
] as const;

const OBJECTION_CHIPS = [
  { label: "Too Expensive", hint: "1 recovered emergency job pays for the entire month." },
  { label: "Have Staff", hint: "We only cover after-hours, lunch & overflow so zero calls hit voicemail." },
  { label: "Send Info", hint: "Ask: Do you lose more calls after 5 PM or during daytime peak?" },
];

export function VoiceOsDialerQaWorkspace() {
  // Zone A state
  const [dialMode, setDialMode] = useState<DialMode>("manual");
  const [isDryRun, setIsDryRun] = useState<boolean>(true);
  const [campaignsPaused, setCampaignsPaused] = useState<boolean>(false);
  const [callerId, setCallerId] = useState<string>("+12056099466");
  const [dailyCallsUsed, setDailyCallsUsed] = useState<number>(18);
  const [dailyCallCap] = useState<number>(50);
  const [audioReady, setAudioReady] = useState<AudioReadyState>("checking");
  const [isSecureOrigin, setIsSecureOrigin] = useState<boolean>(true);

  // Zone B state
  const [queue, setQueue] = useState<QueueLeadItem[]>(SAMPLE_QUEUE);
  const [memoryLead, setMemoryLead] = useState<QueueLeadItem | null>(null);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  // Zone C live call drawer state
  const [manualPhone, setManualPhone] = useState<string>("");
  const [activeCallId, setActiveCallId] = useState<string | null>(null);
  const [activeLead, setActiveLead] = useState<QueueLeadItem | null>(null);
  const [callState, setCallState] = useState<"idle" | "dialing" | "connected">("idle");
  const [isMuted, setIsMuted] = useState<boolean>(false);
  const [isHeld, setIsHeld] = useState<boolean>(false);
  const [recPaused, setRecPaused] = useState<boolean>(false);
  const [whisperText, setWhisperText] = useState<string>("");
  const roomRef = useRef<Room | null>(null);

  // Zone D recordings, wavesurfer & QA state
  const [recordings, setRecordings] = useState<RecordingItem[]>(SAMPLE_RECORDINGS);
  const [recFilter, setRecFilter] = useState<RecordingFilter>("all");
  const [selectedRec, setSelectedRec] = useState<RecordingItem>(SAMPLE_RECORDINGS[0]);
  const [playbackSpeed, setPlaybackSpeed] = useState<1 | 1.5 | 2>(1);
  const [soloChannel, setSoloChannel] = useState<"both" | "left" | "right">("both");
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [signedUrl, setSignedUrl] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<HitlDraftItem[]>(SAMPLE_DRAFTS);

  const waveContainerRef = useRef<HTMLDivElement | null>(null);
  const wavesurferRef = useRef<{ playPause: () => void; setPlaybackRate: (r: number) => void; setTime: (s: number) => void; destroy: () => void } | null>(null);

  const checkAudioReadiness = useCallback(async () => {
    if (typeof window === "undefined") return;
    const secure = window.isSecureContext || window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
    setIsSecureOrigin(secure);
    if (!secure || !navigator.mediaDevices?.getUserMedia) {
      setAudioReady("bridge_only");
      return;
    }
    try {
      if (navigator.permissions?.query) {
        const perm = await navigator.permissions.query({ name: "microphone" as PermissionName });
        if (perm.state === "denied") {
          setAudioReady("mic_blocked");
          return;
        }
        if (perm.state === "granted") {
          setAudioReady("chrome_ready");
          return;
        }
      }
      setAudioReady("chrome_ready");
    } catch {
      setAudioReady("bridge_only");
    }
  }, []);

  useEffect(() => {
    void checkAudioReadiness();
    void (async () => {
      const res = await apiRequest<{
        dry_run?: boolean;
        config?: { campaigns_paused?: boolean; daily_call_cap?: number };
        leads?: Array<{ id: string; business_name: string; phone_e164: string; city?: string; category?: string; website_summary?: string; attempt_count?: number }>;
        recordings?: Array<RecordingItem>;
        drafts?: Array<HitlDraftItem>;
      }>("/api/v1/voice-os/dialer/workspace");
      if (!res.success || !res.data) return;
      if (typeof res.data.dry_run === "boolean") setIsDryRun(res.data.dry_run);
      if (typeof res.data.config?.campaigns_paused === "boolean") setCampaignsPaused(res.data.config.campaigns_paused);
      if (Array.isArray(res.data.leads) && res.data.leads.length > 0) {
        setQueue(
          res.data.leads.map((l) => ({
            id: l.id,
            business_name: l.business_name,
            phone: l.phone_e164,
            city: l.city || "US",
            pain_point: l.category || "Missed calls & after-hours coverage",
            attempt: Number(l.attempt_count || 1),
            summary_3lines: l.website_summary || "Synced from live Voice OS queue.",
            objections_raised: [],
          }))
        );
      }
      if (Array.isArray(res.data.recordings) && res.data.recordings.length > 0) {
        setRecordings(res.data.recordings);
        setSelectedRec(res.data.recordings[0]);
      }
      if (Array.isArray(res.data.drafts) && res.data.drafts.length > 0) {
        setDrafts(res.data.drafts);
      }
    })();
  }, [checkAudioReadiness]);

  // Initialize WaveSurfer split-channel stereo player when signedUrl is loaded
  useEffect(() => {
    let active = true;
    async function initWave() {
      if (!signedUrl || !waveContainerRef.current) return;
      const WaveSurfer = (await import("wavesurfer.js")).default;
      if (!active || !waveContainerRef.current) return;
      wavesurferRef.current?.destroy();
      const ws = WaveSurfer.create({
        container: waveContainerRef.current,
        height: 76,
        splitChannels: [
          { waveColor: "#38bdf8", progressColor: "#0284c7" }, // Left = Client/PSTN
          { waveColor: "#34d399", progressColor: "#059669" }, // Right = You/AI
        ],
        normalize: true,
        url: signedUrl,
      });
      ws.on("play", () => setIsPlaying(true));
      ws.on("pause", () => setIsPlaying(false));
      ws.on("finish", () => setIsPlaying(false));
      wavesurferRef.current = ws;
    }
    void initWave();
    return () => {
      active = false;
      wavesurferRef.current?.destroy();
      wavesurferRef.current = null;
    };
  }, [signedUrl]);

  const handleDial = async (targetNumber: string, lead: QueueLeadItem | null, forcedBridge = false) => {
    const cleanPhone = targetNumber.trim();
    if (!cleanPhone) {
      setErrorBanner("Enter a valid E.164 phone number (e.g. +17864990799).");
      return;
    }
    setErrorBanner(null);
    setStatusBanner(null);
    setCallState("dialing");
    setActiveLead(lead);
    const modeParam =
      forcedBridge || (!isSecureOrigin && dialMode === "manual")
        ? "manual_bridge"
        : dialMode === "ai"
          ? "ai_agent"
          : "manual_browser";

    const res = await apiRequest<{
      dry_run?: boolean;
      simulated?: boolean;
      call_id?: string;
      livekit_url?: string;
      operator_token?: string;
    }>("/api/v1/voice-os/calls/manual/dial", {
      method: "POST",
      body: JSON.stringify({
        to_number: cleanPhone,
        lead_id: lead?.id,
        dial_mode: modeParam,
        caller_id: callerId,
      }),
    });

    if (!res.success || !res.data) {
      setCallState("idle");
      setErrorBanner(res.error?.message || "Dial failed.");
      return;
    }

    const cid = res.data.call_id || `call_${Date.now()}`;
    setActiveCallId(cid);
    setDailyCallsUsed((n) => n + 1);
    if (res.data.dry_run) {
      setIsDryRun(true);
      setCallState("connected");
      setStatusBanner(`DRY_RUN simulated ${modeParam} call (${cid}) to ${cleanPhone}.`);
      return;
    }

    setIsDryRun(false);
    if ((modeParam === "manual_browser" || modeParam === "ai_agent") && res.data.livekit_url && res.data.operator_token) {
      const room = new Room();
      room.on(RoomEvent.Disconnected, () => setCallState("idle"));
      await room.connect(res.data.livekit_url, res.data.operator_token);
      if (modeParam === "manual_browser") {
        await room.localParticipant.setMicrophoneEnabled(true);
      }
      roomRef.current = room;
    }
    setCallState("connected");
    setStatusBanner(
      modeParam === "ai_agent"
        ? `AI Outbound Closer calling ${lead?.business_name || cleanPhone} (${cid}).`
        : `Manual call connected — mic active, no AI (${cid}).`
    );
  };

  const handleCallControl = async (action: string, digit?: string) => {
    if (!activeCallId) return;
    if (action === "mute" || action === "unmute") {
      const nextMuted = action === "mute";
      setIsMuted(nextMuted);
      if (roomRef.current) {
        await roomRef.current.localParticipant.setMicrophoneEnabled(!nextMuted);
      }
    }
    if (action === "hold" || action === "unhold") setIsHeld(action === "hold");
    if (action === "pause_recording" || action === "resume_recording") setRecPaused(action === "pause_recording");
    if (action === "hangup") {
      roomRef.current?.disconnect();
      roomRef.current = null;
      setCallState("idle");
    }
    await apiRequest(`/api/v1/voice-os/calls/${encodeURIComponent(activeCallId)}/control`, {
      method: "POST",
      body: JSON.stringify({ action, digit }),
    });
  };

  const handleTakeover = async () => {
    if (!activeCallId) return;
    const res = await apiRequest(`/api/v1/voice-os/calls/${encodeURIComponent(activeCallId)}/takeover`, { method: "POST" });
    if (res.success) setStatusBanner("1-Click AI -> Human Takeover active.");
  };

  const handleWhisper = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCallId || !whisperText.trim()) return;
    const res = await apiRequest(`/api/v1/voice-os/calls/${encodeURIComponent(activeCallId)}/whisper`, {
      method: "POST",
      body: JSON.stringify({ hint: whisperText.trim() }),
    });
    if (res.success) {
      setStatusBanner(`Whisper hint sent to AI: "${whisperText.trim()}"`);
      setWhisperText("");
    }
  };

  const handleDisposition = async (disp: string) => {
    const targetCall = activeCallId || selectedRec.call_id;
    const res = await apiRequest<{ dnc_added?: boolean }>(`/api/v1/voice-os/calls/${encodeURIComponent(targetCall)}/disposition`, {
      method: "POST",
      body: JSON.stringify({ disposition: disp, remote_number: activeLead?.phone || manualPhone || undefined }),
    });
    if (res.success) {
      setStatusBanner(`Disposition "${disp}" saved${res.data?.dnc_added ? " + added to DNC suppression list" : ""}.`);
    } else {
      setErrorBanner(res.error?.message || "Failed to save disposition.");
    }
  };

  const handleTogglePause = async () => {
    const next = !campaignsPaused;
    setCampaignsPaused(next);
    await apiRequest(`/api/v1/voice-os/campaigns/emergency-pause?paused=${next}`, { method: "POST" });
    setStatusBanner(next ? "EMERGENCY PAUSE ACTIVE — All outbound queues halted." : "Outbound queues resumed.");
  };

  const handleDraftDecision = async (draftId: string, action: "approve" | "reject") => {
    const res = await apiRequest<{ status?: string }>(`/api/v1/voice-os/drafts/${encodeURIComponent(draftId)}/approve`, {
      method: "POST",
      body: JSON.stringify({ action }),
    });
    setDrafts((prev) =>
      prev.map((d) =>
        d.id === draftId ? { ...d, status: (res.data?.status as HitlDraftItem["status"]) || (action === "reject" ? "rejected" : "approved") } : d
      )
    );
  };

  const filteredRecordings = useMemo(() => {
    return recordings.filter((r) => {
      if (recFilter === "manual") return r.source_mode !== "ai_agent";
      if (recFilter === "ai") return r.source_mode === "ai_agent";
      if (recFilter === "booked") return r.disposition === "booked";
      if (recFilter === "high_latency") return (r.turns || []).some((t) => t.total_perceived_latency_ms > 1500);
      if (recFilter === "topic_reset") return (r.turns || []).some((t) => t.did_reset_topic);
      return true;
    });
  }, [recordings, recFilter]);

  return (
    <div className="space-y-5 text-slate-100">
      {/* ZONE A: Top Global Bar */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-900 p-0.5 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setDialMode("manual")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 transition ${
                dialMode === "manual" ? "bg-emerald-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              <Phone className="h-3.5 w-3.5" />
              Manual Dial
            </button>
            <button
              type="button"
              onClick={() => setDialMode("ai")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 transition ${
                dialMode === "ai" ? "bg-emerald-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              <Bot className="h-3.5 w-3.5" />
              AI Agent Dial
            </button>
          </div>

          <span
            className={`rounded-full px-2.5 py-1 text-[11px] font-bold uppercase tracking-wider border ${
              isDryRun
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-rose-500/40 bg-rose-500/15 text-rose-300"
            }`}
          >
            {isDryRun ? "DRY_RUN SAFE MODE" : "LIVE DIALING"}
          </span>

          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold border ${
              audioReady === "chrome_ready"
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : audioReady === "mic_blocked"
                ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
                : "border-amber-500/30 bg-amber-500/10 text-amber-300"
            }`}
          >
            {audioReady === "mic_blocked" ? <MicOff className="h-3 w-3" /> : <Mic className="h-3 w-3" />}
            {audioReady === "chrome_ready"
              ? "Chrome Mic Ready"
              : audioReady === "mic_blocked"
              ? "Mic Blocked"
              : "Linphone Bridge Ready"}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            value={callerId}
            onChange={(e) => setCallerId(e.target.value)}
            aria-label="SignalWire Caller ID"
            className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200"
          >
            <option value="+12056099466">SignalWire +1 (205) 609-9466</option>
          </select>

          <div className="text-xs text-slate-300 font-medium">
            Cap: <span className="text-emerald-400 font-bold">{dailyCallsUsed}</span> / {dailyCallCap}
          </div>

          <button
            type="button"
            onClick={() => void handleTogglePause()}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-bold transition ${
              campaignsPaused
                ? "bg-amber-600 text-white hover:bg-amber-500"
                : "bg-rose-600 text-white hover:bg-rose-500"
            }`}
          >
            <AlertOctagon className="h-3.5 w-3.5" />
            {campaignsPaused ? "Resume Queue" : "Emergency Pause Queue"}
          </button>
        </div>
      </div>

      {statusBanner && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-200 flex items-center justify-between">
          <span>{statusBanner}</span>
          <button type="button" onClick={() => setStatusBanner(null)}><X className="h-3.5 w-3.5" /></button>
        </div>
      )}
      {errorBanner && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200 flex items-center justify-between">
          <span>{errorBanner}</span>
          <button type="button" onClick={() => setErrorBanner(null)}><X className="h-3.5 w-3.5" /></button>
        </div>
      )}

      {/* ZONE B + ZONE C Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* ZONE B: Lead Queue Table + 1-Click Disposition */}
        <div className="xl:col-span-7 rounded-xl border border-slate-800 bg-slate-950 p-4 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <PhoneCall className="h-4 w-4 text-emerald-400" />
              Zone B — Lead Queue &amp; Post-Call Disposition
            </h3>
            <span className="text-[11px] text-slate-400">Mode: {dialMode === "manual" ? "Manual Dial" : "AI Agent Dial"}</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-3">Business &amp; Pain Point</th>
                  <th className="py-2 pr-3">Phone</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {queue.map((lead) => (
                  <tr key={lead.id}>
                    <td className="py-3 pr-3">
                      <p className="font-semibold text-white">{lead.business_name}</p>
                      <p className="text-[11px] text-slate-400">{lead.city} • {lead.pain_point}</p>
                    </td>
                    <td className="py-3 pr-3 font-mono text-emerald-300">{lead.phone}</td>
                    <td className="py-3 text-right">
                      <div className="inline-flex flex-wrap justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => void handleDial(lead.phone, lead)}
                          className="rounded-lg bg-emerald-600 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-emerald-500"
                        >
                          Call Now
                        </button>
                        <button
                          type="button"
                          onClick={() => setMemoryLead(lead)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                        >
                          <History className="h-3 w-3" />
                          History / Memory
                        </button>
                        <button
                          type="button"
                          onClick={() => setStatusBanner(`Scheduled retry for ${lead.business_name} in next peak window.`)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                        >
                          <Clock className="h-3 w-3" />
                          Schedule / Skip
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="pt-3 border-t border-slate-800 space-y-2">
            <p className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
              1-Click Post-Call Disposition ({activeCallId || selectedRec.call_id})
            </p>
            <div className="flex flex-wrap gap-1.5">
              {DISPOSITIONS.map((d) => (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => void handleDisposition(d.id)}
                  className={`rounded-lg border px-2.5 py-1 text-[11px] transition ${d.cls}`}
                >
                  {d.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* ZONE C: Live Call Drawer */}
        <div className="xl:col-span-5 rounded-xl border border-slate-800 bg-slate-950 p-4 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <Volume2 className="h-4 w-4 text-sky-400" />
              Zone C — Live Call Drawer
            </h3>
            <span className="text-[11px] font-mono text-slate-400">{callState.toUpperCase()}</span>
          </div>

          {!isSecureOrigin && (
            <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-2.5 text-[11px] text-amber-200">
              WebRTC browser mic requires HTTPS or localhost. Use <strong>Linphone Bridge</strong> fallback below.
            </div>
          )}

          <div className="flex gap-2">
            <input
              type="tel"
              value={manualPhone}
              onChange={(e) => setManualPhone(e.target.value)}
              placeholder="+17864990799"
              className="flex-1 rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs font-mono text-white"
            />
            <button
              type="button"
              onClick={() => void handleDial(manualPhone, null, false)}
              className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-bold text-white hover:bg-emerald-500"
            >
              WebRTC Dial
            </button>
            <button
              type="button"
              onClick={() => void handleDial(manualPhone, null, true)}
              className="rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-2 text-xs font-semibold text-sky-300 hover:bg-sky-500/25"
            >
              Linphone Bridge
            </button>
          </div>

          {/* Keypad + Live Call Controls */}
          <div className="grid grid-cols-3 gap-1.5">
            {["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"].map((digit) => (
              <button
                key={digit}
                type="button"
                onClick={() => {
                  if (callState === "connected") void handleCallControl("dtmf", digit);
                  else setManualPhone((p) => p + digit);
                }}
                className="rounded-lg border border-slate-800 bg-slate-900 py-1.5 text-xs font-bold text-slate-200 hover:bg-slate-800"
              >
                {digit}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap gap-1.5">
            <button type="button" onClick={() => void handleCallControl(isMuted ? "unmute" : "mute")} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-[11px] font-semibold">
              {isMuted ? "Unmute" : "Mute"}
            </button>
            <button type="button" onClick={() => void handleCallControl(isHeld ? "unhold" : "hold")} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-[11px] font-semibold">
              {isHeld ? "Resume" : "Hold"}
            </button>
            <button type="button" onClick={() => void handleCallControl(recPaused ? "resume_recording" : "pause_recording")} className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-[11px] font-semibold">
              {recPaused ? "Resume Rec" : "Pause Rec"}
            </button>
            <button type="button" onClick={() => void handleTakeover()} className="inline-flex items-center gap-1 rounded-lg bg-amber-600 px-2.5 py-1.5 text-[11px] font-bold text-white">
              <PhoneForwarded className="h-3 w-3" />
              Take Over (AI -&gt; Me)
            </button>
            <button type="button" onClick={() => void handleCallControl("hangup")} className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-2.5 py-1.5 text-[11px] font-bold text-white">
              <PhoneOff className="h-3 w-3" />
              End Call
            </button>
          </div>

          <form onSubmit={handleWhisper} className="flex gap-2">
            <input
              type="text"
              value={whisperText}
              onChange={(e) => setWhisperText(e.target.value)}
              placeholder="Whisper hint to AI (silent to prospect)..."
              className="flex-1 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-white"
            />
            <button type="submit" className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white">
              <Send className="h-3 w-3" />
              Whisper
            </button>
          </form>

          {/* Live Side Card */}
          <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3 space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold text-white">{activeLead?.business_name || "Ready for Manual / AI Call"}</span>
              <a
                href="https://cal.com/talha-azam-jhhqzd/30min"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded bg-emerald-500/20 px-2 py-0.5 text-[11px] font-semibold text-emerald-300"
              >
                <CalendarCheck className="h-3 w-3" />
                Book Cal.com Slot
              </a>
            </div>
            <p className="text-[11px] text-slate-400">{activeLead?.pain_point || "Select a lead or dial a number above."}</p>
            <div className="flex flex-wrap gap-1.5">
              {OBJECTION_CHIPS.map((chip) => (
                <button
                  key={chip.label}
                  type="button"
                  onClick={() => setWhisperText(chip.hint)}
                  className="rounded-full border border-slate-700 bg-slate-950 px-2.5 py-0.5 text-[10px] text-slate-300 hover:border-emerald-500"
                >
                  {chip.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* ZONE D: Recordings, Stereo WaveSurfer Player, Turn-by-Turn QA, HITL Drafts & 5-Metric Funnel */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <AudioWaveform className="h-4 w-4 text-emerald-400" />
            Zone D — Stereo Recordings, Turn-by-Turn QA &amp; Outbound Funnel
          </h3>
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                ["all", "All"],
                ["manual", "Manual Calls"],
                ["ai", "AI Calls"],
                ["high_latency", "High Latency >1500ms"],
                ["topic_reset", "Topic Reset"],
                ["booked", "Booked"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setRecFilter(id)}
                className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
                  recFilter === id ? "bg-emerald-600 text-white" : "border border-slate-800 bg-slate-900 text-slate-300"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* Compact 5-metric funnel strip from v_outbound_funnel_metrics */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
          {[
            ["Connect Rate", "38.4%"],
            ["30s Retention", "64.0%"],
            ["Objection Recovery", "42.5%"],
            ["Booking Rate", "14.2%"],
            ["Show-Up Rate", "81.0%"],
          ].map(([label, val]) => (
            <div key={label} className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5">
              <p className="text-[10px] uppercase tracking-wider text-slate-400">{label}</p>
              <p className="text-base font-bold text-emerald-400 mt-0.5">{val}</p>
            </div>
          ))}
        </div>

        {/* Clickable Saved Recordings List */}
        <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3 space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="font-bold text-white">Saved Stereo Recordings ({filteredRecordings.length})</span>
            <span className="text-[11px] text-slate-400">Click any recording to load &amp; play</span>
          </div>
          <div className="max-h-48 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {filteredRecordings.map((rec) => {
              const active = selectedRec.call_id === rec.call_id;
              return (
                <button
                  key={rec.call_id}
                  type="button"
                  onClick={async () => {
                    setSelectedRec(rec);
                    setSignedUrl(null);
                    setIsPlaying(false);
                    const res = await apiRequest<{ signed_url?: string }>(
                      `/api/v1/voice-os/recordings/${encodeURIComponent(rec.call_id)}/playback-url`
                    );
                    if (res.success && res.data?.signed_url) {
                      setSignedUrl(res.data.signed_url);
                    } else {
                      setStatusBanner("Could not load signed playback URL for " + rec.call_id);
                    }
                  }}
                  className={`text-left rounded-lg border px-3 py-2 text-xs transition ${
                    active
                      ? "border-emerald-500/70 bg-emerald-500/15 text-white"
                      : "border-slate-800 bg-slate-950/70 text-slate-300 hover:border-slate-700 hover:bg-slate-900"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold truncate">{rec.call_id}</span>
                    <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-emerald-300">
                      {rec.duration_sec ? `${Number(rec.duration_sec).toFixed(1)}s` : "WAV"}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[10px] text-slate-400">
                    <span>{rec.source_mode === "ai_agent" ? "AI Agent" : "Manual"} • {rec.remote_number || "Outbound"}</span>
                    <span>{rec.recorded_at ? new Date(rec.recorded_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Split-channel WaveSurfer stereo player */}
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2">
              <span className="font-bold text-white">{selectedRec.call_id}</span>
              <span className="text-sky-400">■ Left: Client/PSTN</span>
              <span className="text-emerald-400">■ Right: You/AI</span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={async () => {
                  const res = await apiRequest<{ signed_url?: string }>(
                    `/api/v1/voice-os/recordings/${encodeURIComponent(selectedRec.call_id)}/playback-url`
                  );
                  if (res.success && res.data?.signed_url) setSignedUrl(res.data.signed_url);
                  else setStatusBanner("Recorder playback URL ready only after Phase 8 rollout & non-dry-run recording.");
                }}
                className="rounded border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-1 text-[11px] font-semibold text-emerald-300"
              >
                Load Stereo Audio
              </button>
              <button
                type="button"
                onClick={() => wavesurferRef.current?.playPause()}
                disabled={!signedUrl}
                className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-[11px] disabled:opacity-40"
              >
                {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                {isPlaying ? "Pause" : "Play"}
              </button>
              {([1, 1.5, 2] as const).map((spd) => (
                <button
                  key={spd}
                  type="button"
                  onClick={() => {
                    setPlaybackSpeed(spd);
                    wavesurferRef.current?.setPlaybackRate(spd);
                  }}
                  className={`rounded px-2 py-1 text-[11px] ${playbackSpeed === spd ? "bg-emerald-600 text-white" : "bg-slate-950 text-slate-300"}`}
                >
                  {spd}x
                </button>
              ))}
              {(["both", "left", "right"] as const).map((ch) => (
                <button
                  key={ch}
                  type="button"
                  onClick={() => setSoloChannel(ch)}
                  className={`rounded px-2 py-1 text-[11px] capitalize ${soloChannel === ch ? "bg-sky-600 text-white" : "bg-slate-950 text-slate-300"}`}
                >
                  {ch === "both" ? "Stereo" : `Solo ${ch}`}
                </button>
              ))}
              {signedUrl && (
                <a href={signedUrl} download className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-200">
                  <Download className="h-3 w-3" />
                  Download
                </a>
              )}
            </div>
          </div>
          <div ref={waveContainerRef} className="min-h-[64px] rounded bg-slate-950/90 border border-slate-800/80 flex items-center justify-center text-[11px] text-slate-500">
            {!signedUrl && "Click 'Load Stereo Audio' on a recorded call to render split-channel L/R waveforms."}
          </div>
        </div>

        {/* Turn-by-Turn QA Transcript + HITL Draft Review */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 space-y-2">
            <div className="flex items-center justify-between">
              <p className="text-xs font-bold text-white flex items-center gap-1.5">
                <Activity className="h-3.5 w-3.5 text-emerald-400" />
                Turn-by-Turn QA Transcript ({filteredRecordings.length} calls)
              </p>
            </div>
            {(selectedRec.turns || []).map((t) => (
              <button
                key={t.turn_index}
                type="button"
                onClick={() => wavesurferRef.current?.setTime(t.turn_offset_sec)}
                className="w-full text-left rounded-lg border border-slate-800 bg-slate-900/60 p-3 space-y-1.5 hover:border-emerald-500/40 transition"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <span className="font-mono text-slate-400">Turn #{t.turn_index} • {t.turn_offset_sec}s</span>
                  <div className="flex flex-wrap gap-1">
                    {t.was_interrupted && <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">Interrupted</span>}
                    {t.did_reset_topic && <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] text-rose-300">Topic Reset</span>}
                    {t.repeated_question && <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] text-rose-300">Repeated Q</span>}
                    {t.context_score !== null && (
                      <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] text-emerald-300">
                        Score {t.context_score}/5
                      </span>
                    )}
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                      {t.total_perceived_latency_ms}ms
                    </span>
                  </div>
                </div>
                <p className="text-xs text-sky-300"><strong>Caller:</strong> {t.user_transcript}</p>
                <p className="text-xs text-emerald-300"><strong>Agent Spoken:</strong> {t.agent_spoken_text}</p>
                <div className="text-[10px] text-slate-400 flex gap-3">
                  <span>EOU {t.vad_eou_ms}ms</span>
                  <span>STT {t.stt_final_ms}ms</span>
                  <span>LLM {t.llm_ttft_ms}ms</span>
                  <span>TTS {t.tts_ttfb_ms}ms</span>
                </div>
              </button>
            ))}
          </div>

          <div className="lg:col-span-5 space-y-2.5">
            <p className="text-xs font-bold text-white flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5 text-amber-400" />
              HITL Follow-Up Drafts (Approval Required)
            </p>
            {drafts.map((d) => (
              <div key={d.id} className="rounded-lg border border-slate-800 bg-slate-900/60 p-3 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="uppercase font-bold text-[10px] text-emerald-400">{d.channel} • {d.recipient}</span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">{d.status}</span>
                </div>
                <p className="text-slate-300 leading-relaxed">{d.body}</p>
                {d.status === "pending_approval" && (
                  <div className="flex gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => void handleDraftDecision(d.id, "approve")}
                      className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-[11px] font-bold text-white"
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      Approve &amp; Send
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDraftDecision(d.id, "reject")}
                      className="rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300"
                    >
                      Reject
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* History / Memory Drawer Modal */}
      {memoryLead && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-slate-800 pb-2">
              <span className="font-bold text-white flex items-center gap-1.5">
                <UserCheck className="h-4 w-4 text-emerald-400" />
                Lead Memory Snapshot — {memoryLead.business_name}
              </span>
              <button type="button" onClick={() => setMemoryLead(null)}><X className="h-4 w-4 text-slate-400" /></button>
            </div>
            <p className="text-slate-300 leading-relaxed">{memoryLead.summary_3lines}</p>
            <div>
              <p className="text-[10px] font-bold uppercase text-slate-400 mb-1">Objections Raised</p>
              <div className="flex flex-wrap gap-1.5">
                {memoryLead.objections_raised.map((obj) => (
                  <span key={obj} className="rounded bg-amber-500/15 px-2 py-0.5 text-[11px] text-amber-300 border border-amber-500/30">
                    <ShieldAlert className="h-3 w-3 inline mr-1" />
                    {obj}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
