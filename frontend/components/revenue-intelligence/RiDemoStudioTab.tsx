"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Download,
  Play,
  RefreshCw,
  RotateCcw,
  Volume2,
} from "lucide-react";
import { RiDemoCapabilities } from "./types";

interface Props {
  overview: any;
  demos: any[];
  selectedLeadId: string;
  demoType: string;
  setDemoType: (v: string) => void;
  demoDuration: number;
  setDemoDuration: (v: number) => void;
  demoVoice: string;
  setDemoVoice: (v: string) => void;
  busy: string | null;
  videoPreviewByDemo: Record<string, { url: string; contentType: string }>;
  onGenerateDemo: (leadId: string) => void;
  onRegenerateDemo: (
    demoId: string,
    payload: {
      demo_type: string;
      duration_seconds: number;
      voice: string;
      custom_script?: Record<string, any>;
    }
  ) => Promise<void>;
  onLoadInlineVideo: (demoId: string, videoAssetId: string) => void;
  onDownloadOrOpenAsset: (assetId: string, filename?: string, openInNewTab?: boolean) => void;
  fetchAuthenticatedBlob: (assetId: string) => Promise<{ url: string; contentType: string } | null>;
}

export function RiDemoStudioTab({
  overview,
  demos,
  selectedLeadId,
  demoType,
  setDemoType,
  demoDuration,
  setDemoDuration,
  demoVoice,
  setDemoVoice,
  busy,
  videoPreviewByDemo,
  onGenerateDemo,
  onRegenerateDemo,
  onLoadInlineVideo,
  onDownloadOrOpenAsset,
  fetchAuthenticatedBlob,
}: Props) {
  const caps: RiDemoCapabilities = overview?.demo_studio_capabilities || {};
  const [expandedDemoId, setExpandedDemoId] = useState<string | null>(null);
  const [scriptEdits, setScriptEdits] = useState<Record<string, any>>({});

  // Authenticated blob URLs for WAV audio and VTT subtitles (never raw asset URLs)
  const [audioBlobsByAsset, setAudioBlobsByAsset] = useState<Record<string, string>>({});
  const [subtitlesBlobsByAsset, setSubtitlesBlobsByAsset] = useState<Record<string, string>>({});
  const fetchedKeysRef = useRef<Set<string>>(new Set());
  const createdUrlsRef = useRef<Set<string>>(new Set());
  const fetchBlobRef = useRef(fetchAuthenticatedBlob);
  fetchBlobRef.current = fetchAuthenticatedBlob;

  useEffect(() => {
    const urls = createdUrlsRef.current;
    const fetchedKeys = fetchedKeysRef.current;
    return () => {
      urls.forEach((u) => {
        try {
          URL.revokeObjectURL(u);
        } catch {
          // ignore
        }
      });
      urls.clear();
      fetchedKeys.clear();
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    const loadMissingMediaBlobs = async () => {
      for (const d of demos) {
        const audioId: string | undefined = d?.render_info?.audio_asset_id;
        const subId: string | undefined = d?.render_info?.subtitles_asset_id;

        if (audioId && !fetchedKeysRef.current.has(`audio:${audioId}`)) {
          fetchedKeysRef.current.add(`audio:${audioId}`);
          try {
            const res = await fetchBlobRef.current(audioId);
            if (!cancelled && res?.url) {
              createdUrlsRef.current.add(res.url);
              setAudioBlobsByAsset((prev) => ({ ...prev, [audioId]: res.url }));
            } else {
              fetchedKeysRef.current.delete(`audio:${audioId}`);
              if (res?.url) URL.revokeObjectURL(res.url);
            }
          } catch {
            fetchedKeysRef.current.delete(`audio:${audioId}`);
          }
        }

        if (subId && !fetchedKeysRef.current.has(`sub:${subId}`)) {
          fetchedKeysRef.current.add(`sub:${subId}`);
          try {
            const res = await fetchBlobRef.current(subId);
            if (!cancelled && res?.url) {
              createdUrlsRef.current.add(res.url);
              setSubtitlesBlobsByAsset((prev) => ({ ...prev, [subId]: res.url }));
            } else {
              fetchedKeysRef.current.delete(`sub:${subId}`);
              if (res?.url) URL.revokeObjectURL(res.url);
            }
          } catch {
            fetchedKeysRef.current.delete(`sub:${subId}`);
          }
        }
      }
    };

    if (demos.length > 0) {
      loadMissingMediaBlobs();
    }
    return () => {
      cancelled = true;
    };
  }, [demos]);

  const toggleExpandScript = (demo: any) => {
    if (expandedDemoId === demo.id) {
      setExpandedDemoId(null);
      return;
    }
    setExpandedDemoId(demo.id);
    if (!scriptEdits[demo.id] && demo.script) {
      setScriptEdits((prev) => ({
        ...prev,
        [demo.id]: JSON.parse(JSON.stringify(demo.script)),
      }));
    }
  };

  const updateSceneField = (
    demoId: string,
    sceneIndex: number,
    field: "headline" | "subtext" | "narration",
    value: string
  ) => {
    setScriptEdits((prev) => {
      const base = prev[demoId] || {};
      const scenes = Array.isArray(base.scenes) ? [...base.scenes] : [];
      if (scenes[sceneIndex]) {
        scenes[sceneIndex] = { ...scenes[sceneIndex], [field]: value };
      }
      return {
        ...prev,
        [demoId]: { ...base, scenes },
      };
    });
  };

  const isRenderingDemo = Boolean(busy && busy.startsWith("demo_"));

  return (
    <div className="space-y-6">
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold text-white">
            Native AI Demo Studio &mdash; 9 Demo Types &amp; 8-Scene Video Pipeline
          </h2>
          {/* Capabilities & Active Engine Strip */}
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            {[
              { label: "ffmpeg", ok: Boolean(caps.ffmpeg_available) },
              { label: "edge-tts", ok: Boolean(caps.edge_tts_available) },
              { label: "gTTS", ok: true },
              { label: "espeak-ng", ok: Boolean(caps.espeak_tts_available) },
              { label: "PCM Synth", ok: caps.fallback_wav_synthesizer !== false },
            ].map((cap) => (
              <span
                key={cap.label}
                className={`px-2 py-0.5 rounded font-semibold border ${
                  cap.ok
                    ? "bg-emerald-950/70 text-emerald-300 border-emerald-700"
                    : "bg-slate-800 text-slate-400 border-slate-700"
                }`}
              >
                {cap.label}: {cap.ok ? "Ready" : "Off"}
              </span>
            ))}
          </div>
        </div>

        <p className="text-xs text-amber-300">
          SIMULATION NOTICE: Every demo is clearly labeled as a simulation based on public research. Never fabricates live calls or auto-dials prospects.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <label className="text-xs text-slate-400">Demo Type (9 Modes)</label>
            <select
              value={demoType}
              onChange={(e) => setDemoType(e.target.value)}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            >
              {Object.entries(overview?.demo_types || { ai_receptionist: "Personalized AI Receptionist Demo" }).map(
                ([k, label]: [string, any]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                )
              )}
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-400">Duration</label>
            <select
              value={demoDuration}
              onChange={(e) => setDemoDuration(Number(e.target.value))}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            >
              <option value={30}>30 Seconds (Quick Pitch)</option>
              <option value={60}>60 Seconds (Standard 8-Scene)</option>
              <option value={90}>90 Seconds (Detailed Walkthrough)</option>
              <option value={120}>120 Seconds (Full Presentation)</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-slate-400">Voice Profile</label>
            <select
              value={demoVoice}
              onChange={(e) => setDemoVoice(e.target.value)}
              className="w-full mt-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            >
              {(overview?.available_voices || [{ id: "auto", label: "Auto-Detect Local TTS" }]).map((v: any) => (
                <option key={v.id} value={v.id}>
                  {v.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end">
            <button
              type="button"
              disabled={!selectedLeadId || busy !== null}
              onClick={() => onGenerateDemo(selectedLeadId)}
              className="w-full bg-purple-600 hover:bg-purple-500 disabled:opacity-50 rounded-lg px-3 py-2 text-xs font-bold text-white inline-flex items-center justify-center gap-1.5"
            >
              {isRenderingDemo && <RefreshCw className="w-3.5 h-3.5 animate-spin" />}
              <span>{isRenderingDemo ? "Rendering 8-Scene Video & TTS..." : "Render 8-Scene Demo Video"}</span>
            </button>
          </div>
        </div>
      </div>

      <div className="space-y-4">
        {demos.map((d) => {
          const isGifFallback = d.render_info?.video_format === "animated_gif_fallback";
          const videoExt = isGifFallback ? "gif" : "mp4";
          const audioAssetId: string | undefined = d.render_info?.audio_asset_id;
          const subAssetId: string | undefined = d.render_info?.subtitles_asset_id;
          const audioBlobUrl = audioAssetId ? audioBlobsByAsset[audioAssetId] : undefined;
          const subBlobUrl = subAssetId ? subtitlesBlobsByAsset[subAssetId] : undefined;
          const editedScript = scriptEdits[d.id] || d.script;
          const isExpanded = expandedDemoId === d.id;

          return (
            <div key={d.id} className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-bold text-purple-400 uppercase">{d.demo_type_title}</span>
                    {d.render_info?.tts_engine_used && (
                      <span className="px-2 py-0.5 rounded bg-indigo-950/70 border border-indigo-700 text-[10px] font-semibold text-indigo-300">
                        TTS: {d.render_info.tts_engine_used}
                      </span>
                    )}
                    {d.voice && (
                      <span className="px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-[10px] font-semibold text-slate-300">
                        Voice: {d.voice}
                      </span>
                    )}
                    {d.render_info?.video_format && (
                      <span className="px-2 py-0.5 rounded bg-cyan-950/70 border border-cyan-800 text-[10px] font-semibold text-cyan-300">
                        {d.render_info.video_format}
                      </span>
                    )}
                  </div>
                  <h3 className="text-sm font-bold text-white mt-1">
                    {d.script?.prospect?.business_name} &mdash; {d.duration_seconds}s
                  </h3>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {d.render_info?.video_asset_id && (
                    <button
                      type="button"
                      disabled={busy !== null}
                      onClick={() => onLoadInlineVideo(d.id, d.render_info.video_asset_id)}
                      className="px-2.5 py-1 rounded bg-purple-600 hover:bg-purple-500 disabled:opacity-50 text-xs font-bold text-white flex items-center gap-1"
                    >
                      <Play className="w-3 h-3" /> Play Video
                    </button>
                  )}
                  {d.render_info?.video_asset_id && (
                    <button
                      type="button"
                      disabled={busy !== null}
                      onClick={() =>
                        onDownloadOrOpenAsset(
                          d.render_info.video_asset_id,
                          `talox_demo_${d.id.slice(0, 8)}.${videoExt}`,
                          false
                        )
                      }
                      className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-xs font-semibold text-slate-200 flex items-center gap-1"
                    >
                      <Download className="w-3 h-3" /> {isGifFallback ? "Download GIF" : "Download MP4"}
                    </button>
                  )}
                  {audioAssetId && (
                    <button
                      type="button"
                      disabled={busy !== null}
                      onClick={() =>
                        onDownloadOrOpenAsset(
                          audioAssetId,
                          `talox_audio_${d.id.slice(0, 8)}.wav`,
                          false
                        )
                      }
                      className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-xs font-semibold text-emerald-300 flex items-center gap-1"
                    >
                      <Download className="w-3 h-3" /> Download .wav
                    </button>
                  )}
                  {subAssetId && (
                    <button
                      type="button"
                      disabled={busy !== null}
                      onClick={() =>
                        onDownloadOrOpenAsset(
                          subAssetId,
                          `subtitles_${d.id.slice(0, 8)}.vtt`,
                          false
                        )
                      }
                      className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-xs font-semibold text-slate-300"
                    >
                      Subtitles (.vtt)
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy !== null}
                    onClick={() =>
                      onRegenerateDemo(d.id, {
                        demo_type: d.demo_type || demoType,
                        duration_seconds: d.duration_seconds || demoDuration,
                        voice: demoVoice || d.voice || "auto",
                      })
                    }
                    className="px-2.5 py-1 rounded bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-bold text-white inline-flex items-center gap-1"
                  >
                    <RotateCcw className={`w-3 h-3 ${busy === `demo_regen_${d.id}` ? "animate-spin" : ""}`} />
                    <span>{busy === `demo_regen_${d.id}` ? "Regenerating..." : "Regenerate / Retry"}</span>
                  </button>
                  <span className="text-xs px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-700">
                    SIMULATION VERIFIED
                  </span>
                </div>
              </div>

              {/* Authenticated Inline Audio (.wav) Player */}
              {audioAssetId && (
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex flex-wrap items-center gap-3">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
                    <Volume2 className="w-4 h-4" />
                    <span>Narration Audio (.wav)</span>
                  </div>
                  {audioBlobUrl ? (
                    <audio controls src={audioBlobUrl} className="h-8 flex-1 min-w-[220px]" />
                  ) : (
                    <span className="text-xs text-slate-400">Loading authenticated audio stream...</span>
                  )}
                </div>
              )}

              {/* Inline Video / GIF Player with Authenticated WebVTT Subtitles */}
              {videoPreviewByDemo[d.id] && (
                <div className="rounded-lg overflow-hidden border border-slate-700 bg-black flex justify-center">
                  {videoPreviewByDemo[d.id].contentType.startsWith("image/") ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={videoPreviewByDemo[d.id].url}
                      alt={`${d.script?.prospect?.business_name || "Prospect"} 8-Scene Demo`}
                      className="w-full max-h-[380px] object-contain"
                    />
                  ) : (
                    <video
                      src={videoPreviewByDemo[d.id].url}
                      controls
                      autoPlay
                      className="w-full max-h-[380px]"
                    >
                      {subBlobUrl && (
                        <track
                          kind="subtitles"
                          src={subBlobUrl}
                          srcLang="en"
                          label="English"
                          default
                        />
                      )}
                    </video>
                  )}
                </div>
              )}

              {/* Collapsible Edit Script & 10-Step Customer Workflow Scenario */}
              <div className="border-t border-slate-800 pt-3">
                <button
                  type="button"
                  onClick={() => toggleExpandScript(d)}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-purple-300 hover:text-purple-200"
                >
                  {isExpanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  <span>Edit Script &amp; 10-Step Customer Workflow Scenario</span>
                </button>

                {isExpanded && editedScript && (
                  <div className="mt-3 space-y-4">
                    {/* 10-Step Scenario */}
                    <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-2">
                      <div className="text-xs font-bold text-emerald-400">
                        Mandatory 10-Step Customer Workflow Scenario
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                        {(editedScript.ten_step_workflow_scenario || []).map((st: any) => (
                          <div key={st.step} className="p-2 rounded bg-slate-900 border border-slate-800 text-xs">
                            <span className="font-bold text-cyan-300">
                              Step {st.step} ({st.actor}):
                            </span>{" "}
                            <span className="text-slate-300">{st.action}</span>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Editable 8 Scenes */}
                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-purple-300">
                          Customize 8-Scene Script &amp; Re-Render
                        </span>
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() =>
                            onRegenerateDemo(d.id, {
                              demo_type: d.demo_type || demoType,
                              duration_seconds: d.duration_seconds || demoDuration,
                              voice: demoVoice || d.voice || "auto",
                              custom_script: editedScript,
                            })
                          }
                          className="px-3 py-1.5 rounded bg-purple-600 hover:bg-purple-500 disabled:opacity-50 text-xs font-bold text-white"
                        >
                          {busy === `demo_regen_${d.id}`
                            ? "Rendering 8-Scene Video & TTS..."
                            : "Save Script & Regenerate Video"}
                        </button>
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        {(editedScript.scenes || []).map((sc: any, idx: number) => (
                          <div key={sc.scene_number || idx} className="p-3 rounded bg-slate-950 border border-slate-800 space-y-2 text-xs">
                            <div className="font-bold text-emerald-400">
                              Scene {sc.scene_number}: {sc.title}
                            </div>
                            <input
                              value={sc.headline || ""}
                              onChange={(e) => updateSceneField(d.id, idx, "headline", e.target.value)}
                              className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-white"
                              placeholder="Headline"
                            />
                            <input
                              value={sc.subtext || ""}
                              onChange={(e) => updateSceneField(d.id, idx, "subtext", e.target.value)}
                              className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-slate-300"
                              placeholder="Subtext"
                            />
                            <textarea
                              rows={2}
                              value={sc.narration || ""}
                              onChange={(e) => updateSceneField(d.id, idx, "narration", e.target.value)}
                              className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-slate-200"
                              placeholder="Voiceover narration"
                            />
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
                {(d.script?.scenes || []).map((sc: any) => (
                  <div key={sc.scene_number} className="p-2.5 rounded bg-slate-950 border border-slate-800 text-xs">
                    <div className="font-bold text-emerald-400">
                      Scene {sc.scene_number}: {sc.title}
                    </div>
                    <div className="text-white font-medium mt-0.5">{sc.headline}</div>
                    <div className="text-slate-400 mt-1">{sc.narration}</div>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
