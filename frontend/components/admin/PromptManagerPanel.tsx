"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "@/lib/api";
import { getAuthToken } from "@/lib/auth";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Edit3,
  Eye,
  FileCode2,
  Filter,
  GitCompare,
  History,
  Info,
  Play,
  Plus,
  RotateCcw,
  Save,
  ShieldAlert,
  ShieldCheck,
  X,
  XCircle,
} from "lucide-react";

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

interface CatalogOption {
  key: string;
  label: string;
}

interface PromptCatalogData {
  scope_layers: string[];
  statuses: string[];
  services: CatalogOption[];
  niches: CatalogOption[];
  platform_safety_baseline: string;
}

interface TenantOption {
  id: string;
  name: string;
  slug?: string;
  industry?: string;
  status?: string;
}

interface PromptEvalCase {
  id: string;
  category: string;
  passed: boolean;
  detail: string;
}

interface PromptEvalResult {
  prompt_id: string;
  prompt_name?: string;
  version: number;
  service_key: string;
  niche_key: string;
  passed: boolean;
  passed_count: number;
  failed_count: number;
  total: number;
  pass_rate: number;
  latency_ms: number;
  cases: PromptEvalCase[];
}

interface PreviewLayerMeta {
  version: number;
  source: string;
}

interface PromptPreviewResult {
  service_key: string;
  niche_key: string;
  tenant_id: string | null;
  layers?: Record<string, PreviewLayerMeta>;
  compiled_prompt: string;
}

interface CompareResult {
  v1?: { id: string; version: number; status: string; name: string };
  v2?: { id: string; version: number; status: string; name: string };
  unified_diff: string;
}

const DEFAULT_SERVICES: CatalogOption[] = [
  { key: "whatsapp_automation", label: "WhatsApp Automation" },
  { key: "retell_receptionist", label: "Retell AI Call Receptionist" },
  { key: "lead_generation", label: "Lead Generation & Qualification" },
];

const DEFAULT_NICHES: CatalogOption[] = [
  { key: "healthcare_dental", label: "Healthcare & Dental" },
  { key: "ecommerce", label: "E-commerce" },
  { key: "real_estate", label: "Real Estate" },
  { key: "hotels_hospitality", label: "Hotels & Hospitality" },
  { key: "professional_services", label: "Professional Services" },
  { key: "general_business", label: "General Business" },
];

const DEFAULT_LAYERS = ["platform", "service", "niche", "tenant"];
const DEFAULT_STATUSES = ["draft", "testing", "approved", "production", "archived"];

export function PromptManagerPanel() {
  const [prompts, setPrompts] = useState<PromptItem[]>([]);
  const [tenants, setTenants] = useState<TenantOption[]>([]);
  const [catalog, setCatalog] = useState<PromptCatalogData>({
    scope_layers: DEFAULT_LAYERS,
    statuses: DEFAULT_STATUSES,
    services: DEFAULT_SERVICES,
    niches: DEFAULT_NICHES,
    platform_safety_baseline: "",
  });

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Collapsible 4-Layer Hierarchy Guide & Safety Baseline
  const [showGuide, setShowGuide] = useState(false);

  // Create Draft & Preview form state (serviceKey & nicheKey ALWAYS stay concrete keys, never "all")
  const [scopeLayer, setScopeLayer] = useState<string>("niche");
  const [serviceKey, setServiceKey] = useState<string>("whatsapp_automation");
  const [nicheKey, setNicheKey] = useState<string>("healthcare_dental");
  const [tenantId, setTenantId] = useState<string>("");
  const [name, setName] = useState<string>("");
  const [templateText, setTemplateText] = useState<string>("");
  const [notes, setNotes] = useState<string>("");

  // Preview state
  const [previewVars, setPreviewVars] = useState<string>(
    '{"business_name": "SmileCare Dental", "booking_link": "https://cal.com/talha-azam-jhhqzd/30min"}'
  );
  const [compiledPreview, setCompiledPreview] = useState<string>("");
  const [previewLayers, setPreviewLayers] = useState<Record<string, PreviewLayerMeta> | null>(null);
  const [previewing, setPreviewing] = useState(false);

  // Compare state
  const [compareA, setCompareA] = useState<string>("");
  const [compareB, setCompareB] = useState<string>("");
  const [diffText, setDiffText] = useState<string>("");
  const [compareMeta, setCompareMeta] = useState<string>("");
  const [comparing, setComparing] = useState(false);

  // Evaluation breakdown state
  const [evalResult, setEvalResult] = useState<PromptEvalResult | null>(null);
  const [evaluatingId, setEvaluatingId] = useState<string | null>(null);

  // Version History filters, inline template viewer, and inline draft editor
  const [filterLayer, setFilterLayer] = useState<string>("all");
  const [filterService, setFilterService] = useState<string>("any");
  const [filterNiche, setFilterNiche] = useState<string>("any");
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [expandedPromptId, setExpandedPromptId] = useState<string | null>(null);
  const [editingPromptId, setEditingPromptId] = useState<string | null>(null);
  const [editName, setEditName] = useState<string>("");
  const [editTemplateText, setEditTemplateText] = useState<string>("");
  const [editNotes, setEditNotes] = useState<string>("");
  const [updatingDraft, setUpdatingDraft] = useState(false);

  const tenantNameMap = useMemo(() => {
    const map: Record<string, string> = {};
    for (const t of tenants) {
      map[t.id] = t.name;
    }
    return map;
  }, [tenants]);

  const loadAllData = useCallback(async () => {
    if (!getAuthToken()) return;
    setLoading(true);
    setError(null);
    try {
      const [promptsRes, catalogRes, tenantsRes] = await Promise.all([
        apiRequest<PromptItem[]>("/api/v1/prompts"),
        apiRequest<PromptCatalogData>("/api/v1/prompts/catalog"),
        apiRequest<TenantOption[]>("/api/v1/admin/tenants"),
      ]);

      if (promptsRes.success === false && promptsRes.error) {
        setError(promptsRes.error.message || "Failed to load prompts");
      } else {
        setPrompts(Array.isArray(promptsRes.data) ? promptsRes.data : []);
      }

      if (catalogRes.success && catalogRes.data) {
        const cat = catalogRes.data;
        setCatalog({
          scope_layers: cat.scope_layers?.length ? cat.scope_layers : DEFAULT_LAYERS,
          statuses: cat.statuses?.length ? cat.statuses : DEFAULT_STATUSES,
          services: cat.services?.length ? cat.services : DEFAULT_SERVICES,
          niches: cat.niches?.length ? cat.niches : DEFAULT_NICHES,
          platform_safety_baseline: cat.platform_safety_baseline || "",
        });
        if (cat.services?.length) {
          setServiceKey((prev) =>
            cat.services.some((s) => s.key === prev) ? prev : cat.services[0].key
          );
        }
        if (cat.niches?.length) {
          setNicheKey((prev) =>
            cat.niches.some((n) => n.key === prev) ? prev : cat.niches[0].key
          );
        }
      }

      if (tenantsRes.success && Array.isArray(tenantsRes.data)) {
        setTenants(tenantsRes.data);
        if (tenantsRes.data.length > 0) {
          setTenantId((prev) => prev || tenantsRes.data![0].id);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load prompt registry");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadPromptsOnly = async () => {
    if (!getAuthToken()) return;
    setLoading(true);
    try {
      const res = await apiRequest<PromptItem[]>("/api/v1/prompts");
      if (res.success === false && res.error) {
        setError(res.error.message || "Failed to load prompts");
      } else {
        setPrompts(Array.isArray(res.data) ? res.data : []);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAllData();
  }, [loadAllData]);

  const serviceDisabledOnSave = scopeLayer === "platform" || scopeLayer === "niche";
  const nicheDisabledOnSave = scopeLayer === "platform" || scopeLayer === "service";

  const handleCreateDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!getAuthToken()) return;
    setError(null);
    setNotice(null);

    if (scopeLayer === "tenant" && !tenantId) {
      setError("Please select a target Client Workspace (tenant) for a Tenant-layer prompt.");
      return;
    }

    setSaving(true);
    try {
      const res = await apiRequest<PromptItem>("/api/v1/prompts", {
        method: "POST",
        body: JSON.stringify({
          scope_layer: scopeLayer,
          service_key: scopeLayer === "platform" || scopeLayer === "niche" ? "all" : serviceKey,
          niche_key: scopeLayer === "platform" || scopeLayer === "service" ? "all" : nicheKey,
          tenant_id: scopeLayer === "tenant" ? tenantId : null,
          name: name.trim() || `${scopeLayer} prompt`,
          template_text: templateText,
          notes: notes.trim() || null,
        }),
      });
      if (!res.success || res.error) {
        setError(res.error?.message || "Failed to create draft prompt.");
        return;
      }
      setName("");
      setTemplateText("");
      setNotes("");
      setNotice(`Draft prompt v${res.data?.version ?? 1} created cleanly.`);
      await loadPromptsOnly();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create draft");
    } finally {
      setSaving(false);
    }
  };

  const handleTransition = async (id: string, targetStatus: string) => {
    if (!getAuthToken()) return;
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<PromptItem>(`/api/v1/prompts/${id}/transition`, {
        method: "POST",
        body: JSON.stringify({ target_status: targetStatus }),
      });
      if (!res.success || res.error) {
        setError(res.error?.message || `Failed to move prompt to ${targetStatus}.`);
        return;
      }
      setNotice(`Prompt moved to ${targetStatus}.`);
      await loadPromptsOnly();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Transition failed");
    }
  };

  const handleRollback = async (id: string) => {
    if (!getAuthToken()) return;
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<PromptItem>(`/api/v1/prompts/${id}/rollback`, {
        method: "POST",
      });
      if (!res.success || res.error) {
        setError(res.error?.message || "Rollback failed.");
        return;
      }
      setNotice(`Rolled back production prompt to v${res.data?.version ?? "selected"}.`);
      await loadPromptsOnly();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rollback failed");
    }
  };

  const handleEvaluate = async (prompt: PromptItem) => {
    if (!getAuthToken()) return;
    setError(null);
    setNotice(null);
    setEvaluatingId(prompt.id);
    try {
      const res = await apiRequest<PromptEvalResult>(`/api/v1/prompts/${prompt.id}/evaluate`, {
        method: "POST",
      });
      if (!res.success || !res.data) {
        setError(res.error?.message || "Evaluation failed.");
        return;
      }
      const d = res.data;
      setEvalResult({ ...d, prompt_name: prompt.name });
      setNotice(
        `Evaluation ${d.passed ? "PASSED" : "FAILED"}: ${d.passed_count}/${d.total} (${d.pass_rate}%) in ${d.latency_ms}ms`
      );
      await loadPromptsOnly();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation failed");
    } finally {
      setEvaluatingId(null);
    }
  };

  const handlePreview = async (includeDrafts: boolean) => {
    if (!getAuthToken()) return;
    setError(null);
    setPreviewing(true);
    try {
      const parsedVars = JSON.parse(previewVars || "{}");
      const res = await apiRequest<PromptPreviewResult>("/api/v1/prompts/preview", {
        method: "POST",
        body: JSON.stringify({
          service_key: serviceKey,
          niche_key: nicheKey,
          tenant_id: scopeLayer === "tenant" && tenantId ? tenantId : null,
          variables: parsedVars,
          include_drafts: includeDrafts,
        }),
      });
      if (!res.success || !res.data) {
        setError(res.error?.message || "Preview failed.");
        return;
      }
      setCompiledPreview(res.data.compiled_prompt || "");
      setPreviewLayers(res.data.layers || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed (check JSON variables)");
    } finally {
      setPreviewing(false);
    }
  };

  const handleCompare = async () => {
    if (!getAuthToken() || !compareA || !compareB) {
      setError("Select two prompt versions to compare.");
      return;
    }
    setError(null);
    setComparing(true);
    try {
      const res = await apiRequest<CompareResult>(
        `/api/v1/prompts/compare?v1_id=${encodeURIComponent(compareA)}&v2_id=${encodeURIComponent(compareB)}`
      );
      if (!res.success || !res.data) {
        setError(res.error?.message || "Compare failed.");
        return;
      }
      const rawDiff = (res.data.unified_diff || "").trim();
      setDiffText(rawDiff || "(No textual differences)");
      if (res.data.v1 && res.data.v2) {
        setCompareMeta(
          `${res.data.v1.name} v${res.data.v1.version} (${res.data.v1.status}) vs ${res.data.v2.name} v${res.data.v2.version} (${res.data.v2.status})`
        );
      } else {
        setCompareMeta("");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Compare failed");
    } finally {
      setComparing(false);
    }
  };

  const startEditDraft = (p: PromptItem) => {
    setEditingPromptId(p.id);
    setExpandedPromptId(p.id);
    setEditName(p.name);
    setEditTemplateText(p.template_text);
    setEditNotes(p.notes || "");
    setError(null);
    setNotice(null);
  };

  const handleSaveEditDraft = async (promptId: string) => {
    if (!getAuthToken()) return;
    setError(null);
    setNotice(null);
    setUpdatingDraft(true);
    try {
      const res = await apiRequest<PromptItem>(`/api/v1/prompts/${promptId}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName.trim(),
          template_text: editTemplateText,
          notes: editNotes.trim() || null,
        }),
      });
      if (!res.success || res.error) {
        setError(res.error?.message || "Failed to update draft prompt.");
        return;
      }
      setEditingPromptId(null);
      setNotice("Draft prompt updated cleanly.");
      await loadPromptsOnly();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update draft prompt");
    } finally {
      setUpdatingDraft(false);
    }
  };

  const filteredPrompts = useMemo(() => {
    return prompts.filter((p) => {
      if (filterLayer !== "all" && p.scope_layer !== filterLayer) return false;
      if (filterService !== "any" && p.service_key !== filterService) return false;
      if (filterNiche !== "any" && p.niche_key !== filterNiche) return false;
      if (filterStatus !== "all" && p.status !== filterStatus) return false;
      return true;
    });
  }, [prompts, filterLayer, filterService, filterNiche, filterStatus]);

  const hasActiveFilters =
    filterLayer !== "all" ||
    filterService !== "any" ||
    filterNiche !== "any" ||
    filterStatus !== "all";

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
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowGuide((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800"
            >
              <Info className="h-3.5 w-3.5 text-emerald-400" />
              <span>{showGuide ? "Hide Hierarchy & Baseline" : "4-Layer Guide & Baseline"}</span>
              {showGuide ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
            <button
              type="button"
              onClick={() => void loadAllData()}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800"
            >
              {loading ? "Refreshing..." : "Refresh"}
            </button>
          </div>
        </div>

        {/* Collapsible 4-Layer Hierarchy Guide + Platform Safety Baseline Viewer */}
        {showGuide && (
          <div className="mt-4 rounded-xl border border-emerald-500/25 bg-slate-900/90 p-4 space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
              <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="font-bold text-emerald-400">1. Platform Layer</div>
                <p className="text-[11px] text-slate-400 mt-1">
                  Immutable safety rules + global admin addenda (`service=all`, `niche=all`).
                </p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="font-bold text-sky-400">2. Service Layer</div>
                <p className="text-[11px] text-slate-400 mt-1">
                  Channel behavior for WhatsApp, Retell Voice Receptionist, or Lead Gen (`niche=all`).
                </p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="font-bold text-amber-400">3. Niche Layer</div>
                <p className="text-[11px] text-slate-400 mt-1">
                  Industry guardrails (Dental, Real Estate, E-commerce, etc.) (`service=all`).
                </p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="font-bold text-violet-400">4. Tenant Layer</div>
                <p className="text-[11px] text-slate-400 mt-1">
                  Workspace-specific tone, hours, and sanitized `{"{{variable}}"}` bindings.
                </p>
              </div>
            </div>

            <div>
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-300 mb-1.5 flex items-center gap-1.5">
                <ShieldAlert className="h-3.5 w-3.5 text-emerald-400" />
                Immutable Platform Safety Baseline (Always Prepended)
              </div>
              <pre className="max-h-40 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-3 text-[11px] font-mono text-emerald-200 whitespace-pre-wrap">
                {catalog.platform_safety_baseline || "Loading platform safety baseline from catalog..."}
              </pre>
            </div>
          </div>
        )}

        {error && (
          <div className="mt-3 rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200 flex items-center justify-between gap-2">
            <span>{error}</span>
            <button type="button" onClick={() => setError(null)} className="text-rose-300 hover:text-white">
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
        {notice && (
          <div className="mt-3 rounded-lg border border-emerald-500/40 bg-emerald-950/40 px-3 py-2 text-xs text-emerald-200 flex items-center justify-between gap-2">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice(null)} className="text-emerald-300 hover:text-white">
              <X className="h-3.5 w-3.5" />
            </button>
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
              {catalog.scope_layers.map((l) => (
                <option key={l} value={l}>
                  {l.toUpperCase()}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">
              Service {serviceDisabledOnSave && <span className="text-amber-400 font-normal">(All Services on save)</span>}
            </label>
            <select
              value={serviceKey}
              disabled={serviceDisabledOnSave}
              onChange={(e) => setServiceKey(e.target.value)}
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {catalog.services.map((s) => (
                <option key={s.key} value={s.key}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">
              Niche {nicheDisabledOnSave && <span className="text-amber-400 font-normal">(All Niches on save)</span>}
            </label>
            <select
              value={nicheKey}
              disabled={nicheDisabledOnSave}
              onChange={(e) => setNicheKey(e.target.value)}
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {catalog.niches.map((n) => (
                <option key={n.key} value={n.key}>
                  {n.label}
                </option>
              ))}
            </select>
          </div>

          {scopeLayer === "tenant" && (
            <div className="md:col-span-3">
              <label className="block text-[11px] font-semibold text-emerald-300 mb-1">
                Target Client Workspace (Tenant) *
              </label>
              <select
                value={tenantId}
                onChange={(e) => setTenantId(e.target.value)}
                required
                className="w-full rounded-lg border border-emerald-500/40 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-400 focus:outline-none"
              >
                <option value="">Select a client workspace...</option>
                {tenants.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} {t.industry ? `(${t.industry})` : ""} — {t.status || "active"}
                  </option>
                ))}
              </select>
            </div>
          )}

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
              Template Text (supports {"{{variable}}"} placeholders, min 10 characters)
            </label>
            <textarea
              required
              minLength={10}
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
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" /> {saving ? "Saving Draft..." : "Save Draft Version"}
            </button>
            <button
              type="button"
              disabled={previewing}
              onClick={() => void handlePreview(false)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" /> Preview Production Stack
            </button>
            <button
              type="button"
              disabled={previewing}
              onClick={() => void handlePreview(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs font-semibold text-amber-200 hover:bg-amber-500/20 disabled:opacity-50"
            >
              <FileCode2 className="h-3.5 w-3.5" /> Preview Including Drafts
            </button>
          </div>
        </form>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-bold text-slate-200">
              Preview Variables (JSON) &amp; Compiled 4-Layer Output
            </div>
            <span className="text-[10px] font-mono text-slate-400">
              Context: {serviceKey} / {nicheKey}
              {scopeLayer === "tenant" && tenantId ? ` / ${tenantNameMap[tenantId] || tenantId}` : ""}
            </span>
          </div>
          <textarea
            rows={2}
            value={previewVars}
            onChange={(e) => setPreviewVars(e.target.value)}
            className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-[11px] font-mono text-slate-200"
          />
          {previewLayers && (
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(previewLayers).map(([layerName, meta]) => (
                <span
                  key={layerName}
                  className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] font-mono text-slate-300"
                >
                  {layerName}: v{meta.version} ({meta.source})
                </span>
              ))}
            </div>
          )}
          <pre className="max-h-56 overflow-auto rounded-lg border border-slate-800 bg-slate-900 p-3 text-[11px] text-emerald-200 whitespace-pre-wrap">
            {compiledPreview || "Click 'Preview Production Stack' to inspect the 4-layer compiled prompt."}
          </pre>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2.5">
          <div className="text-xs font-bold text-slate-200 flex items-center gap-1.5">
            <GitCompare className="h-3.5 w-3.5 text-sky-400" /> Compare Versions
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              value={compareA}
              onChange={(e) => setCompareA(e.target.value)}
              className="flex-1 min-w-[140px] rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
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
              className="flex-1 min-w-[140px] rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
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
              disabled={comparing || !compareA || !compareB}
              onClick={() => void handleCompare()}
              className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
            >
              {comparing ? "Diffing..." : "Diff"}
            </button>
          </div>
          {compareMeta && (
            <div className="text-[10px] font-mono text-sky-300">{compareMeta}</div>
          )}
          <pre className="max-h-48 overflow-auto rounded-lg border border-slate-800 bg-slate-900 p-3 text-[11px] text-slate-300 whitespace-pre-wrap">
            {diffText || "Select two versions and click Diff."}
          </pre>
        </div>
      </div>

      {/* Detailed 6-Case Evaluation Breakdown Panel */}
      {evalResult && (
        <div className="rounded-xl border border-violet-500/30 bg-slate-950/90 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                  evalResult.passed
                    ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                    : "bg-rose-500/20 text-rose-300 border border-rose-500/30"
                }`}
              >
                {evalResult.passed ? "EVAL PASSED" : "EVAL FAILED"}
              </span>
              <span className="text-xs font-bold text-white">
                {evalResult.prompt_name || "Prompt"} v{evalResult.version}
              </span>
              <span className="text-[11px] font-mono text-slate-400">
                {evalResult.passed_count}/{evalResult.total} cases ({evalResult.pass_rate}%) • {evalResult.latency_ms}ms
              </span>
            </div>
            <button
              type="button"
              onClick={() => setEvalResult(null)}
              className="text-slate-400 hover:text-white text-xs flex items-center gap-1"
            >
              <X className="h-3.5 w-3.5" /> Close
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {evalResult.cases.map((c) => (
              <div
                key={c.id}
                className={`rounded-lg border p-3 text-xs space-y-1 ${
                  c.passed
                    ? "border-emerald-500/25 bg-emerald-950/20"
                    : "border-rose-500/35 bg-rose-950/20"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-bold text-white text-[11px]">{c.id}</span>
                  {c.passed ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
                  ) : (
                    <XCircle className="h-3.5 w-3.5 text-rose-400 shrink-0" />
                  )}
                </div>
                <div className="text-[10px] uppercase tracking-wider text-slate-400">
                  Category: {c.category}
                </div>
                <p className="text-[11px] text-slate-300">{c.detail}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Version History with Filters, View Template, Inline Edit Draft, and Rollback */}
      <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs font-bold text-slate-200 flex items-center gap-1.5">
            <History className="h-3.5 w-3.5 text-emerald-400" />
            Version History ({filteredPrompts.length}
            {hasActiveFilters ? ` of ${prompts.length}` : ""})
          </div>
          {hasActiveFilters && (
            <button
              type="button"
              onClick={() => {
                setFilterLayer("all");
                setFilterService("any");
                setFilterNiche("any");
                setFilterStatus("all");
              }}
              className="text-[11px] font-semibold text-emerald-400 hover:text-emerald-300"
            >
              Reset Filters
            </button>
          )}
        </div>

        {/* Filter Bar */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2 rounded-lg border border-slate-800/80 bg-slate-900/50 p-2.5">
          <div>
            <label className="block text-[10px] font-semibold uppercase text-slate-500 mb-1 flex items-center gap-1">
              <Filter className="h-2.5 w-2.5" /> Layer
            </label>
            <select
              value={filterLayer}
              onChange={(e) => setFilterLayer(e.target.value)}
              className="w-full rounded border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-200"
            >
              <option value="all">All Layers</option>
              {catalog.scope_layers.map((l) => (
                <option key={l} value={l}>
                  {l.toUpperCase()}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[10px] font-semibold uppercase text-slate-500 mb-1">Service</label>
            <select
              value={filterService}
              onChange={(e) => setFilterService(e.target.value)}
              className="w-full rounded border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-200"
            >
              <option value="any">Any Service</option>
              <option value="all">Global (all)</option>
              {catalog.services.map((s) => (
                <option key={s.key} value={s.key}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[10px] font-semibold uppercase text-slate-500 mb-1">Niche</label>
            <select
              value={filterNiche}
              onChange={(e) => setFilterNiche(e.target.value)}
              className="w-full rounded border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-200"
            >
              <option value="any">Any Niche</option>
              <option value="all">Global (all)</option>
              {catalog.niches.map((n) => (
                <option key={n.key} value={n.key}>
                  {n.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[10px] font-semibold uppercase text-slate-500 mb-1">Status</label>
            <select
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
              className="w-full rounded border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-200"
            >
              <option value="all">All Statuses</option>
              {catalog.statuses.map((st) => (
                <option key={st} value={st}>
                  {st.toUpperCase()}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="space-y-2">
          {filteredPrompts.map((p) => {
            const isExpanded = expandedPromptId === p.id;
            const isEditing = editingPromptId === p.id;
            const canEdit = p.status === "draft" || p.status === "testing";
            const canRollback = p.status === "archived" || p.status === "approved";

            return (
              <div
                key={p.id}
                className="rounded-lg border border-slate-800 bg-slate-900/70 p-3 text-xs space-y-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="font-semibold text-white">
                      {p.name} <span className="text-slate-400">v{p.version}</span>{" "}
                      <span
                        className={`ml-1 rounded px-2 py-0.5 text-[10px] uppercase ${
                          p.status === "production"
                            ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                            : p.status === "approved"
                            ? "bg-amber-500/20 text-amber-300 border border-amber-500/30"
                            : p.status === "testing"
                            ? "bg-sky-500/20 text-sky-300 border border-sky-500/30"
                            : p.status === "archived"
                            ? "bg-slate-800 text-slate-400"
                            : "bg-slate-800 text-slate-200"
                        }`}
                      >
                        {p.status}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      Layer: {p.scope_layer} | Service: {p.service_key} | Niche: {p.niche_key}
                      {p.tenant_id ? ` | Tenant: ${tenantNameMap[p.tenant_id] || p.tenant_id}` : ""}
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      onClick={() => setExpandedPromptId(isExpanded ? null : p.id)}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-[11px] font-semibold text-slate-300 hover:bg-slate-800"
                    >
                      <Eye className="h-3 w-3" />
                      {isExpanded ? "Hide Template" : "View Template"}
                    </button>
                    {canEdit && (
                      <button
                        type="button"
                        onClick={() => (isEditing ? setEditingPromptId(null) : startEditDraft(p))}
                        className="inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 text-[11px] font-semibold text-amber-200 hover:bg-amber-500/20"
                      >
                        <Edit3 className="h-3 w-3" />
                        {isEditing ? "Cancel Edit" : "Edit Draft"}
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={evaluatingId === p.id}
                      onClick={() => void handleEvaluate(p)}
                      className="inline-flex items-center gap-1 rounded border border-violet-500/40 bg-violet-500/10 px-2.5 py-1 text-[11px] font-semibold text-violet-300 hover:bg-violet-500/20 disabled:opacity-50"
                    >
                      <Play className="h-3 w-3" />
                      {evaluatingId === p.id ? "Evaluating..." : "Run Eval"}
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
                    {canRollback && (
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

                {/* Inline View Template / Edit Draft Panel */}
                {isExpanded && !isEditing && (
                  <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-2">
                    <pre className="whitespace-pre-wrap text-[11px] font-mono text-slate-200 max-h-48 overflow-auto">
                      {p.template_text}
                    </pre>
                    <div className="flex flex-wrap items-center gap-2 text-[10px] text-slate-400">
                      <span>
                        Variables:{" "}
                        {p.variables?.length
                          ? p.variables.map((v) => `{{${v}}}`).join(", ")
                          : "None"}
                      </span>
                      {p.notes && <span>• Notes: {p.notes}</span>}
                    </div>
                  </div>
                )}

                {isEditing && (
                  <div className="rounded-lg border border-amber-500/30 bg-slate-950 p-3 space-y-2.5">
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      <div>
                        <label className="block text-[10px] font-semibold text-slate-400 mb-1">
                          Prompt Name
                        </label>
                        <input
                          type="text"
                          value={editName}
                          onChange={(e) => setEditName(e.target.value)}
                          className="w-full rounded border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="block text-[10px] font-semibold text-slate-400 mb-1">
                          Notes
                        </label>
                        <input
                          type="text"
                          value={editNotes}
                          onChange={(e) => setEditNotes(e.target.value)}
                          className="w-full rounded border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                    </div>
                    <div>
                      <label className="block text-[10px] font-semibold text-slate-400 mb-1">
                        Template Text
                      </label>
                      <textarea
                        rows={4}
                        value={editTemplateText}
                        onChange={(e) => setEditTemplateText(e.target.value)}
                        className="w-full rounded border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs font-mono text-white"
                      />
                    </div>
                    <div className="flex items-center justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setEditingPromptId(null)}
                        className="rounded border border-slate-700 bg-slate-900 px-3 py-1 text-[11px] font-semibold text-slate-300 hover:bg-slate-800"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={updatingDraft}
                        onClick={() => void handleSaveEditDraft(p.id)}
                        className="inline-flex items-center gap-1 rounded bg-emerald-600 px-3 py-1 text-[11px] font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                      >
                        <Save className="h-3 w-3" />
                        {updatingDraft ? "Saving..." : "Save Draft Changes"}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
          {filteredPrompts.length === 0 && !loading && (
            <div className="text-xs text-slate-500 py-4 text-center">
              {hasActiveFilters
                ? "No prompt versions match the selected filters."
                : "No custom prompt versions saved yet. Built-in Platform, Service, and Niche baselines are active."}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
