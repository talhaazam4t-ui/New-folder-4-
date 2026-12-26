"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, ChevronDown, ChevronUp, Plus, Target, Zap } from "lucide-react";
import { apiRequest } from "@/lib/api";

interface OpeningHook {
  id: string;
  label: string;
  text: string;
  enabled: boolean;
}

interface ClosingTrick {
  id: string;
  label: string;
  instruction: string;
  enabled: boolean;
}

interface ObjectionCard {
  id: string;
  label: string;
  triggers: string[];
  rebuttal: string;
  enabled: boolean;
}

interface RateCard {
  starter_price: string;
  pro_price: string;
  setup_fee: string;
  trial_offer: string;
}

interface OutboundPlaybook {
  niche_slug: string;
  display_name: string;
  keywords: string[];
  opening_hooks: OpeningHook[];
  roi_anchor: string;
  diagnostic_question: string;
  closing_tricks: ClosingTrick[];
  objection_cards: ObjectionCard[];
  rate_card: RateCard;
  custom_instructions: string;
  active: boolean;
  compiled_preview?: string;
  is_customized?: boolean;
}

export function OutboundPlaybookBoxBuilder() {
  const [playbooks, setPlaybooks] = useState<OutboundPlaybook[]>([]);
  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [showCompiled, setShowCompiled] = useState(false);

  const [newTrickLabel, setNewTrickLabel] = useState("");
  const [newTrickText, setNewTrickText] = useState("");
  const [newObjLabel, setNewObjLabel] = useState("");
  const [newObjRebuttal, setNewObjRebuttal] = useState("");
  const [newIndName, setNewIndName] = useState("");

  useEffect(() => {
    void (async () => {
      const res = await apiRequest<{ playbooks?: OutboundPlaybook[] }>("/api/v1/voice-os/admin/outbound-playbooks");
      if (res.success && res.data?.playbooks?.length) {
        setPlaybooks(res.data.playbooks);
        setSelectedSlug(res.data.playbooks[0].niche_slug);
      } else if (res.error) {
        setErrorMsg(res.error.message || "Failed to load outbound playbooks.");
      }
    })();
  }, []);

  const current = playbooks.find((p) => p.niche_slug === selectedSlug) || playbooks[0] || null;

  const savePlaybook = useCallback(async (updated: OutboundPlaybook, msg = "Outbound playbook activated") => {
    setPlaybooks((prev) => prev.map((p) => (p.niche_slug === updated.niche_slug ? updated : p)));
    setSaving(true);
    setErrorMsg(null);
    const res = await apiRequest<OutboundPlaybook>(
      `/api/v1/voice-os/admin/outbound-playbooks/${encodeURIComponent(updated.niche_slug)}`,
      { method: "PUT", body: JSON.stringify(updated) }
    );
    setSaving(false);
    if (res.success && res.data) {
      setPlaybooks((prev) => {
        const exists = prev.some((p) => p.niche_slug === res.data!.niche_slug);
        return exists
          ? prev.map((p) => (p.niche_slug === res.data!.niche_slug ? res.data! : p))
          : [res.data!, ...prev];
      });
      setStatusMsg(msg);
    } else {
      setErrorMsg(res.error?.message || "Failed to save outbound playbook.");
    }
  }, []);

  if (!current) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 text-xs text-slate-400">
        {errorMsg ? <span className="text-rose-400">{errorMsg}</span> : "Loading Outbound Closer Industry Playbooks..."}
      </div>
    );
  }

  const handleAddIndustry = (e: React.FormEvent) => {
    e.preventDefault();
    const clean = newIndName.trim();
    if (!clean) return;
    const slug = clean.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 48);
    if (slug.length < 2) return;
    const fresh: OutboundPlaybook = {
      ...current,
      niche_slug: slug,
      display_name: clean,
      keywords: [clean.toLowerCase()],
      is_customized: true,
    };
    setNewIndName("");
    setSelectedSlug(slug);
    void savePlaybook(fresh, `Created industry playbook: ${clean}`);
  };

  return (
    <div className="rounded-xl border border-indigo-500/30 bg-slate-950 p-5 space-y-5 text-slate-100">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <Target className="h-4 w-4 text-indigo-400" />
            Admin Outbound Sales Closer Playbooks &amp; Closing Tricks (1-Click)
          </h3>
          <p className="text-[11px] text-slate-400 mt-0.5">
            Toggle hooks, closing tricks, objection battlecards, and USD rate card per industry — live on the very next AI outbound call.
          </p>
        </div>
        <div className="flex items-center gap-2 text-[11px]">
          {saving && <span className="rounded-full bg-amber-500/20 px-2.5 py-0.5 text-amber-300">Saving...</span>}
          {!saving && statusMsg && (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-emerald-300">
              <Check className="h-3 w-3" /> {statusMsg}
            </span>
          )}
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">{errorMsg}</div>
      )}

      {/* Industry Selector + Add New Industry */}
      <div className="space-y-2">
        <div className="flex flex-wrap gap-1.5">
          {playbooks.map((pb) => (
            <button
              key={pb.niche_slug}
              type="button"
              onClick={() => setSelectedSlug(pb.niche_slug)}
              className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold border transition ${
                pb.niche_slug === current.niche_slug
                  ? "border-indigo-500 bg-indigo-600 text-white"
                  : "border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700"
              }`}
            >
              {pb.display_name} {pb.is_customized ? "• Live" : ""}
            </button>
          ))}
        </div>
        <form onSubmit={handleAddIndustry} className="flex gap-2 max-w-md">
          <input
            type="text"
            value={newIndName}
            onChange={(e) => setNewIndName(e.target.value)}
            placeholder="Add new industry (e.g., Chiropractic Clinics)"
            className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
          >
            <Plus className="h-3.5 w-3.5" /> Add Industry
          </button>
        </form>
      </div>

      {/* 1. 4-Option Opening Hook Radio Cards */}
      <div className="space-y-2">
        <p className="text-xs font-semibold text-slate-300">1. Opening Pitch Hook (Select 1 of 4 Boxes)</p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {current.opening_hooks.map((hook) => (
            <button
              key={hook.id}
              type="button"
              onClick={() => {
                const updated: OutboundPlaybook = {
                  ...current,
                  opening_hooks: current.opening_hooks.map((h) => ({ ...h, enabled: h.id === hook.id })),
                };
                void savePlaybook(updated, `Active hook: ${hook.label}`);
              }}
              className={`text-left rounded-lg border p-3 transition ${
                hook.enabled
                  ? "border-emerald-500 bg-emerald-500/15 text-white"
                  : "border-slate-800 bg-slate-900/70 text-slate-300 hover:border-slate-700"
              }`}
            >
              <p className="text-xs font-bold">{hook.label}</p>
              <p className="text-[11px] text-slate-300 mt-1">{hook.text}</p>
            </button>
          ))}
        </div>
      </div>

      {/* 2. Closing Tricks ON/OFF Toggle Grid */}
      <div className="space-y-2.5 rounded-lg border border-slate-800 bg-slate-900/50 p-3.5">
        <p className="text-xs font-semibold text-white flex items-center gap-1.5">
          <Zap className="h-3.5 w-3.5 text-amber-400" /> 2. Closing Tricks (1-Click ON/OFF)
        </p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {current.closing_tricks.map((trick, idx) => (
            <button
              key={trick.id}
              type="button"
              onClick={() => {
                const updated: OutboundPlaybook = {
                  ...current,
                  closing_tricks: current.closing_tricks.map((t, i) => (i === idx ? { ...t, enabled: !t.enabled } : t)),
                };
                void savePlaybook(updated, `${trick.label} ${trick.enabled ? "OFF" : "ON"}`);
              }}
              className={`text-left rounded-lg border p-2.5 transition ${
                trick.enabled ? "border-emerald-500/50 bg-slate-950 text-white" : "border-slate-800 bg-slate-950/40 text-slate-400 opacity-60"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold">{trick.label}</span>
                <span className={`rounded px-2 py-0.5 text-[10px] font-bold ${trick.enabled ? "bg-emerald-600 text-white" : "bg-slate-800 text-slate-400"}`}>
                  {trick.enabled ? "ON" : "OFF"}
                </span>
              </div>
              <p className="text-[11px] text-slate-400 mt-1">{trick.instruction}</p>
            </button>
          ))}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!newTrickLabel.trim() || !newTrickText.trim()) return;
            const updated: OutboundPlaybook = {
              ...current,
              closing_tricks: [
                ...current.closing_tricks,
                { id: `trick_${Date.now()}`, label: newTrickLabel.trim(), instruction: newTrickText.trim(), enabled: true },
              ],
            };
            setNewTrickLabel("");
            setNewTrickText("");
            void savePlaybook(updated, "Added custom closing trick");
          }}
          className="flex flex-wrap gap-2 pt-1"
        >
          <input
            type="text"
            value={newTrickLabel}
            onChange={(e) => setNewTrickLabel(e.target.value)}
            placeholder="Trick title"
            className="w-44 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
          />
          <input
            type="text"
            value={newTrickText}
            onChange={(e) => setNewTrickText(e.target.value)}
            placeholder="Closing trick instruction for AI..."
            className="flex-1 min-w-[200px] rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
          />
          <button type="submit" className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white">
            <Plus className="h-3.5 w-3.5" /> Add Trick
          </button>
        </form>
      </div>

      {/* 3. Objection Battlecards ON/OFF */}
      <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-900/50 p-3.5">
        <p className="text-xs font-semibold text-white">3. Objection Battlecards (1-Click ON/OFF)</p>
        <div className="max-h-56 overflow-y-auto space-y-2 pr-1">
          {current.objection_cards.map((ob, idx) => (
            <div
              key={ob.id}
              className={`rounded-lg border p-2.5 text-xs ${
                ob.enabled ? "border-sky-500/40 bg-slate-950" : "border-slate-800 bg-slate-950/40 opacity-60"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-white">{ob.label}</span>
                <button
                  type="button"
                  onClick={() => {
                    const updated: OutboundPlaybook = {
                      ...current,
                      objection_cards: current.objection_cards.map((o, i) => (i === idx ? { ...o, enabled: !o.enabled } : o)),
                    };
                    void savePlaybook(updated, `Objection "${ob.label}" ${ob.enabled ? "OFF" : "ON"}`);
                  }}
                  className={`rounded px-2 py-0.5 text-[10px] font-bold ${ob.enabled ? "bg-sky-600 text-white" : "bg-slate-800 text-slate-400"}`}
                >
                  {ob.enabled ? "ON" : "OFF"}
                </button>
              </div>
              <p className="text-[11px] text-slate-400 mt-1">{ob.rebuttal}</p>
            </div>
          ))}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!newObjLabel.trim() || !newObjRebuttal.trim()) return;
            const updated: OutboundPlaybook = {
              ...current,
              objection_cards: [
                ...current.objection_cards,
                { id: `obj_${Date.now()}`, label: newObjLabel.trim(), triggers: [newObjLabel.trim().toLowerCase()], rebuttal: newObjRebuttal.trim(), enabled: true },
              ],
            };
            setNewObjLabel("");
            setNewObjRebuttal("");
            void savePlaybook(updated, "Added custom objection rebuttal");
          }}
          className="flex flex-wrap gap-2 pt-1"
        >
          <input
            type="text"
            value={newObjLabel}
            onChange={(e) => setNewObjLabel(e.target.value)}
            placeholder="Objection name"
            className="w-44 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
          />
          <input
            type="text"
            value={newObjRebuttal}
            onChange={(e) => setNewObjRebuttal(e.target.value)}
            placeholder="Rebuttal response..."
            className="flex-1 min-w-[200px] rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
          />
          <button type="submit" className="inline-flex items-center gap-1 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white">
            <Plus className="h-3.5 w-3.5" /> Add Objection
          </button>
        </form>
      </div>

      {/* 4. USD Rate Card */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
        {(
          [
            ["starter_price", "Starter Rate"],
            ["pro_price", "Pro Rate"],
            ["setup_fee", "Setup Fee"],
            ["trial_offer", "Trial Offer"],
          ] as const
        ).map(([field, label]) => (
          <label key={field} className="block text-xs text-slate-300">
            {label}
            <input
              type="text"
              value={current.rate_card[field]}
              onChange={(e) => {
                const val = e.target.value;
                setPlaybooks((prev) =>
                  prev.map((p) =>
                    p.niche_slug === current.niche_slug ? { ...p, rate_card: { ...p.rate_card, [field]: val } } : p
                  )
                );
              }}
              onBlur={() => void savePlaybook(current, `Updated ${label}`)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-emerald-300 font-semibold"
            />
          </label>
        ))}
      </div>

      {/* Collapsible Compiled Outbound Preview */}
      <div className="rounded-lg border border-slate-800 bg-slate-900/40">
        <button
          type="button"
          onClick={() => setShowCompiled((v) => !v)}
          className="w-full flex items-center justify-between px-3.5 py-2.5 text-xs font-semibold text-slate-300 hover:text-white"
        >
          <span>View Compiled Outbound Playbook (Advanced)</span>
          {showCompiled ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
        {showCompiled && (
          <pre className="border-t border-slate-800 p-3.5 text-[11px] text-indigo-200 whitespace-pre-wrap font-mono bg-slate-950/90 rounded-b-lg max-h-64 overflow-y-auto">
            {current.compiled_preview || ""}
          </pre>
        )}
      </div>
    </div>
  );
}
