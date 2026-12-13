"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus, ShieldCheck, Unlink, X } from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { ConfirmDestructiveModal } from "@/components/voice-os/modals/ConfirmDestructiveModal";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosPhoneNumber, VosTenantConfig } from "@/lib/voice-os/types";

export default function VoiceOsAdminNumbersPage() {
  const { user } = useVoiceOsAuth();
  const { pushToast } = useVosToast();
  const [numbers, setNumbers] = useState<VosPhoneNumber[]>([]);
  const [tenants, setTenants] = useState<VosTenantConfig[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [unassignTarget, setUnassignTarget] = useState<VosPhoneNumber | null>(null);
  const [assignMap, setAssignMap] = useState<Record<string, string>>({});

  const [e164, setE164] = useState("");
  const [friendly, setFriendly] = useState("");
  const [provider, setProvider] = useState<"telnyx" | "voipms">("telnyx");
  const [purpose, setPurpose] = useState<"inbound_receptionist" | "onboarding_outbound" | "lead_outreach">("inbound_receptionist");
  const [stirShaken, setStirShaken] = useState(true);
  const [a2p, setA2p] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [n, t] = await Promise.all([voiceOsApi.admin.listNumbers(), voiceOsApi.admin.listTenants()]);
      setNumbers(n.items);
      setTenants(t.items);
    } catch (err) {
      pushToast({ kind: "error", title: "Load failed", message: err instanceof Error ? err.message : undefined });
    }
  }, [pushToast]);

  useEffect(() => {
    if (user?.is_super_admin) void loadData();
  }, [loadData, user]);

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
      pushToast({ kind: "error", title: "Failed to add number", message: err instanceof Error ? err.message : undefined });
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Telnyx & VoIP.ms SIP Number Pool</h2>
          <p className="text-sm text-slate-600">Provision DIDs with STIR/SHAKEN attestation and assign them to tenants.</p>
        </div>
        <button
          type="button"
          onClick={() => setShowAdd(true)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
        >
          <Plus className="h-4 w-4" />
          Add SIP Number
        </button>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">DID Number</th>
              <th className="px-4 py-3">Carrier & Trust</th>
              <th className="px-4 py-3">Purpose</th>
              <th className="px-4 py-3">Assigned Tenant</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {numbers.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                  No SIP DIDs added yet.
                </td>
              </tr>
            ) : (
              numbers.map((n) => (
                <tr key={n.id}>
                  <td className="px-4 py-3">
                    <p className="font-mono font-semibold text-slate-900">{n.e164_number}</p>
                    {n.friendly_name && <p className="text-xs text-slate-500">{n.friendly_name}</p>}
                  </td>
                  <td className="px-4 py-3 space-x-1.5">
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold uppercase">
                      {n.sip_provider}
                    </span>
                    {n.stir_shaken_verified && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-800">
                        <ShieldCheck className="h-3 w-3" /> STIR/SHAKEN
                      </span>
                    )}
                    {n.a2p_10dlc_enabled && (
                      <span className="rounded-full bg-blue-100 px-2 py-0.5 text-xs font-semibold text-blue-800">
                        A2P 10DLC
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs">{n.routing_purpose}</td>
                  <td className="px-4 py-3">
                    {n.tenant_id ? (
                      <span className="text-xs font-medium text-slate-700">
                        {tenants.find((t) => t.tenant_id === n.tenant_id)?.business_name || n.tenant_id}
                      </span>
                    ) : (
                      <div className="flex items-center gap-1.5">
                        <select
                          value={assignMap[n.id] || ""}
                          onChange={(e) => setAssignMap({ ...assignMap, [n.id]: e.target.value })}
                          className="rounded-lg border border-slate-300 px-2 py-1 text-xs"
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
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-50"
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
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form onSubmit={handleAdd} className="w-full max-w-md rounded-2xl bg-white p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold">Add SIP DID</h3>
              <button type="button" onClick={() => setShowAdd(false)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <input
              type="text"
              required
              value={e164}
              onChange={(e) => setE164(e.target.value)}
              placeholder="+14155550100"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
            />
            <input
              type="text"
              value={friendly}
              onChange={(e) => setFriendly(e.target.value)}
              placeholder="Friendly Name (optional)"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="grid grid-cols-2 gap-3">
              <select
                value={provider}
                onChange={(e) => setProvider(e.target.value as "telnyx" | "voipms")}
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="telnyx">Telnyx SIP</option>
                <option value="voipms">VoIP.ms Fallback</option>
              </select>
              <select
                value={purpose}
                onChange={(e) =>
                  setPurpose(e.target.value as "inbound_receptionist" | "onboarding_outbound" | "lead_outreach")
                }
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="inbound_receptionist">Inbound Receptionist</option>
                <option value="onboarding_outbound">Onboarding Outbound</option>
                <option value="lead_outreach">Lead Outreach</option>
              </select>
            </div>
            <div className="flex gap-4 text-xs">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={stirShaken} onChange={(e) => setStirShaken(e.target.checked)} />
                STIR/SHAKEN Verified
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={a2p} onChange={(e) => setA2p(e.target.checked)} />
                A2P 10DLC Enabled
              </label>
            </div>
            <button type="submit" className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white">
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
