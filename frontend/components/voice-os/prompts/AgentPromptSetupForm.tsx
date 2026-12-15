"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Eye, Layers, Save, Search, Sparkles } from "lucide-react";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosPromptTemplate, VosPromptVariables, VosTenantConfig } from "@/lib/voice-os/types";

interface AgentPromptSetupFormProps {
  tenantConfig: VosTenantConfig;
  mode: "client" | "admin";
  onSaved?: (compiledPrompt: string, updatedConfig: VosTenantConfig) => void | Promise<void>;
}

function summarizeBusinessHours(hours: VosTenantConfig["business_hours"] | undefined): string {
  if (!hours || typeof hours !== "object") return "Monday through Friday 9 AM to 5 PM";
  const openDays = Object.entries(hours)
    .filter(([, sched]) => sched && !sched.closed)
    .map(([day, sched]) => `${day.slice(0, 3).toUpperCase()} ${sched.open}-${sched.close}`);
  return openDays.length > 0 ? openDays.join(", ") : "Monday through Friday 9 AM to 5 PM";
}

const NICHE_CATEGORIES = [
  { id: "", label: "All Categories" },
  { id: "healthcare", label: "Healthcare & Dental" },
  { id: "local_services", label: "Local & Home Services" },
  { id: "real_estate", label: "Real Estate & Mortgage" },
  { id: "legal", label: "Legal & Compliance" },
  { id: "sales_marketing", label: "Sales & Marketing" },
  { id: "reception_support", label: "Reception & Support" },
  { id: "finance_accounting", label: "Finance & Insurance" },
  { id: "travel_hospitality", label: "Restaurants & Travel" },
];

export function AgentPromptSetupForm({ tenantConfig, mode, onSaved }: AgentPromptSetupFormProps) {
  const { pushToast } = useVosToast();
  const [templates, setTemplates] = useState<VosPromptTemplate[]>([]);
  const [pickerTab, setPickerTab] = useState<"core" | "niches">("niches");
  const [nicheItems, setNicheItems] = useState<
    Array<{ niche_name: string; slug: string; category: string; file_path: string }>
  >([]);
  const [nicheTotal, setNicheTotal] = useState(0);
  const [nicheQuery, setNicheQuery] = useState("");
  const [nicheCategory, setNicheCategory] = useState("");
  const [loadingNiches, setLoadingNiches] = useState(false);
  const [selectedSlug, setSelectedSlug] = useState("general_business");
  const [selectedLabel, setSelectedLabel] = useState("General Business Receptionist");
  const [variables, setVariables] = useState<VosPromptVariables>({
    business_name: tenantConfig.business_name || "",
    agent_name: "Alex",
    business_hours: summarizeBusinessHours(tenantConfig.business_hours),
    services_offered:
      (tenantConfig.services || []).map((s) => s.name).filter(Boolean).join(", ") ||
      "General consultations and scheduling",
    booking_link: tenantConfig.booking_enabled ? "our built-in appointment calendar" : "callback scheduling",
    transfer_number: tenantConfig.human_fallback_phone_e164 || "our live specialist",
    custom_notes: "Always confirm phone numbers digit by digit.",
  });
  const [compiledPrompt, setCompiledPrompt] = useState(tenantConfig.custom_system_prompt || "");
  const [previewing, setPreviewing] = useState(false);
  const [saving, setSaving] = useState(false);

  const loadNicheLibrary = useCallback(async (q: string, cat: string) => {
    setLoadingNiches(true);
    try {
      const res = await voiceOsApi.promptTemplates.listNiches({
        q: q.trim() || undefined,
        category: cat || undefined,
        limit: 80,
      });
      setNicheItems(res.items || []);
      setNicheTotal(res.total_available || res.count || 0);
    } catch {
      setNicheItems([]);
    } finally {
      setLoadingNiches(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await voiceOsApi.promptTemplates.list();
        if (active && res.items.length > 0) {
          setTemplates(res.items);
          setSelectedSlug(res.items[0].slug);
          setSelectedLabel(res.items[0].industry_name);
        }
      } catch {
        // Non-fatal; user can still edit prompt text directly
      }
    })();
    void loadNicheLibrary("", "");
    return () => {
      active = false;
    };
  }, [loadNicheLibrary]);

  const handleSelectAndPreview = async (slug: string, label: string) => {
    setSelectedSlug(slug);
    setSelectedLabel(label);
    setPreviewing(true);
    try {
      const res = await voiceOsApi.promptTemplates.preview(slug, variables);
      setCompiledPrompt(res.compiled_prompt);
      pushToast({ kind: "success", title: `Loaded prompt: ${label}` });
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Preview failed",
        message: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setPreviewing(false);
    }
  };

  const handlePreview = async () => {
    setPreviewing(true);
    try {
      const res = await voiceOsApi.promptTemplates.preview(selectedSlug, variables);
      setCompiledPrompt(res.compiled_prompt);
      pushToast({ kind: "success", title: "Compiled prompt preview ready" });
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Preview failed",
        message: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setPreviewing(false);
    }
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const payload = {
        template_slug: selectedSlug,
        variables,
        edited_prompt: compiledPrompt.trim() || undefined,
      };
      const res =
        mode === "admin"
          ? await voiceOsApi.admin.saveTenantPromptSetup(tenantConfig.tenant_id, payload)
          : await voiceOsApi.promptTemplates.saveClientSetup(payload);
      setCompiledPrompt(res.custom_system_prompt);
      pushToast({ kind: "success", title: "AI Receptionist prompt saved" });
      if (onSaved) {
        await onSaved(res.custom_system_prompt, res.tenant_config);
      }
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Failed to save prompt",
        message: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-emerald-600" />
          <div>
            <h3 className="text-base font-bold text-slate-900">Agent Prompt Setup (Industry Templates)</h3>
            <p className="text-xs text-slate-500">
              Select an industry flow, fill your 7 business details, preview Kokoro-friendly speech, and save directly.
            </p>
          </div>
        </div>
      </div>

      {/* Step 1: Select Industry Template OR Search 655 Niche Library */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-xs font-semibold text-slate-700">
              1. Pick Template — Selected: <span className="text-emerald-700 font-bold">{selectedLabel}</span>
            </p>
          </div>
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-[11px] font-semibold">
            <button
              type="button"
              onClick={() => setPickerTab("niches")}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 transition ${
                pickerTab === "niches" ? "bg-emerald-600 text-white shadow-sm" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Layers className="h-3 w-3" />
              655 Niche Library ({nicheTotal || 655})
            </button>
            <button
              type="button"
              onClick={() => setPickerTab("core")}
              className={`rounded-md px-2.5 py-1 transition ${
                pickerTab === "core" ? "bg-emerald-600 text-white shadow-sm" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              5 Core Templates
            </button>
          </div>
        </div>

        {pickerTab === "niches" ? (
          <div className="space-y-2.5 rounded-xl border border-slate-200 bg-slate-50/70 p-3">
            <div className="flex flex-wrap gap-2">
              <div className="relative flex-1 min-w-[180px]">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
                <input
                  value={nicheQuery}
                  onChange={(e) => setNicheQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      void loadNicheLibrary(nicheQuery, nicheCategory);
                    }
                  }}
                  placeholder="Search 655 niches (e.g. dental, hvac, medspa, roofing, salon)..."
                  className="w-full rounded-lg border border-slate-300 bg-white pl-8 pr-3 py-1.5 text-xs text-slate-900 focus:border-emerald-500 focus:outline-none"
                />
              </div>
              <select
                value={nicheCategory}
                onChange={(e) => {
                  setNicheCategory(e.target.value);
                  void loadNicheLibrary(nicheQuery, e.target.value);
                }}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              >
                {NICHE_CATEGORIES.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => void loadNicheLibrary(nicheQuery, nicheCategory)}
                className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                Search
              </button>
            </div>

            {loadingNiches ? (
              <p className="py-4 text-center text-xs text-slate-500">Loading 655 voice niche templates...</p>
            ) : nicheItems.length === 0 ? (
              <p className="py-4 text-center text-xs text-slate-500">No matching niches found. Try another keyword.</p>
            ) : (
              <div className="grid max-h-56 gap-2 overflow-y-auto pr-1 sm:grid-cols-2 lg:grid-cols-3">
                {nicheItems.map((item) => {
                  const active = selectedSlug === item.slug;
                  return (
                    <button
                      key={item.slug}
                      type="button"
                      onClick={() => void handleSelectAndPreview(item.slug, item.niche_name)}
                      className={`rounded-lg border p-2.5 text-left transition ${
                        active
                          ? "border-emerald-600 bg-emerald-50 ring-1 ring-emerald-600"
                          : "border-slate-200 bg-white hover:border-emerald-400 hover:bg-emerald-50/30"
                      }`}
                    >
                      <p className="text-xs font-bold text-slate-900 line-clamp-2">{item.niche_name}</p>
                      <span className="mt-1 inline-block rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-600">
                        {item.category.replace(/_/g, " ")}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        ) : (
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {templates.map((tpl) => {
              const active = selectedSlug === tpl.slug;
              return (
                <button
                  key={tpl.slug}
                  type="button"
                  onClick={() => void handleSelectAndPreview(tpl.slug, tpl.industry_name)}
                  className={`rounded-xl border p-3 text-left transition ${
                    active
                      ? "border-emerald-600 bg-emerald-50/70 ring-1 ring-emerald-600"
                      : "border-slate-200 bg-white hover:bg-slate-50"
                  }`}
                >
                  <p className="text-xs font-bold text-slate-900">{tpl.industry_name}</p>
                  <p className="mt-1 text-[11px] text-slate-500 line-clamp-2">{tpl.description}</p>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Step 2: 7 Business Fields */}
      <div>
        <p className="text-xs font-semibold text-slate-700 mb-2">2. Business Details</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-xs font-semibold text-slate-700">
            Business Name
            <input
              type="text"
              value={variables.business_name}
              onChange={(e) => setVariables({ ...variables, business_name: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              placeholder="Acme Dental Clinic"
            />
          </label>
          <label className="text-xs font-semibold text-slate-700">
            AI Receptionist Name
            <input
              type="text"
              value={variables.agent_name}
              onChange={(e) => setVariables({ ...variables, agent_name: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              placeholder="Alex"
            />
          </label>
          <label className="text-xs font-semibold text-slate-700">
            Business Hours
            <input
              type="text"
              value={variables.business_hours}
              onChange={(e) => setVariables({ ...variables, business_hours: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              placeholder="Mon-Fri 9 AM to 5 PM"
            />
          </label>
          <label className="text-xs font-semibold text-slate-700">
            Services Offered
            <input
              type="text"
              value={variables.services_offered}
              onChange={(e) => setVariables({ ...variables, services_offered: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              placeholder="Consultations, Cleanings, Emergency Care"
            />
          </label>
          <label className="text-xs font-semibold text-slate-700">
            Booking Link or Calendar Note
            <input
              type="text"
              value={variables.booking_link}
              onChange={(e) => setVariables({ ...variables, booking_link: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              placeholder="our built-in appointment calendar"
            />
          </label>
          <label className="text-xs font-semibold text-slate-700">
            Human Transfer Number
            <input
              type="text"
              value={variables.transfer_number}
              onChange={(e) => setVariables({ ...variables, transfer_number: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-mono"
              placeholder="+14155550199"
            />
          </label>
        </div>
        <label className="mt-3 block text-xs font-semibold text-slate-700">
          Custom Notes & Policies
          <input
            type="text"
            value={variables.custom_notes}
            onChange={(e) => setVariables({ ...variables, custom_notes: e.target.value })}
            className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            placeholder="Free initial estimates; never quote final surgery pricing."
          />
        </label>
      </div>

      {/* Step 3: Preview & Optional Direct Edit */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-semibold text-slate-700">
            3. Compiled Kokoro-Friendly Prompt (Preview or Edit Directly)
          </p>
          <button
            type="button"
            onClick={() => void handlePreview()}
            disabled={previewing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-60"
          >
            <Eye className="h-3.5 w-3.5" />
            {previewing ? "Compiling..." : "Preview Compiled Prompt"}
          </button>
        </div>
        <textarea
          rows={5}
          value={compiledPrompt}
          onChange={(e) => setCompiledPrompt(e.target.value)}
          placeholder="Click 'Preview Compiled Prompt' to inject your business fields, or edit directly..."
          className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs leading-relaxed text-slate-800"
        />
      </div>

      <div className="flex justify-end">
        <button
          type="button"
          onClick={() => void handleSave()}
          disabled={saving}
          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-60"
        >
          <Save className="h-3.5 w-3.5" />
          {saving ? "Saving..." : "Save Agent Prompt"}
        </button>
      </div>
    </div>
  );
}
