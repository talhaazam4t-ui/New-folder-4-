"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Pause, Play, Plus, ShieldCheck, Trash2, X } from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { ConfirmDestructiveModal } from "@/components/voice-os/modals/ConfirmDestructiveModal";
import { TierLockedCard } from "@/components/voice-os/modals/TierLockedCard";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosCampaign } from "@/lib/voice-os/types";

export default function VoiceOsCampaignsPage() {
  const { tenantConfig } = useVoiceOsAuth();
  const { pushToast } = useVosToast();
  const [campaigns, setCampaigns] = useState<VosCampaign[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [approveTarget, setApproveTarget] = useState<VosCampaign | null>(null);
  const [complianceChecked, setComplianceChecked] = useState(false);
  const [complianceNotes, setComplianceNotes] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<VosCampaign | null>(null);

  const [name, setName] = useState("");
  const [niche, setNiche] = useState("hvac");
  const [location, setLocation] = useState("Austin, TX");
  const [dailyCap, setDailyCap] = useState(50);
  const [scriptPrompt, setScriptPrompt] = useState("");

  const loadCampaigns = useCallback(async () => {
    try {
      const res = await voiceOsApi.campaigns.list();
      setCampaigns(res.items);
    } catch {
      // Handled by tier card
    }
  }, []);

  useEffect(() => {
    if (tenantConfig?.lead_gen_enabled) void loadCampaigns();
  }, [loadCampaigns, tenantConfig?.lead_gen_enabled]);

  if (tenantConfig && !tenantConfig.lead_gen_enabled) {
    return (
      <TierLockedCard
        requiredTier="Enterprise"
        featureName="Enterprise Outbound AI Campaigns"
        description="Launch human-approved B2B calling campaigns with TCPA calling windows, daily caps, hot human transfers, and live DNC enforcement."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Human-Approved Outbound Campaigns</h2>
          <p className="text-sm text-slate-600">Campaigns remain locked in Draft/Pending until explicit compliance sign-off.</p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
        >
          <Plus className="h-4 w-4" />
          New Campaign
        </button>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {campaigns.length === 0 ? (
          <div className="md:col-span-2 rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            No outbound campaigns created yet.
          </div>
        ) : (
          campaigns.map((camp) => (
            <div key={camp.id} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-base font-bold text-slate-900">{camp.name}</h3>
                  <p className="text-xs text-slate-500">
                    {camp.niche_keyword} • {camp.location_query} • Window {camp.calling_window_start}–{camp.calling_window_end}
                  </p>
                </div>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold capitalize">
                  {camp.status.replace(/_/g, " ")}
                </span>
              </div>

              <div className="text-xs text-slate-600">
                Daily Progress: <span className="font-semibold">{camp.calls_placed_today} / {camp.daily_call_cap}</span> calls today
              </div>

              <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100">
                {camp.status === "draft" && (
                  <button
                    type="button"
                    onClick={async () => {
                      await voiceOsApi.campaigns.submitApproval(camp.id);
                      pushToast({ kind: "info", title: "Submitted for human compliance approval" });
                      await loadCampaigns();
                    }}
                    className="rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950"
                  >
                    Submit for Approval
                  </button>
                )}

                {camp.status === "pending_human_approval" && (
                  <button
                    type="button"
                    onClick={() => {
                      setApproveTarget(camp);
                      setComplianceChecked(false);
                      setComplianceNotes("");
                    }}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Review & Approve
                  </button>
                )}

                {(camp.status === "approved" || camp.status === "paused") && (
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        await voiceOsApi.campaigns.start(camp.id);
                        pushToast({ kind: "success", title: "Campaign started" });
                        await loadCampaigns();
                      } catch (err) {
                        pushToast({ kind: "error", title: "Cannot start campaign", message: err instanceof Error ? err.message : undefined });
                      }
                    }}
                    className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    <Play className="h-3.5 w-3.5" />
                    Start Dialing
                  </button>
                )}

                {camp.status === "running" && (
                  <button
                    type="button"
                    onClick={async () => {
                      await voiceOsApi.campaigns.pause(camp.id);
                      pushToast({ kind: "info", title: "Campaign paused immediately" });
                      await loadCampaigns();
                    }}
                    className="inline-flex items-center gap-1 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    <Pause className="h-3.5 w-3.5" />
                    Pause Immediately
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => setDeleteTarget(camp)}
                  className="ml-auto rounded-lg border border-rose-200 p-1.5 text-rose-600 hover:bg-rose-50"
                  aria-label="Delete campaign"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await voiceOsApi.campaigns.create({
                name,
                niche_keyword: niche,
                location_query: location,
                daily_call_cap: dailyCap,
                script_prompt: scriptPrompt || undefined,
              });
              pushToast({ kind: "success", title: "Draft campaign created" });
              setShowCreate(false);
              setName("");
              await loadCampaigns();
            }}
            className="w-full max-w-md rounded-2xl bg-white p-6 space-y-4"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold">New Draft Campaign</h3>
              <button type="button" onClick={() => setShowCreate(false)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Campaign Name"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="grid grid-cols-2 gap-3">
              <input
                type="text"
                required
                value={niche}
                onChange={(e) => setNiche(e.target.value)}
                placeholder="Niche"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="text"
                required
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="City, State"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <input
              type="number"
              min={1}
              max={2000}
              value={dailyCap}
              onChange={(e) => setDailyCap(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <textarea
              rows={3}
              value={scriptPrompt}
              onChange={(e) => setScriptPrompt(e.target.value)}
              placeholder="Outbound script prompt..."
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <button type="submit" className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white">
              Create Draft
            </button>
          </form>
        </div>
      )}

      {approveTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!complianceChecked) return;
              await voiceOsApi.campaigns.approve(approveTarget.id, complianceNotes);
              pushToast({ kind: "success", title: "Campaign approved for outbound execution" });
              setApproveTarget(null);
              await loadCampaigns();
            }}
            className="w-full max-w-md rounded-2xl bg-white p-6 space-y-4"
          >
            <h3 className="text-lg font-bold text-slate-900">Human Compliance Approval</h3>
            <p className="text-xs text-slate-600">
              Approve outbound campaign <span className="font-semibold">{approveTarget.name}</span>. Calling window:{" "}
              {approveTarget.calling_window_start}–{approveTarget.calling_window_end} ({approveTarget.timezone}).
            </p>
            <input
              type="text"
              value={complianceNotes}
              onChange={(e) => setComplianceNotes(e.target.value)}
              placeholder="Compliance sign-off notes (optional)"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <label className="flex items-start gap-2 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={complianceChecked}
                onChange={(e) => setComplianceChecked(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded"
              />
              <span>
                I confirm TCPA/CASL disclosure, approved DNC checks, and script compliance for this campaign.
              </span>
            </label>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setApproveTarget(null)}
                className="rounded-xl border px-4 py-2 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={!complianceChecked}
                className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
              >
                Approve Campaign
              </button>
            </div>
          </form>
        </div>
      )}

      <ConfirmDestructiveModal
        open={Boolean(deleteTarget)}
        title="Delete Outbound Campaign"
        description={`Pause and permanently delete "${deleteTarget?.name || ""}"?`}
        confirmLabel="Delete Campaign"
        onClose={() => setDeleteTarget(null)}
        onConfirm={async (reason) => {
          if (!deleteTarget) return;
          await voiceOsApi.campaigns.remove(deleteTarget.id, reason);
          pushToast({ kind: "success", title: "Campaign deleted" });
          await loadCampaigns();
        }}
      />
    </div>
  );
}
