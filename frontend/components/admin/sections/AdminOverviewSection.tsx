"use client";

import React from "react";
import { CheckCheck, CircleDollarSign, PhoneCall } from "lucide-react";
import type { VoiceOsSection } from "@/components/admin/voice-os/VoiceOsAdminWorkspace";

export function AdminOverviewSection({
  ops,
  onApprovePayment,
  onReviewApproval,
  onOpenVoiceOs,
}: {
  ops: any;
  onApprovePayment: (tenantId: string) => void;
  onReviewApproval: (approvalId: string, decision: "approved" | "rejected") => void;
  onOpenVoiceOs: (section: VoiceOsSection) => void;
}) {
  return (
    <div className="space-y-6">
      {/* Primary Open-Source Voice OS Operations Banner */}
      <div className="rounded-xl border border-emerald-500/40 bg-gradient-to-r from-emerald-950/60 via-slate-950 to-slate-950 p-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[10px] font-bold uppercase text-emerald-300 border border-emerald-500/30">
              Primary Voice Engine
            </span>
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <PhoneCall className="h-4 w-4 text-emerald-400" />
              Open-Source Voice OS Operations
            </h2>
          </div>
          <p className="text-xs text-slate-400">
            SignalWire SIP (+12056099466), Voice OS tenants, live human handoff queue, and call monitoring.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onOpenVoiceOs("overview")}
            className="rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition"
          >
            Voice OS Overview
          </button>
          <button
            type="button"
            onClick={() => onOpenVoiceOs("tenants")}
            className="rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25 transition"
          >
            + Provision Voice Tenant
          </button>
          <button
            type="button"
            onClick={() => onOpenVoiceOs("numbers")}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 transition"
          >
            Manage SIP DIDs
          </button>
          <button
            type="button"
            onClick={() => onOpenVoiceOs("handoff")}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 transition"
          >
            Live Handoff Queue
          </button>
          <button
            type="button"
            onClick={() => onOpenVoiceOs("audit")}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 transition"
          >
            Audit Logs
          </button>
        </div>
      </div>

      {/* Bank Transfer Payment Approvals Queue */}
      <div className="rounded-xl border border-emerald-500/30 bg-slate-950 p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/20 text-emerald-400">
              <CircleDollarSign className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-white">
                Bank Transfer Payment Approvals &amp; Service Activation
              </h2>
              <p className="text-xs text-slate-400">
                Verify incoming bank transfers and 1-click activate client managed AI services.
              </p>
            </div>
          </div>
          <span className="rounded-full bg-emerald-500/20 px-3 py-1 text-xs font-bold text-emerald-300 border border-emerald-500/30">
            {ops?.pending_payments?.length || 0} Pending
          </span>
        </div>

        {!ops?.pending_payments || ops.pending_payments.length === 0 ? (
          <p className="text-xs text-slate-500 py-4 text-center border border-dashed border-slate-800 rounded-lg">
            No pending bank transfer notifications awaiting verification.
          </p>
        ) : (
          <div className="divide-y divide-slate-800 border border-slate-800 rounded-lg overflow-hidden">
            {ops.pending_payments.map((p: any) => (
              <div
                key={p.id}
                className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 p-3.5 bg-slate-900/40 text-xs"
              >
                <div>
                  <p className="font-bold text-white text-sm">{p.tenant_name}</p>
                  <p className="text-slate-400 text-[11px] font-mono mt-0.5">
                    Ref: <strong className="text-emerald-400">{p.provider_reference}</strong> • {p.payment_method}
                  </p>
                  {p.created_at && (
                    <p className="text-[10px] text-slate-500 mt-0.5">
                      Submitted: {new Date(p.created_at).toLocaleString()}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-4">
                  <span className="font-mono text-sm font-extrabold text-white">
                    ${p.amount.toFixed(2)} {p.currency}
                  </span>
                  <button
                    type="button"
                    onClick={() => onApprovePayment(p.tenant_id)}
                    className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-500 transition"
                  >
                    <CheckCheck className="h-3.5 w-3.5" />
                    <span>Verify &amp; Activate</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Human-in-the-Loop Approval Gate */}
      <div id="admin-approvals-section" className="rounded-xl border border-slate-800 bg-slate-950 p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CheckCheck className="h-5 w-5 text-amber-400" />
            <h2 className="text-base font-bold text-white">
              Human-in-the-Loop Approval Gate ({ops?.approvals?.length || 0})
            </h2>
          </div>
        </div>
        <div className="space-y-2">
          {(ops?.approvals || []).length === 0 ? (
            <p className="text-xs text-slate-500 italic py-3 text-center border border-dashed border-slate-800 rounded-lg">
              No pending human approval requests across client workspaces.
            </p>
          ) : (
            (ops?.approvals || []).map((ap: any) => (
              <div
                key={ap.id}
                className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900 p-4 text-xs"
              >
                <div>
                  <span className="font-bold text-white uppercase">{ap.action_type}</span>
                  <span className="ml-2 text-slate-400">by {ap.requested_by}</span>
                  <p className="text-[11px] font-mono text-slate-400 mt-1">
                    {JSON.stringify(ap.proposed_action)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {ap.status === "pending" ? (
                    <>
                      <button
                        type="button"
                        onClick={() => onReviewApproval(ap.id, "approved")}
                        className="rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-500"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => onReviewApproval(ap.id, "rejected")}
                        className="rounded-lg bg-red-600 px-3 py-1.5 font-semibold text-white hover:bg-red-500"
                      >
                        Reject
                      </button>
                    </>
                  ) : (
                    <span className="rounded bg-slate-800 px-2.5 py-1 uppercase font-bold text-slate-300">
                      {ap.status}
                    </span>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
