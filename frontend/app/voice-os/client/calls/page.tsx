"use client";

import React, { useEffect, useState } from "react";
import { PhoneCall, ShieldCheck, X } from "lucide-react";
import { LiveCallConsole } from "@/components/voice-os/voice/LiveCallConsole";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosCall } from "@/lib/voice-os/types";

export default function VoiceOsCallsPage() {
  const [calls, setCalls] = useState<VosCall[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selected, setSelected] = useState<VosCall | null>(null);
  const [liveToken, setLiveToken] = useState<{ token: string; roomName: string } | null>(null);

  useEffect(() => {
    void voiceOsApi.client.listCalls(200).then((res) => setCalls(res.items)).catch(() => undefined);
  }, []);

  const filtered = calls.filter((c) => {
    if (statusFilter && c.status !== statusFilter) return false;
    if (
      search &&
      !c.caller_e164.includes(search) &&
      !c.callee_e164.includes(search) &&
      !(c.summary || "").toLowerCase().includes(search.toLowerCase())
    ) {
      return false;
    }
    return true;
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Call Logs, DTMF & Transcripts</h2>
          <p className="text-sm text-slate-600">Inspect spoken transcripts, TCPA disclosures, keypad DTMF inputs, and join active calls.</p>
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search caller E.164 or summary..."
          className="flex-1 min-w-[220px] rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
        />
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Statuses</option>
          <option value="in_progress">In Progress</option>
          <option value="completed">Completed</option>
          <option value="voicemail">Voicemail</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Caller → Callee</th>
              <th className="px-4 py-3">Direction</th>
              <th className="px-4 py-3">Handled By</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Duration</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                  No call records matching current filters.
                </td>
              </tr>
            ) : (
              filtered.map((call) => (
                <tr
                  key={call.id}
                  onClick={() => {
                    setSelected(call);
                    setLiveToken(null);
                  }}
                  className="hover:bg-slate-50 cursor-pointer"
                >
                  <td className="px-4 py-3 font-mono text-xs">
                    {call.caller_e164} → {call.callee_e164}
                  </td>
                  <td className="px-4 py-3 text-xs capitalize">{call.direction.replace(/_/g, " ")}</td>
                  <td className="px-4 py-3 text-xs capitalize">{call.handled_by.replace(/_/g, " ")}</td>
                  <td className="px-4 py-3 text-xs font-semibold capitalize">{call.status}</td>
                  <td className="px-4 py-3 text-xs">{call.duration_seconds}s</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/50">
          <div className="w-full max-w-lg bg-white h-full overflow-y-auto p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b pb-3">
              <div>
                <h3 className="text-base font-bold text-slate-900">Call Detail</h3>
                <p className="text-xs font-mono text-slate-500">{selected.caller_e164}</p>
              </div>
              <button type="button" onClick={() => setSelected(null)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>

            <div className="flex flex-wrap gap-2">
              {selected.tcpa_disclosure_played && (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                  <ShieldCheck className="h-3.5 w-3.5" /> TCPA Disclosure Played
                </span>
              )}
              {selected.sentiment && (
                <span className="rounded-full bg-blue-100 px-2.5 py-0.5 text-xs font-semibold text-blue-800 capitalize">
                  Sentiment: {selected.sentiment}
                </span>
              )}
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                {selected.duration_seconds}s (${Number(selected.estimated_cost_usd || 0).toFixed(4)})
              </span>
            </div>

            {selected.status === "in_progress" && selected.livekit_room_name && (
              <div className="space-y-3">
                <button
                  type="button"
                  onClick={async () => {
                    const tk = await voiceOsApi.client.takeoverToken(selected.id);
                    setLiveToken({ token: tk.token, roomName: tk.room_name });
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white"
                >
                  <PhoneCall className="h-4 w-4" />
                  Join Live Room & Mute AI
                </button>
                {liveToken && (
                  <LiveCallConsole
                    token={liveToken.token}
                    roomName={liveToken.roomName}
                    onDisconnect={() => setLiveToken(null)}
                  />
                )}
              </div>
            )}

            {selected.summary && (
              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5">
                <p className="text-xs font-bold text-slate-700 uppercase">AI Summary</p>
                <p className="text-sm text-slate-800 mt-1">{selected.summary}</p>
              </div>
            )}

            {selected.dtmf_inputs && selected.dtmf_inputs.length > 0 && (
              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5">
                <p className="text-xs font-bold text-slate-700 uppercase mb-1.5">DTMF Keypad Inputs</p>
                <div className="flex flex-wrap gap-1.5">
                  {selected.dtmf_inputs.map((d, idx) => (
                    <span key={idx} className="rounded-lg bg-white border px-2 py-1 text-xs font-mono font-bold">
                      [{d.digit}]
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-2">
              <p className="text-xs font-bold text-slate-700 uppercase">Transcript</p>
              {selected.transcript && selected.transcript.length > 0 ? (
                selected.transcript.map((turn, idx) => (
                  <div
                    key={idx}
                    className={`rounded-xl p-3 text-xs ${
                      turn.role === "assistant"
                        ? "bg-emerald-50 border border-emerald-200 text-emerald-950"
                        : turn.role === "system"
                        ? "bg-amber-50 border border-amber-200 text-amber-950"
                        : "bg-slate-100 text-slate-900"
                    }`}
                  >
                    <p className="font-bold uppercase text-[10px] opacity-70 mb-0.5">{turn.role}</p>
                    <p>{turn.content}</p>
                  </div>
                ))
              ) : (
                <p className="text-xs text-slate-500">No transcript recorded for this call.</p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
