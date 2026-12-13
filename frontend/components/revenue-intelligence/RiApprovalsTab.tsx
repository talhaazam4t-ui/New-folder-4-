"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  ShieldAlert,
  ShieldCheck,
  X,
  XCircle,
} from "lucide-react";
import { RiLead, RiOutreachStats, formatShortTimestamp, getMxBadgeMeta } from "./types";

const STATUS_TABS = [
  "all",
  "pending_approval",
  "approved",
  "queued",
  "sending",
  "draft",
  "scheduled",
  "sent",
  "failed",
  "rejected",
  "suppressed",
  "opted_out",
] as const;

interface Props {
  approvals: any[];
  leads: RiLead[];
  suppressions: any[];
  outreachStats?: RiOutreachStats | null;
  busy: string | null;
  onApprovalDecision: (
    itemId: string,
    decision: string,
    options?: {
      edited_subject?: string;
      edited_body?: string;
      rejection_reason?: string;
      scheduled_for?: string;
    }
  ) => Promise<void>;
  onSendApproved: (itemId: string) => Promise<void>;
  onApproveAndQueue: (itemIds: string[]) => Promise<void>;
  onProcessQueueTick: () => Promise<void>;
  onRecordOptOut: (payload: {
    channel: string;
    value: string;
    reason: string;
  }) => Promise<void>;
  onRecordOptIn: (payload: {
    channel: string;
    value: string;
    reason: string;
    inbound_message?: string;
  }) => Promise<void>;
  onDownloadOrOpenAsset: (assetId: string, filename?: string, openInNewTab?: boolean) => void;
  fetchAuthenticatedBlob: (assetId: string) => Promise<{ url: string; contentType: string } | null>;
}

export function RiApprovalsTab({
  approvals,
  leads,
  suppressions,
  outreachStats,
  busy,
  onApprovalDecision,
  onSendApproved,
  onApproveAndQueue,
  onProcessQueueTick,
  onRecordOptOut,
  onRecordOptIn,
  onDownloadOrOpenAsset,
  fetchAuthenticatedBlob,
}: Props) {
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [selectedEmailIds, setSelectedEmailIds] = useState<string[]>([]);
  const [editingApprovalId, setEditingApprovalId] = useState<string | null>(null);
  const [editSubject, setEditSubject] = useState("");
  const [editBody, setEditBody] = useState("");
  const [rejectionReasons, setRejectionReasons] = useState<Record<string, string>>({});
  const [scheduleInputs, setScheduleInputs] = useState<Record<string, string>>({});
  const [confirmDispatchCard, setConfirmDispatchCard] = useState<any | null>(null);

  // Inline Video Preview Modal State
  const [videoModal, setVideoModal] = useState<{
    title: string;
    url: string;
    contentType: string;
  } | null>(null);
  const [videoPreviewError, setVideoPreviewError] = useState<string | null>(null);
  const activeVideoUrlsRef = useRef<Set<string>>(new Set());

  // Manual Opt-Out (STOP) & Verified WhatsApp Opt-In Form
  const [supChannel, setSupChannel] = useState("whatsapp");
  const [supValue, setSupValue] = useState("");
  const [supReason, setSupReason] = useState("user_request");
  const [supInboundMsg, setSupInboundMsg] = useState("");

  useEffect(() => {
    const urls = activeVideoUrlsRef.current;
    return () => {
      urls.forEach((u) => {
        try {
          URL.revokeObjectURL(u);
        } catch {
          // ignore
        }
      });
      urls.clear();
    };
  }, []);

  const openInlineVideoModal = async (title: string, assetId: string) => {
    setVideoPreviewError(null);
    try {
      const res = await fetchAuthenticatedBlob(assetId);
      if (!res) {
        setVideoPreviewError("Unable to authenticate video asset download.");
        return;
      }
      activeVideoUrlsRef.current.forEach((oldUrl) => {
        if (oldUrl !== res.url) {
          try {
            URL.revokeObjectURL(oldUrl);
          } catch {
            // ignore
          }
          activeVideoUrlsRef.current.delete(oldUrl);
        }
      });
      activeVideoUrlsRef.current.add(res.url);
      setVideoModal({ title, url: res.url, contentType: res.contentType });
    } catch (err: any) {
      setVideoPreviewError(err?.message || "Failed to load video preview.");
    }
  };

  const closeInlineVideoModal = () => {
    if (videoModal?.url) {
      try {
        URL.revokeObjectURL(videoModal.url);
      } catch {
        // ignore
      }
      activeVideoUrlsRef.current.delete(videoModal.url);
    }
    setVideoModal(null);
  };

  const filteredApprovals =
    statusFilter === "all"
      ? approvals
      : approvals.filter((c) => (c.status || "").toLowerCase() === statusFilter);

  const getWhatsAppOptInBadge = (card: any) => {
    const recipientNorm = String(card.recipient || "").trim().toLowerCase();
    const match = suppressions.find(
      (s) =>
        (s.channel === "whatsapp" || s.channel === "any") &&
        String(s.value_normalized || "").trim().toLowerCase() === recipientNorm
    );
    if (match?.status === "suppressed") {
      return {
        label: "Suppressed (STOP)",
        cls: "bg-red-950/80 text-red-300 border border-red-700",
      };
    }
    if (match?.status === "opted_in") {
      return {
        label: "WhatsApp Opted-In",
        cls: "bg-emerald-950/80 text-emerald-300 border border-emerald-700",
      };
    }
    if (card.channel === "whatsapp") {
      return {
        label: "WA Opt-In Required",
        cls: "bg-amber-950/80 text-amber-300 border border-amber-700",
      };
    }
    return {
      label: "Email-First",
      cls: "bg-slate-800 text-slate-300 border border-slate-700",
    };
  };

  const defaultScheduleLocal = () => {
    const dt = new Date(Date.now() + 60 * 60 * 1000);
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(dt.getHours())}:${pad(dt.getMinutes())}`;
  };

  return (
    <div className="space-y-6">
      {/* Confirmation Modal for Dispatch Approved Message */}
      {confirmDispatchCard && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <div className="max-w-md w-full rounded-xl bg-slate-900 border border-amber-500/60 p-5 space-y-4 shadow-2xl">
            <div className="flex items-start gap-3">
              <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
              <div>
                <h3 className="text-sm font-bold text-white">
                  Confirm Outbound Outreach Dispatch
                </h3>
                <p className="text-xs text-slate-300 mt-1">
                  You are about to dispatch an approved{" "}
                  <b>{String(confirmDispatchCard.channel || "email").toUpperCase()}</b> message to{" "}
                  <b className="text-emerald-300">{confirmDispatchCard.recipient}</b> for{" "}
                  <b>{confirmDispatchCard.business_name}</b>.
                </p>
                {confirmDispatchCard.subject && (
                  <p className="text-[11px] text-slate-400 mt-1.5">
                    Subject: {confirmDispatchCard.subject}
                  </p>
                )}
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-800">
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => setConfirmDispatchCard(null)}
                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={busy !== null}
                onClick={async () => {
                  const id = confirmDispatchCard.id;
                  setConfirmDispatchCard(null);
                  await onSendApproved(id);
                }}
                className="px-4 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-xs font-bold text-white"
              >
                Confirm &amp; Dispatch
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Inline Video Preview Modal */}
      {videoModal && (
        <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
          <div className="max-w-3xl w-full rounded-xl bg-slate-900 border border-slate-700 p-4 space-y-3 shadow-2xl">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-white">
                Inline Video Preview &mdash; {videoModal.title}
              </h3>
              <button
                type="button"
                onClick={closeInlineVideoModal}
                className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="rounded-lg overflow-hidden bg-black flex justify-center">
              {videoModal.contentType.startsWith("image/") ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={videoModal.url}
                  alt={videoModal.title}
                  className="w-full max-h-[460px] object-contain"
                />
              ) : (
                <video
                  src={videoModal.url}
                  controls
                  autoPlay
                  className="w-full max-h-[460px]"
                />
              )}
            </div>
          </div>
        </div>
      )}

      {/* Inline Video Preview Error Banner */}
      {videoPreviewError && (
        <div className="p-3 rounded-lg border border-red-700 bg-red-950/60 text-xs text-red-200 flex items-center justify-between">
          <span>{videoPreviewError}</span>
          <button
            type="button"
            onClick={() => setVideoPreviewError(null)}
            className="underline ml-3"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Approval Queue */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold text-white">
            Human-in-the-Loop Outreach Approval Queue (Zero Unapproved Dispatch)
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            {outreachStats && (
              <>
                <span className="px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-700 text-xs font-semibold text-emerald-300">
                  {outreachStats.sent_today} / {outreachStats.daily_limit} sent today
                </span>
                <span className="px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-700 text-[11px] font-semibold uppercase text-sky-300">
                  {outreachStats.email_provider}
                </span>
                {outreachStats.dry_run && (
                  <span className="px-2.5 py-1 rounded-lg bg-amber-950/70 border border-amber-700 text-[11px] font-bold text-amber-300">
                    DRY RUN ACTIVE
                  </span>
                )}
              </>
            )}
            {selectedEmailIds.length > 0 && (
              <button
                type="button"
                disabled={busy !== null}
                onClick={async () => {
                  await onApproveAndQueue(selectedEmailIds);
                  setSelectedEmailIds([]);
                }}
                className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-bold text-white"
              >
                Approve &amp; Queue Selected ({selectedEmailIds.length})
              </button>
            )}
            <button
              type="button"
              disabled={busy !== null}
              onClick={onProcessQueueTick}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 disabled:opacity-50 text-xs font-semibold text-slate-200"
            >
              Process Queue Tick
            </button>
          </div>
        </div>

        {/* Status Filter Tabs */}
        <div className="flex flex-wrap gap-1.5">
          {STATUS_TABS.map((st) => {
            const count =
              st === "all"
                ? approvals.length
                : approvals.filter((c) => (c.status || "").toLowerCase() === st).length;
            return (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold border transition ${
                  statusFilter === st
                    ? "bg-emerald-600 border-emerald-500 text-white"
                    : "bg-slate-950 border-slate-800 text-slate-400 hover:text-white"
                }`}
              >
                {st === "all" ? "All" : st} ({count})
              </button>
            );
          })}
        </div>

        {filteredApprovals.length === 0 ? (
          <p className="text-xs text-slate-400">
            No outreach cards in &ldquo;{statusFilter}&rdquo;.
          </p>
        ) : (
          <div className="space-y-3">
            {filteredApprovals.map((card) => {
              const leadObj = leads.find((l) => l.id === card.lead_id);
              const mxStatus = leadObj?.metadata?.crawl_summary?.email_mx_status || "unchecked";
              const mxHosts = (leadObj?.metadata?.crawl_summary?.email_mx_hosts || []).join(", ");
              const mxMeta = getMxBadgeMeta(mxStatus);
              const waBadge = getWhatsAppOptInBadge(card);
              const isTerminal =
                card.status === "sent" ||
                card.status === "sending" ||
                card.status === "suppressed" ||
                card.status === "opted_out";
              const canDispatch = card.status === "approved" || card.status === "scheduled";
              const isEmailDraft = card.channel === "email" && !isTerminal && card.status !== "queued";

              return (
                <div key={card.id} className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-start gap-2.5">
                      {isEmailDraft && (
                        <input
                          type="checkbox"
                          checked={selectedEmailIds.includes(card.id)}
                          onChange={(e) => {
                            setSelectedEmailIds((prev) =>
                              e.target.checked ? [...prev, card.id] : prev.filter((x) => x !== card.id)
                            );
                          }}
                          aria-label={`Select email draft for ${card.business_name}`}
                          className="mt-1 rounded border-slate-700 bg-slate-900 text-emerald-500"
                        />
                      )}
                      <div>
                        <span className="text-sm font-bold text-white">{card.business_name}</span>{" "}
                        <span className="text-xs text-slate-400">
                          ({card.specialty} &mdash; {card.city}, {card.country})
                        </span>
                        <div className="text-xs text-emerald-400 mt-0.5">
                          Score: {card.lead_score}/100 | Recommended: {card.recommended_service} | Channel:{" "}
                          {String(card.channel || "").toUpperCase()} &rarr; {card.recipient}
                        </div>
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {card.is_dry_run && (
                        <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-amber-950/70 text-amber-300 border border-amber-700">
                          DRY RUN
                        </span>
                      )}
                      <span
                        title={mxHosts || "No MX hosts cached"}
                        className={`px-2 py-0.5 rounded text-[11px] font-semibold ${mxMeta.cls}`}
                      >
                        {mxMeta.label}
                      </span>
                      <span className={`px-2 py-0.5 rounded text-[11px] font-semibold ${waBadge.cls}`}>
                        {waBadge.label}
                      </span>
                      <span className="px-2.5 py-1 rounded text-xs font-bold uppercase bg-slate-800 text-slate-200">
                        {card.status}
                      </span>
                    </div>
                  </div>

                  {card.error_message && (
                    <div className="text-xs text-rose-300 bg-rose-950/40 border border-rose-800/70 rounded px-3 py-1.5">
                      Error (retries: {card.retry_count ?? 0}): {card.error_message}
                    </div>
                  )}

                  {card.rejection_reason && (
                    <div className="text-xs text-amber-300 bg-amber-950/40 border border-amber-800/70 rounded px-3 py-1.5">
                      Reason: {card.rejection_reason}
                    </div>
                  )}
                  {card.scheduled_for && (
                    <div className="text-xs text-blue-300">
                      Scheduled For: {formatShortTimestamp(card.scheduled_for)}
                    </div>
                  )}

                  {editingApprovalId === card.id ? (
                    <div className="space-y-2 bg-slate-900 p-3 rounded border border-slate-700">
                      <input
                        value={editSubject}
                        onChange={(e) => setEditSubject(e.target.value)}
                        className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-white"
                        placeholder="Email Subject"
                      />
                      <textarea
                        rows={6}
                        value={editBody}
                        onChange={(e) => setEditBody(e.target.value)}
                        className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-200"
                      />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={async () => {
                            await onApprovalDecision(card.id, "edit", {
                              edited_subject: editSubject,
                              edited_body: editBody,
                            });
                            setEditingApprovalId(null);
                          }}
                          className="px-3 py-1 rounded bg-emerald-600 disabled:opacity-50 text-xs font-bold text-white"
                        >
                          Save Changes
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingApprovalId(null)}
                          className="px-3 py-1 rounded bg-slate-800 text-xs text-slate-300"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="text-xs bg-slate-900 p-3 rounded border border-slate-800 whitespace-pre-wrap text-slate-300">
                      <b>Subject:</b> {card.subject}
                      {"\n\n"}
                      {card.body}
                    </div>
                  )}

                  {/* Optional Rejection Reason & Schedule Datetime Inputs (shown only when actionable) */}
                  {!isTerminal && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2 pt-1">
                      <input
                        value={rejectionReasons[card.id] || ""}
                        onChange={(e) =>
                          setRejectionReasons((prev) => ({ ...prev, [card.id]: e.target.value }))
                        }
                        placeholder="Optional rejection / suppression reason..."
                        className="bg-slate-900 border border-slate-800 rounded px-2.5 py-1 text-xs text-slate-200"
                      />
                      <input
                        type="datetime-local"
                        value={scheduleInputs[card.id] || defaultScheduleLocal()}
                        onChange={(e) =>
                          setScheduleInputs((prev) => ({ ...prev, [card.id]: e.target.value }))
                        }
                        className="bg-slate-900 border border-slate-800 rounded px-2.5 py-1 text-xs text-slate-200"
                      />
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2 items-center">
                    {isEmailDraft && (
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => onApproveAndQueue([card.id])}
                        className="px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-bold text-white flex items-center gap-1"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" /> Approve &amp; Queue
                      </button>
                    )}
                    {!isTerminal && card.status !== "approved" && card.status !== "queued" && (
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => onApprovalDecision(card.id, "approve")}
                        className="px-3 py-1.5 rounded bg-emerald-700 hover:bg-emerald-600 disabled:opacity-50 text-xs font-bold text-white flex items-center gap-1"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" /> Approve
                      </button>
                    )}
                    {!isTerminal && (
                      <>
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() => {
                            setEditingApprovalId(card.id);
                            setEditSubject(card.subject || "");
                            setEditBody(card.body || "");
                          }}
                          className="px-3 py-1.5 rounded bg-slate-700 hover:bg-slate-600 disabled:opacity-50 text-xs font-bold text-white"
                        >
                          Edit Draft
                        </button>
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() => {
                            const localVal = scheduleInputs[card.id] || defaultScheduleLocal();
                            const iso = new Date(localVal).toISOString();
                            onApprovalDecision(card.id, "schedule", { scheduled_for: iso });
                          }}
                          className="px-3 py-1.5 rounded bg-cyan-700 hover:bg-cyan-600 disabled:opacity-50 text-xs font-bold text-white flex items-center gap-1"
                        >
                          <CalendarClock className="w-3.5 h-3.5" /> Schedule
                        </button>
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() =>
                            onApprovalDecision(card.id, "reject", {
                              rejection_reason: rejectionReasons[card.id] || undefined,
                            })
                          }
                          className="px-3 py-1.5 rounded bg-amber-700 hover:bg-amber-600 disabled:opacity-50 text-xs font-bold text-white flex items-center gap-1"
                        >
                          <XCircle className="w-3.5 h-3.5" /> Reject
                        </button>
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() =>
                            onApprovalDecision(card.id, "blacklist", {
                              rejection_reason: rejectionReasons[card.id] || undefined,
                            })
                          }
                          className="px-3 py-1.5 rounded bg-red-800 hover:bg-red-700 disabled:opacity-50 text-xs font-bold text-white"
                        >
                          Blacklist / Suppress
                        </button>
                      </>
                    )}

                    {card.pdf_report_asset_id && (
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => onDownloadOrOpenAsset(card.pdf_report_asset_id, undefined, true)}
                        className="px-3 py-1.5 rounded bg-indigo-700 hover:bg-indigo-600 disabled:opacity-50 text-xs font-semibold text-white"
                      >
                        Preview PDF
                      </button>
                    )}
                    {card.video_demo_asset_id && (
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() =>
                          openInlineVideoModal(
                            card.business_name || "Prospect Demo",
                            card.video_demo_asset_id
                          )
                        }
                        className="px-3 py-1.5 rounded bg-purple-700 hover:bg-purple-600 disabled:opacity-50 text-xs font-semibold text-white"
                      >
                        Preview Video
                      </button>
                    )}
                    {canDispatch && (
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => setConfirmDispatchCard(card)}
                        className="px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-xs font-bold text-white ml-auto"
                      >
                        Dispatch Approved Message
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Manual Opt-Out (STOP) & Verified WhatsApp Opt-In Form + Suppression Ledger */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <div>
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            <span>Manual Opt-Out (STOP) &amp; Verified WhatsApp / Email Opt-In</span>
          </h3>
          <p className="text-xs text-slate-400 mt-0.5">
            Record explicit opt-in consent or immediate permanent suppression. Any inbound message containing STOP / UNSUBSCRIBE / CANCEL enforces instant opt-out.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <div>
            <label className="text-slate-400 block mb-1">Channel</label>
            <select
              value={supChannel}
              onChange={(e) => setSupChannel(e.target.value)}
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
            >
              <option value="whatsapp">WhatsApp</option>
              <option value="email">Email</option>
              <option value="any">Any Channel</option>
            </select>
          </div>
          <div>
            <label className="text-slate-400 block mb-1">Email or E.164 Phone</label>
            <input
              value={supValue}
              onChange={(e) => setSupValue(e.target.value)}
              placeholder="+12125550199 or owner@clinic.com"
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
            />
          </div>
          <div>
            <label className="text-slate-400 block mb-1">Reason / Consent Source</label>
            <input
              value={supReason}
              onChange={(e) => setSupReason(e.target.value)}
              placeholder="user_request or explicit_consent"
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
            />
          </div>
          <div>
            <label className="text-slate-400 block mb-1">Inbound Message (Optional STOP Test)</label>
            <input
              value={supInboundMsg}
              onChange={(e) => setSupInboundMsg(e.target.value)}
              placeholder="e.g. STOP or YES please send"
              className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={!supValue.trim() || busy !== null}
            onClick={async () => {
              await onRecordOptOut({
                channel: supChannel,
                value: supValue.trim(),
                reason: supReason.trim() || "user_request",
              });
              setSupValue("");
              setSupInboundMsg("");
            }}
            className="px-3.5 py-2 rounded-lg bg-red-800 hover:bg-red-700 disabled:opacity-50 text-xs font-bold text-white inline-flex items-center gap-1.5"
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            <span>Record Opt-Out (STOP)</span>
          </button>
          <button
            type="button"
            disabled={!supValue.trim() || busy !== null}
            onClick={async () => {
              await onRecordOptIn({
                channel: supChannel,
                value: supValue.trim(),
                reason: supReason.trim() || "explicit_opt_in",
                inbound_message: supInboundMsg.trim() || undefined,
              });
              setSupValue("");
              setSupInboundMsg("");
            }}
            className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-bold text-white inline-flex items-center gap-1.5"
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Record Opt-In (STOP-Guarded)</span>
          </button>
        </div>

        <div className="border-t border-slate-800 pt-4 space-y-2">
          <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
            Permanent Suppression &amp; Opt-In Compliance Ledger ({suppressions.length})
          </h4>
          {suppressions.length === 0 ? (
            <p className="text-xs text-slate-500">No suppression or opt-in records logged yet.</p>
          ) : (
            <div className="divide-y divide-slate-800 text-xs">
              {suppressions.map((s) => (
                <div key={s.id} className="py-2 flex flex-wrap justify-between gap-2">
                  <span>
                    <b>[{String(s.channel || "").toUpperCase()}]</b> {s.value_normalized}
                  </span>
                  <span className={s.status === "suppressed" ? "text-red-400 font-bold" : "text-emerald-400 font-bold"}>
                    {String(s.status || "").toUpperCase()} ({s.reason})
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
