"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus, ShieldCheck, Unlink, X } from "lucide-react";
import { ConfirmDestructiveModal } from "@/components/voice-os/modals/ConfirmDestructiveModal";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosPhoneNumber, VosTenantConfig } from "@/lib/voice-os/types";

export function VoiceOsNumbersSection() {
  const { pushToast } = useVosToast();
  const [numbers, setNumbers] = useState<VosPhoneNumber[]>([]);
  const [tenants, setTenants] = useState<VosTenantConfig[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [unassignTarget, setUnassignTarget] = useState<VosPhoneNumber | null>(null);
  const [assignMap, setAssignMap] = useState<Record<string, string>>({});

  const [e164, setE164] = useState("");
  const [friendly, setFriendly] = useState("");
  const [provider, setProvider] = useState<"telnyx" | "voipms">("telnyx");
  const [purpose, setPurpose] = useState<"inbound_receptionist" | "onboarding_outbound" | "lead_outreach">(
    "inbound_receptionist"
  );
  const [stirShaken, setStirShaken] = useState(true);
  const [a2p, setA2p] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [n, t] = await Promise.all([voiceOsApi.admin.listNumbers(), voiceOsApi.admin.listTenants()]);
      setNumbers(n.items);
      setTenants(t.items);
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Load failed",
        message: err instanceof Error ? err.message : undefined,
      });
    }
  }, [pushToast]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await voiceOsApi.admin.createNumber({
        e164_number: e164.trim(),
        friendly_name: friendly.trim() || undefined,
        sip_provider: provider,
        routing_purpose: purpose,
        stir_shaken_verified: stirShaken,
        a2p_10dlc_enabled: a2p,
      });
      pushToast({ kind: "success", title: "SIP DID added to pool" });
      setShowAdd(false);
      setE164("");
      setFriendly("");
      await loadData();
    } catch (err) {
      pushToast({
        kind: "error",
        title: "Failed to add number",
        message: err instanceof Error ? err.message : undefined,
      });
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-lg font-bold text-white">SIP Number Pool (SignalWire / Telnyx / VoIP.ms)</h3>
          <p className="text-xs text-slate-400">
            Provision DIDs with STIR/SHAKEN attestation and assign them to Voice OS tenants.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowAdd(true)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
        >
          <Plus className="h-4 w-4" />
          Add SIP Number
        </button>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-950 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-900/70 border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">DID Number</th>
              <th className="px-4 py-3">Carrier &amp; Trust</th>
              <th className="px-4 py-3">Purpose</th>
              <th className="px-4 py-3">Assigned Tenant</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {numbers.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-500 text-xs">
                  No SIP DIDs added yet.
                </td>
              </tr>
            ) : (
              numbers.map((n) => (
                <tr key={n.id} className="hover:bg-slate-900/40">
                  <td className="px-4 py-3">
                    <p className="font-mono font-semibold text-white">{n.e164_number}</p>
                    {n.friendly_name && <p className="text-xs text-slate-400">{n.friendly_name}</p>}
                  </td>
                  <td className="px-4 py-3 space-x-1.5">
                    <span className="rounded-full bg-slate-800 px-2 py-0.5 text-xs font-semibold uppercase text-slate-200">
                      {n.sip_provider}
                    </span>
                    {n.stir_shaken_verified && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/20 px-2 py-0.5 text-xs font-semibold text-emerald-300">
                        <ShieldCheck className="h-3 w-3" /> STIR/SHAKEN
                      </span>
                    )}
                    {n.a2p_10dlc_enabled && (
                      <span className="rounded-full bg-blue-500/20 px-2 py-0.5 text-xs font-semibold text-blue-300">
                        A2P 10DLC
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-300">{n.routing_purpose}</td>
                  <td className="px-4 py-3">
                    {n.tenant_id ? (
                      <span className="text-xs font-medium text-emerald-300">
                        {tenants.find((t) => t.tenant_id === n.tenant_id)?.business_name || n.tenant_id}
                      </span>
                    ) : (
                      <div className="flex items-center gap-1.5">
                        <select
                          value={assignMap[n.id] || ""}
                          onChange={(e) => setAssignMap({ ...assignMap, [n.id]: e.target.value })}
                          className="rounded-lg border border-slate-700 bg-slate-900 text-slate-200 px-2 py-1 text-xs"
                        >
                          <option value="">Select tenant...</option>
                          {tenants.map((t) => (
                            <option key={t.tenant_id} value={t.tenant_id}>
                              {t.business_name}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          disabled={!assignMap[n.id]}
                          onClick={async () => {
                            await voiceOsApi.admin.assignNumber(n.id, assignMap[n.id]);
                            pushToast({ kind: "success", title: "Number assigned" });
                            await loadData();
                          }}
                          className="rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white disabled:opacity-40"
                        >
                          Assign
                        </button>
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    {n.tenant_id && (
                      <button
                        type="button"
                        onClick={() => setUnassignTarget(n)}
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-xs font-semibold text-rose-300 hover:bg-rose-500/20"
                      >
                        <Unlink className="h-3.5 w-3.5" />
                        Unassign
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4">
          <form
            onSubmit={handleAdd}
            className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-950 p-6 space-y-4 text-slate-100"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-white">Add SIP DID</h3>
              <button type="button" onClick={() => setShowAdd(false)}>
                <X className="h-5 w-5 text-slate-400 hover:text-white" />
              </button>
            </div>
            <input
              type="text"
              required
              value={e164}
              onChange={(e) => setE164(e.target.value)}
              placeholder="+14155550100"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm font-mono text-white"
            />
            <input
              type="text"
              value={friendly}
              onChange={(e) => setFriendly(e.target.value)}
              placeholder="Friendly Name (optional)"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            />
            <div className="grid grid-cols-2 gap-3">
              <select
                value={provider}
                onChange={(e) => setProvider(e.target.value as "telnyx" | "voipms")}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              >
                <option value="telnyx">SignalWire / Telnyx SIP</option>
                <option value="voipms">VoIP.ms Fallback</option>
              </select>
              <select
                value={purpose}
                onChange={(e) =>
                  setPurpose(e.target.value as "inbound_receptionist" | "onboarding_outbound" | "lead_outreach")
                }
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
              >
                <option value="inbound_receptionist">Inbound Receptionist</option>
                <option value="onboarding_outbound">Onboarding Outbound</option>
                <option value="lead_outreach">Lead Outreach</option>
              </select>
            </div>
            <div className="flex gap-4 text-xs text-slate-300">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={stirShaken} onChange={(e) => setStirShaken(e.target.checked)} />
                STIR/SHAKEN Verified
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={a2p} onChange={(e) => setA2p(e.target.checked)} />
                A2P 10DLC Enabled
              </label>
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-emerald-600 py-2.5 text-sm font-semibold text-white hover:bg-emerald-500"
            >
              Save DID
            </button>
          </form>
        </div>
      )}

      <ConfirmDestructiveModal
        open={Boolean(unassignTarget)}
        title="Unassign Active DID"
        description={`Unassign ${unassignTarget?.e164_number || ""}? Inbound calls to this number will stop routing until reassigned.`}
        confirmLabel="Unassign DID"
        onClose={() => setUnassignTarget(null)}
        onConfirm={async (reason) => {
          if (!unassignTarget) return;
          await voiceOsApi.admin.unassignNumber(unassignTarget.id, reason);
          pushToast({ kind: "success", title: "Number unassigned" });
          await loadData();
        }}
      />
    </div>
  );
}
