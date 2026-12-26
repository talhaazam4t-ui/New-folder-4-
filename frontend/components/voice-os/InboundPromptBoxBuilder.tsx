"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, ChevronDown, ChevronUp, Plus, Sparkles, ToggleLeft, ToggleRight, Trash2 } from "lucide-react";
import { apiRequest } from "@/lib/api";

interface OptionCard {
  id: string;
  label: string;
  description: string;
  instruction: string;
}

interface ServiceItem {
  id: string;
  name: string;
  price: string;
  enabled: boolean;
  custom?: boolean;
}

interface CustomRuleItem {
  id: string;
  text: string;
  enabled: boolean;
}

interface InboundIndustryPreset {
  slug: string;
  display_name: string;
  default_tone: string;
  default_goal: string;
  default_greeting: string;
  services: ServiceItem[];
}

interface InboundBlocksState {
  industry_slug: string;
  niche_slug?: string | null;
  tone_id: string;
  call_goal_id: string;
  quote_prices_on_call: boolean;
  custom_greeting: string;
  business_hours: string;
  services: ServiceItem[];
  custom_rules: CustomRuleItem[];
}

export function InboundPromptBoxBuilder({
  mode = "client",
  tenantId,
}: {
  mode?: "client" | "admin";
  tenantId?: string;
}) {
  const [toneOptions, setToneOptions] = useState<OptionCard[]>([]);
  const [goalOptions, setGoalOptions] = useState<OptionCard[]>([]);
  const [industries, setIndustries] = useState<InboundIndustryPreset[]>([]);
  const [blocks, setBlocks] = useState<InboundBlocksState | null>(null);
  const [compiledPrompt, setCompiledPrompt] = useState<string>("");
  const [businessName, setBusinessName] = useState<string>("");
  const [showCompiled, setShowCompiled] = useState<boolean>(false);
  const [saving, setSaving] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [newSvcName, setNewSvcName] = useState("");
  const [newSvcPrice, setNewSvcPrice] = useState("");
  const [newRuleText, setNewRuleText] = useState("");

  const endpoint =
    mode === "admin" && tenantId
      ? `/api/v1/voice-os/admin/tenants/${encodeURIComponent(tenantId)}/prompt-boxes`
      : "/api/v1/voice-os/client/prompt-boxes";

  const persistBlocks = useCallback(
    async (next: InboundBlocksState, label = "Saved & live prompt activated") => {
      setBlocks(next);
      setSaving(true);
      setErrorMsg(null);
      const res = await apiRequest<{
        prompt_blocks?: InboundBlocksState;
        compiled_prompt?: string;
        business_name?: string;
      }>(endpoint, {
        method: "PUT",
        body: JSON.stringify(next),
      });
      setSaving(false);
      if (res.success && res.data) {
        if (res.data.prompt_blocks) setBlocks(res.data.prompt_blocks);
        if (typeof res.data.compiled_prompt === "string") setCompiledPrompt(res.data.compiled_prompt);
        setStatusMsg(label);
      } else {
        setErrorMsg(res.error?.message || "Failed to save prompt boxes.");
      }
    },
    [endpoint]
  );

  useEffect(() => {
    let active = true;
    void (async () => {
      setErrorMsg(null);
      const [presetsRes, dataRes] = await Promise.all([
        apiRequest<{
          tone_options?: OptionCard[];
          call_goal_options?: OptionCard[];
          inbound_industries?: InboundIndustryPreset[];
        }>("/api/v1/voice-os/prompt-boxes/presets"),
        apiRequest<{
          business_name?: string;
          prompt_blocks?: InboundBlocksState;
          compiled_prompt?: string;
        }>(endpoint),
      ]);
      if (!active) return;
      if (presetsRes.success && presetsRes.data) {
        setToneOptions(presetsRes.data.tone_options || []);
        setGoalOptions(presetsRes.data.call_goal_options || []);
        setIndustries(presetsRes.data.inbound_industries || []);
      }
      if (dataRes.success && dataRes.data?.prompt_blocks) {
        setBlocks(dataRes.data.prompt_blocks);
        setCompiledPrompt(dataRes.data.compiled_prompt || "");
        setBusinessName(dataRes.data.business_name || "");
      } else if (dataRes.error) {
        setErrorMsg(dataRes.error.message || "Unable to load prompt boxes.");
      }
    })();
    return () => {
      active = false;
    };
  }, [endpoint]);

  if (!blocks) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 text-xs text-slate-400">
        {errorMsg ? <span className="text-rose-400">{errorMsg}</span> : "Loading 1-Click Inbound Receptionist Prompt Boxes..."}
      </div>
    );
  }

  const handleIndustrySwitch = (slug: string) => {
    const preset = industries.find((i) => i.slug === slug);
    if (!preset) return;
    const next: InboundBlocksState = {
      ...blocks,
      industry_slug: preset.slug,
      tone_id: preset.default_tone || blocks.tone_id,
      call_goal_id: preset.default_goal || blocks.call_goal_id,
      custom_greeting: preset.default_greeting || blocks.custom_greeting,
      services: preset.services.map((s) => ({ ...s })),
    };
    void persistBlocks(next, `Loaded ${preset.display_name} preset & activated live prompt`);
  };

  const handleAddService = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSvcName.trim()) return;
    const next: InboundBlocksState = {
      ...blocks,
      services: [
        ...blocks.services,
        {
          id: `svc_${Date.now()}`,
          name: newSvcName.trim(),
          price: newSvcPrice.trim(),
          enabled: true,
          custom: true,
        },
      ],
    };
    setNewSvcName("");
    setNewSvcPrice("");
    void persistBlocks(next, "Custom service added & live prompt updated");
  };

  const handleAddRule = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newRuleText.trim()) return;
    const next: InboundBlocksState = {
      ...blocks,
      custom_rules: [
        ...blocks.custom_rules,
        { id: `rule_${Date.now()}`, text: newRuleText.trim(), enabled: true },
      ],
    };
    setNewRuleText("");
    void persistBlocks(next, "Custom rule added & live prompt updated");
  };

  return (
    <div className="rounded-xl border border-emerald-500/30 bg-slate-950 p-5 space-y-5 text-slate-100">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-emerald-400" />
            1-Click Inbound Receptionist Prompt Boxes {businessName ? `• ${businessName}` : ""}
          </h3>
          <p className="text-[11px] text-slate-400 mt-0.5">
            Toggle services, set your prices, or pick any 4-option card — your live AI prompt compiles and activates instantly on click.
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

      {/* 1. Industry Quick-Load Selector */}
      <div className="space-y-2">
        <p className="text-xs font-semibold text-slate-300">1. Choose Your Industry (1-Click Preset Load)</p>
        <div className="flex flex-wrap gap-1.5">
          {industries.map((ind) => {
            const active = blocks.industry_slug === ind.slug;
            return (
              <button
                key={ind.slug}
                type="button"
                onClick={() => handleIndustrySwitch(ind.slug)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition border ${
                  active
                    ? "border-emerald-500 bg-emerald-600 text-white"
                    : "border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700 hover:text-white"
                }`}
              >
                {ind.display_name}
              </button>
            );
          })}
        </div>
      </div>

      {/* 2. 4-Option Tone Boxes */}
      <div className="space-y-2">
        <p className="text-xs font-semibold text-slate-300">2. Voice Tone (Select 1 of 4 Boxes)</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          {toneOptions.map((opt) => {
            const active = blocks.tone_id === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => void persistBlocks({ ...blocks, tone_id: opt.id }, `Tone set to ${opt.label}`)}
                className={`text-left rounded-lg border p-3 transition ${
                  active
                    ? "border-emerald-500 bg-emerald-500/15 text-white"
                    : "border-slate-800 bg-slate-900/70 text-slate-300 hover:border-slate-700"
                }`}
              >
                <p className="text-xs font-bold">{opt.label}</p>
                <p className="text-[11px] text-slate-400 mt-1">{opt.description}</p>
              </button>
            );
          })}
        </div>
      </div>

      {/* 3. 4-Option Call Goal Boxes */}
      <div className="space-y-2">
        <p className="text-xs font-semibold text-slate-300">3. Primary Call Goal (Select 1 of 4 Boxes)</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          {goalOptions.map((opt) => {
            const active = blocks.call_goal_id === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => void persistBlocks({ ...blocks, call_goal_id: opt.id }, `Goal set to ${opt.label}`)}
                className={`text-left rounded-lg border p-3 transition ${
                  active
                    ? "border-sky-500 bg-sky-500/15 text-white"
                    : "border-slate-800 bg-slate-900/70 text-slate-300 hover:border-slate-700"
                }`}
              >
                <p className="text-xs font-bold">{opt.label}</p>
                <p className="text-[11px] text-slate-400 mt-1">{opt.description}</p>
              </button>
            );
          })}
        </div>
      </div>

      {/* 4. Services & Pricing Matrix (ON/OFF Toggles + Inline Price Edit) */}
      <div className="space-y-2.5 rounded-lg border border-slate-800 bg-slate-900/50 p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-semibold text-white">4. Services &amp; Pricing (1-Click ON/OFF)</p>
          <button
            type="button"
            onClick={() =>
              void persistBlocks(
                { ...blocks, quote_prices_on_call: !blocks.quote_prices_on_call },
                blocks.quote_prices_on_call ? "Price quoting turned OFF" : "Price quoting turned ON"
              )
            }
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold border ${
              blocks.quote_prices_on_call
                ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
                : "border-slate-700 bg-slate-800 text-slate-400"
            }`}
          >
            {blocks.quote_prices_on_call ? <ToggleRight className="h-3.5 w-3.5" /> : <ToggleLeft className="h-3.5 w-3.5" />}
            Quote Prices on Call: {blocks.quote_prices_on_call ? "ON" : "OFF"}
          </button>
        </div>

        <div className="space-y-2">
          {blocks.services.map((svc, idx) => (
            <div
              key={svc.id}
              className={`flex flex-wrap items-center gap-2 rounded-lg border px-3 py-2 text-xs ${
                svc.enabled ? "border-emerald-500/40 bg-slate-950/90" : "border-slate-800 bg-slate-950/40 opacity-60"
              }`}
            >
              <button
                type="button"
                onClick={() => {
                  const updated = blocks.services.map((s, i) => (i === idx ? { ...s, enabled: !s.enabled } : s));
                  void persistBlocks({ ...blocks, services: updated }, `${svc.name} ${svc.enabled ? "turned OFF" : "turned ON"}`);
                }}
                className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                  svc.enabled ? "bg-emerald-600 text-white" : "bg-slate-800 text-slate-400"
                }`}
              >
                {svc.enabled ? "ON" : "OFF"}
              </button>
              <span className="font-medium text-white flex-1 min-w-[160px]">{svc.name}</span>
              <input
                type="text"
                value={svc.price}
                onChange={(e) => {
                  const val = e.target.value;
                  setBlocks({
                    ...blocks,
                    services: blocks.services.map((s, i) => (i === idx ? { ...s, price: val } : s)),
                  });
                }}
                onBlur={() => void persistBlocks(blocks, `Updated price for ${svc.name}`)}
                placeholder="$99"
                className="w-28 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-emerald-300"
              />
              {svc.custom && (
                <button
                  type="button"
                  onClick={() => {
                    const updated = blocks.services.filter((_, i) => i !== idx);
                    void persistBlocks({ ...blocks, services: updated }, `Removed ${svc.name}`);
                  }}
                  className="text-slate-400 hover:text-rose-400"
                  title="Remove custom service"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          ))}
        </div>

        <form onSubmit={handleAddService} className="flex flex-wrap gap-2 pt-1">
          <input
            type="text"
            value={newSvcName}
            onChange={(e) => setNewSvcName(e.target.value)}
            placeholder="Add new service (e.g., Emergency Consultation)"
            className="flex-1 min-w-[180px] rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
          />
          <input
            type="text"
            value={newSvcPrice}
            onChange={(e) => setNewSvcPrice(e.target.value)}
            placeholder="Price (e.g., $120)"
            className="w-32 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
          >
            <Plus className="h-3.5 w-3.5" /> Add Service
          </button>
        </form>
      </div>

      {/* 5. Greeting, Hours & Custom Rules */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <label className="block text-xs text-slate-300">
          Opening Greeting
          <input
            type="text"
            value={blocks.custom_greeting}
            onChange={(e) => setBlocks({ ...blocks, custom_greeting: e.target.value })}
            onBlur={() => void persistBlocks(blocks, "Greeting updated")}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
          />
        </label>
        <label className="block text-xs text-slate-300">
          Business Hours Summary
          <input
            type="text"
            value={blocks.business_hours}
            onChange={(e) => setBlocks({ ...blocks, business_hours: e.target.value })}
            onBlur={() => void persistBlocks(blocks, "Business hours updated")}
            placeholder="Mon-Fri 9 AM - 6 PM, Sat 10 AM - 2 PM"
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
          />
        </label>
      </div>

      <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-900/50 p-3.5">
        <p className="text-xs font-semibold text-white">5. Custom Rules &amp; FAQs (ON/OFF)</p>
        {blocks.custom_rules.map((rule, idx) => (
          <div key={rule.id} className="flex items-center gap-2 text-xs rounded border border-slate-800 bg-slate-950 px-3 py-1.5">
            <button
              type="button"
              onClick={() => {
                const updated = blocks.custom_rules.map((r, i) => (i === idx ? { ...r, enabled: !r.enabled } : r));
                void persistBlocks({ ...blocks, custom_rules: updated }, "Rule toggled");
              }}
              className={`rounded px-2 py-0.5 text-[10px] font-bold ${rule.enabled ? "bg-emerald-600 text-white" : "bg-slate-800 text-slate-400"}`}
            >
              {rule.enabled ? "ON" : "OFF"}
            </button>
            <span className="flex-1 text-slate-200">{rule.text}</span>
            <button
              type="button"
              onClick={() => {
                const updated = blocks.custom_rules.filter((_, i) => i !== idx);
                void persistBlocks({ ...blocks, custom_rules: updated }, "Rule removed");
              }}
              className="text-slate-400 hover:text-rose-400"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
        <form onSubmit={handleAddRule} className="flex gap-2">
          <input
            type="text"
            value={newRuleText}
            onChange={(e) => setNewRuleText(e.target.value)}
            placeholder="Add custom rule (e.g., Always ask if they are a new or returning patient)"
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-700"
          >
            <Plus className="h-3.5 w-3.5" /> Add Rule
          </button>
        </form>
      </div>

      {/* 6. Collapsible Live Compiled Prompt Preview (Collapsed by Default) */}
      <div className="rounded-lg border border-slate-800 bg-slate-900/40">
        <button
          type="button"
          onClick={() => setShowCompiled((v) => !v)}
          className="w-full flex items-center justify-between px-3.5 py-2.5 text-xs font-semibold text-slate-300 hover:text-white"
        >
          <span>View Compiled Prompt (Advanced)</span>
          {showCompiled ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
        {showCompiled && (
          <pre className="border-t border-slate-800 p-3.5 text-[11px] text-emerald-200 whitespace-pre-wrap font-mono bg-slate-950/90 rounded-b-lg max-h-64 overflow-y-auto">
            {compiledPrompt}
          </pre>
        )}
      </div>
    </div>
  );
}
