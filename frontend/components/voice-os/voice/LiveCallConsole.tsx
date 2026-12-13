"use client";

import React, { useEffect, useRef, useState } from "react";
import { Room, RoomEvent, Track, createLocalAudioTrack, type LocalAudioTrack, type RemoteTrack } from "livekit-client";
import { Mic, MicOff, PhoneOff, Radio, Users } from "lucide-react";

interface LiveCallConsoleProps {
  token: string;
  roomName: string;
  livekitUrl?: string;
  mode?: "takeover" | "ai_session";
  title?: string;
  onDisconnect?: () => void;
}

interface ParticipantSummary {
  identity: string;
  isSpeaking: boolean;
  isAiAgent: boolean;
}

export function LiveCallConsole({
  token,
  roomName,
  livekitUrl,
  mode = "takeover",
  title,
  onDisconnect,
}: LiveCallConsoleProps) {
  const [status, setStatus] = useState<"connecting" | "connected" | "disconnected" | "error">("connecting");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [muted, setMuted] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [participants, setParticipants] = useState<ParticipantSummary[]>([]);

  const roomRef = useRef<Room | null>(null);
  const localTrackRef = useRef<LocalAudioTrack | null>(null);
  const audioHostRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let active = true;
    const rawUrl = (livekitUrl || "").trim();
    const isLocalhostUrl = rawUrl.startsWith("ws://127.0.0.1") || rawUrl.startsWith("ws://localhost");
    const targetUrl = (
      (!isLocalhostUrl && rawUrl) ||
      process.env.NEXT_PUBLIC_LIVEKIT_URL ||
      "wss://voice.teloxtech.stream"
    ).trim();

    const room = new Room({ adaptiveStream: true, dynacast: true });
    roomRef.current = room;

    const syncParticipants = () => {
      if (!active) return;
      const list: ParticipantSummary[] = Array.from(room.remoteParticipants.values()).map((p) => ({
        identity: p.identity,
        isSpeaking: p.isSpeaking,
        isAiAgent: p.identity.startsWith("agent") || p.identity.includes("voice-worker"),
      }));
      list.unshift({
        identity: room.localParticipant.identity || "human_rep_you",
        isSpeaking: room.localParticipant.isSpeaking,
        isAiAgent: false,
      });
      setParticipants(list);
    };

    room
      .on(RoomEvent.ParticipantConnected, syncParticipants)
      .on(RoomEvent.ParticipantDisconnected, syncParticipants)
      .on(RoomEvent.ActiveSpeakersChanged, syncParticipants)
      .on(RoomEvent.TrackSubscribed, (track: RemoteTrack) => {
        if (track.kind === Track.Kind.Audio && audioHostRef.current) {
          const el = track.attach();
          el.autoplay = true;
          audioHostRef.current.appendChild(el);
        }
      })
      .on(RoomEvent.Disconnected, () => {
        if (active) setStatus("disconnected");
      });

    (async () => {
      try {
        await room.connect(targetUrl, token);
        await room.startAudio().catch(() => {});
        const mic = await createLocalAudioTrack({ echoCancellation: true, noiseSuppression: true });
        localTrackRef.current = mic;
        await room.localParticipant.publishTrack(mic);
        if (active) {
          setStatus("connected");
          syncParticipants();
        }
      } catch (err) {
        if (active) {
          setStatus("error");
          setErrorMsg(err instanceof Error ? err.message : "Failed to connect WebRTC call");
        }
      }
    })();

    const timer = setInterval(() => {
      if (active) setElapsedSec((s) => s + 1);
    }, 1000);

    return () => {
      active = false;
      clearInterval(timer);
      localTrackRef.current?.stop();
      void room.disconnect();
    };
  }, [livekitUrl, token]);

  const toggleMute = async () => {
    if (!localTrackRef.current) return;
    if (muted) {
      await localTrackRef.current.unmute();
      setMuted(false);
    } else {
      await localTrackRef.current.mute();
      setMuted(true);
    }
  };

  const handleDisconnect = async () => {
    localTrackRef.current?.stop();
    await roomRef.current?.disconnect();
    setStatus("disconnected");
    onDisconnect?.();
  };

  const mins = String(Math.floor(elapsedSec / 60)).padStart(2, "0");
  const secs = String(elapsedSec % 60).padStart(2, "0");

  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-900 text-white p-4 shadow-lg">
      <div ref={audioHostRef} className="hidden" />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span
            className={`h-2.5 w-2.5 rounded-full ${
              status === "connected"
                ? "bg-emerald-400 animate-pulse"
                : status === "connecting"
                ? "bg-amber-400 animate-pulse"
                : "bg-rose-400"
            }`}
          />
          <div>
            <p className="text-sm font-semibold">
              {title || (mode === "ai_session" ? `AI Browser Voice — ${roomName}` : `LiveKit Softphone — ${roomName}`)}
            </p>
            <p className="text-xs text-slate-300 capitalize">
              {status === "error" ? errorMsg : `${status} • ${mins}:${secs}`}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={toggleMute}
            disabled={status !== "connected"}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
              muted ? "bg-amber-500 text-slate-950" : "bg-slate-800 text-white hover:bg-slate-700"
            } disabled:opacity-50`}
          >
            {muted ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
            {muted ? "Unmute Mic" : "Mute Mic"}
          </button>
          <button
            type="button"
            onClick={handleDisconnect}
            className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700"
          >
            <PhoneOff className="h-4 w-4" />
            End Call
          </button>
        </div>
      </div>

      <div className="mt-3 pt-3 border-t border-slate-800">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">
          <Users className="h-3.5 w-3.5" />
          Participants ({participants.length})
        </div>
        <div className="flex flex-wrap gap-2">
          {participants.map((p) => (
            <span
              key={p.identity}
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs ${
                p.isSpeaking ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40" : "bg-slate-800 text-slate-200"
              }`}
            >
              <Radio className="h-3 w-3" />
              {p.identity}
              {p.isAiAgent && status === "connected"
                ? mode === "ai_session"
                  ? " (AI Voice Active — Speak into your microphone)"
                  : " (AI Muted on Takeover)"
                : ""}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
