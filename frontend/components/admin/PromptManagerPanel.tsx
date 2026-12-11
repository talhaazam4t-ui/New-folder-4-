"use client";

import React, { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { getAuthToken } from "@/lib/auth";
import { CheckCircle2, FileCode2, GitCompare, History, Play, Plus, RotateCcw, ShieldCheck } from "lucide-react";

interface PromptItem {
  id: string;
  scope_layer: string;
  service_key: string;
  niche_key: string;
  tenant_id: string | null;
  name: string;
  version: number;
  status: string;
  template_text: string;
  variables: string[];
  notes: string | null;
  updated_at: string | null;
}

const SERVICES = [
  { key: "whatsapp_automation", label: "WhatsApp Automation" },
  { key: "retell_receptionist", label: "Retell AI Call Receptionist" },
  { key: "lead_generation", label: "Lead Generation & Qualification" },
];

const NICHES = [
  { key: "healthcare_dental", label: "Healthcare & Dental" },
  { key: "ecommerce", label: "E-commerce" },
  { key: "real_estate", label: "Real Estate" },
  { key: "hotels_hospitality", label: "Hotels & Hospitality" },
  { key: "professional_services", label: "Professional Services" },
  { key: "general_business", label: "General Business" },
];

const LAYERS = ["platform", "service", "niche", "tenant"] as const;

export function PromptManagerPanel() {
  const [prompts, setPrompts] = useState<PromptItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [scopeLayer, setScopeLayer] = useState<string>("niche");
  const [serviceKey, setServiceKey] = useState<string>("whatsapp_automation");
  const [nicheKey, setNicheKey] = useState<string>("healthcare_dental");
  const [name, setName] = useState<string>("");
  const [templateText, setTemplateText] = useState<string>("");
  const [notes, setNotes] = useState<string>("");

  const [previewVars, setPreviewVars] = useState<string>(
    '{"business_name": "SmileCare Dental", "booking_link": "https://cal.com/talha-azam-jhhqzd/30min"}'
  );
  const [compiledPreview, setCompiledPreview] = useState<string>("");
  const [compareA, setCompareA] = useState<string>("");
  const [compareB, setCompareB] = useState<string>("");
  const [diffText, setDiffText] = useState<string>("");

  const loadPrompts = async () => {
    if (!getAuthToken()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<PromptItem[]>("/api/v1/prompts");
      setPrompts(res.data || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load prompts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadPrompts();
  }, []);

  const handleCreateDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!getAuthToken()) return;
    setError(null);
    setNotice(null);
    try {
      await apiRequest("/api/v1/prompts", {
        method: "POST",
        body: JSON.stringify({
          scope_layer: scopeLayer,
          service_key: scopeLayer === "platform" || scopeLayer === "niche" ? "all" : serviceKey,
          niche_key: scopeLayer === "platform" || scopeLayer === "service" ? "all" : nicheKey,
          name: name.trim() || `${scopeLayer} prompt`,
          template_text: templateText,
          notes: notes.trim() || null,
        }),
      });
      setName("");
      setTemplateText("");
      setNotes("");
      setNotice("Draft prompt created.");
      await loadPrompts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create draft");
    }
  };

  const handleTransition = async (id: string, targetStatus: string) => {
    if (!getAuthToken()) return;
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/api/v1/prompts/${id}/transition`, {
        method: "POST",
        body: JSON.stringify({ target_status: targetStatus }),
      });
      setNotice(`Prompt moved to ${targetStatus}.`);
      await loadPrompts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Transition failed");
    }
  };

  const handleRollback = async (id: string) => {
    if (!getAuthToken()) return;
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/api/v1/prompts/${id}/rollback`, { method: "POST" });
      setNotice("Rolled back production prompt.");
      await loadPrompts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rollback failed");
    }
  };

  const handleEvaluate = async (id: string) => {
    if (!getAuthToken()) return;
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<{ passed: boolean; passed_count: number; total: number; pass_rate: number }>(
        `/api/v1/prompts/${id}/evaluate`,
        { method: "POST" }
      );
      const d = res.data;
      setNotice(
        d
          ? `Evaluation ${d.passed ? "PASSED" : "FAILED"}: ${d.passed_count}/${d.total} (${d.pass_rate}%)`
          : "Evaluation finished."
      );
      await loadPrompts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation failed");
    }
  };

  const handlePreview = async (includeDrafts: boolean) => {
    if (!getAuthToken()) return;
    setError(null);
    try {
      const parsedVars = JSON.parse(previewVars || "{}");
      const res = await apiRequest<{ compiled_prompt: string }>("/api/v1/prompts/preview", {
        method: "POST",
        body: JSON.stringify({
          service_key: serviceKey,
          niche_key: nicheKey,
          variables: parsedVars,
          include_drafts: includeDrafts,
        }),
      });
      setCompiledPreview(res.data?.compiled_prompt || "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed (check JSON variables)");
    }
  };

  const handleCompare = async () => {
    if (!getAuthToken() || !compareA || !compareB) return;
    setError(null);
    try {
      const res = await apiRequest<{ unified_diff: string }>(
        `/api/v1/prompts/compare?v1_id=${encodeURIComponent(compareA)}&v2_id=${encodeURIComponent(compareB)}`
      );
      setDiffText(res.data?.unified_diff || "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Compare failed");
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              4-Layer Versioned Prompt Manager
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Layers: Platform Safety &rarr; Service &rarr; Niche &rarr; Tenant. No API secrets or RBAC rules inside prompts.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadPrompts()}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800"
          >
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>

        {error && (
          <div className="mt-3 rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}
        {notice && (
          <div className="mt-3 rounded-lg border border-emerald-500/40 bg-emerald-950/40 px-3 py-2 text-xs text-emerald-200">
            {notice}
          </div>
        )}

        <form onSubmit={handleCreateDraft} className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Layer</label>
            <select
              value={scopeLayer}
              onChange={(e) => setScopeLayer(e.target.value)}
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white"
            >
              {LAYERS.map((l) => (
                <option key={l} value={l}>
                  {l.toUpperCase()}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Service</label>
            <select
              value={serviceKey}
              onChange={(e) => setServiceKey(e.target.value)}
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white"
            >
              {SERVICES.map((s) => (
                <option key={s.key} value={s.key}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Niche</label>
            <select
              value={nicheKey}
              onChange={(e) => setNicheKey(e.target.value)}
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white"
            >
              {NICHES.map((n) => (
                <option key={n.key} value={n.key}>
                  {n.label}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-2">
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Prompt Name</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Dental WhatsApp Receptionist v1"
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white"
            />
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Notes</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Change summary"
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white"
            />
          </div>

          <div className="md:col-span-3">
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">
              Template Text (supports {"{{variable}}"} placeholders)
            </label>
            <textarea
              required
              rows={4}
              value={templateText}
              onChange={(e) => setTemplateText(e.target.value)}
              placeholder="Greet {{business_name}} visitors clearly and offer {{booking_link}}."
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs font-mono text-white"
            />
          </div>

          <div className="md:col-span-3 flex flex-wrap gap-2">
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              <Plus className="h-3.5 w-3.5" /> Save Draft Version
            </button>
            <button
              type="button"
              onClick={() => void handlePreview(false)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800"
            >
              <Play className="h-3.5 w-3.5" /> Preview Production Stack
            </button>
            <button
              type="button"
              onClick={() => void handlePreview(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs font-semibold text-amber-200 hover:bg-amber-500/20"
            >
              <FileCode2 className="h-3.5 w-3.5" /> Preview Including Drafts
            </button>
          </div>
        </form>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2">
          <div className="text-xs font-bold text-slate-200">Preview Variables (JSON) &amp; Compiled 4-Layer Output</div>
          <textarea
            rows={2}
            value={previewVars}
            onChange={(e) => setPreviewVars(e.target.value)}
            className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-[11px] font-mono text-slate-200"
          />
          <pre className="max-h-56 overflow-auto rounded-lg border border-slate-800 bg-slate-900 p-3 text-[11px] text-emerald-200 whitespace-pre-wrap">
            {compiledPreview || "Click 'Preview Production Stack' to inspect the 4-layer compiled prompt."}
          </pre>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2">
          <div className="text-xs font-bold text-slate-200 flex items-center gap-1.5">
            <GitCompare className="h-3.5 w-3.5 text-sky-400" /> Compare Versions
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              value={compareA}
              onChange={(e) => setCompareA(e.target.value)}
              className="flex-1 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">Select v1...</option>
              {prompts.map((p) => (
                <option key={p.id} value={p.id}>
                  v{p.version} ({p.status}) - {p.name}
                </option>
              ))}
            </select>
            <select
              value={compareB}
              onChange={(e) => setCompareB(e.target.value)}
              className="flex-1 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">Select v2...</option>
              {prompts.map((p) => (
                <option key={p.id} value={p.id}>
                  v{p.version} ({p.status}) - {p.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void handleCompare()}
              className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500"
            >
              Diff
            </button>
          </div>
          <pre className="max-h-48 overflow-auto rounded-lg border border-slate-800 bg-slate-900 p-3 text-[11px] text-slate-300 whitespace-pre-wrap">
            {diffText || "Select two versions and click Diff."}
          </pre>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
        <div className="text-xs font-bold text-slate-200 flex items-center gap-1.5 mb-3">
          <History className="h-3.5 w-3.5 text-emerald-400" /> Version History ({prompts.length})
        </div>
        <div className="space-y-2">
          {prompts.map((p) => (
            <div
              key={p.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900/70 p-3 text-xs"
            >
              <div>
                <div className="font-semibold text-white">
                  {p.name} <span className="text-slate-400">v{p.version}</span>{" "}
                  <span className="ml-1 rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-emerald-300">
                    {p.status}
                  </span>
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  Layer: {p.scope_layer} | Service: {p.service_key} | Niche: {p.niche_key}
                </div>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() => void handleEvaluate(p.id)}
                  className="inline-flex items-center gap-1 rounded border border-violet-500/40 bg-violet-500/10 px-2.5 py-1 text-[11px] font-semibold text-violet-300 hover:bg-violet-500/20"
                >
                  <Play className="h-3 w-3" /> Run Eval
                </button>
                {p.status === "draft" && (
                  <button
                    type="button"
                    onClick={() => void handleTransition(p.id, "testing")}
                    className="rounded border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-[11px] font-semibold text-sky-300 hover:bg-sky-500/20"
                  >
                    Mark Testing
                  </button>
                )}
                {(p.status === "draft" || p.status === "testing") && (
                  <button
                    type="button"
                    onClick={() => void handleTransition(p.id, "approved")}
                    className="rounded border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 text-[11px] font-semibold text-amber-300 hover:bg-amber-500/20"
                  >
                    Approve
                  </button>
                )}
                {p.status !== "production" && (
                  <button
                    type="button"
                    onClick={() => void handleTransition(p.id, "production")}
                    className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-500"
                  >
                    <CheckCircle2 className="h-3 w-3" /> Activate Prod
                  </button>
                )}
                {p.status === "archived" && (
                  <button
                    type="button"
                    onClick={() => void handleRollback(p.id)}
                    className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] font-semibold text-slate-200 hover:bg-slate-700"
                  >
                    <RotateCcw className="h-3 w-3" /> Rollback
                  </button>
                )}
              </div>
            </div>
          ))}
          {prompts.length === 0 && !loading && (
            <div className="text-xs text-slate-500 py-4 text-center">
              No custom prompt versions saved yet. Built-in Platform, Service, and Niche baselines are active.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
