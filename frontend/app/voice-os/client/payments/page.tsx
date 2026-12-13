"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CreditCard, ExternalLink, Plus, X } from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { TierLockedCard } from "@/components/voice-os/modals/TierLockedCard";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosPaymentLink } from "@/lib/voice-os/types";

export default function VoiceOsPaymentsPage() {
  const { tenantConfig } = useVoiceOsAuth();
  const { pushToast } = useVosToast();
  const [links, setLinks] = useState<VosPaymentLink[]>([]);
  const [showCreate, setShowCreate] = useState(false);

  const [amountUsd, setAmountUsd] = useState("49.00");
  const [provider, setProvider] = useState<"lemon_squeezy" | "stripe">("lemon_squeezy");
  const [description, setDescription] = useState("Service Deposit");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");

  const loadLinks = useCallback(async () => {
    try {
      const res = await voiceOsApi.payments.listLinks();
      setLinks(res.items);
    } catch {
      // Ignore locked/empty errors
    }
  }, []);

  useEffect(() => {
    if (tenantConfig?.payment_links_enabled) {
      void loadLinks();
    }
  }, [loadLinks, tenantConfig?.payment_links_enabled]);

  if (tenantConfig && !tenantConfig.payment_links_enabled) {
    return (
      <TierLockedCard
        requiredTier="Growth"
        featureName="In-Call Hosted Payment Links"
        description="Send PCI-safe Lemon Squeezy or Stripe checkout links mid-call and get instant spoken confirmation when paid."
      />
    );
  }

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const amountCents = Math.max(100, Math.round(Number(amountUsd) * 100));
      await voiceOsApi.payments.createLink({
        provider,
        amount_cents: amountCents,
        currency: "USD",
        description,
        customer_phone_e164: phone.trim() || undefined,
        customer_email: email.trim() || undefined,
      });
      pushToast({ kind: "success", title: "Hosted payment link created" });
      setShowCreate(false);
      await loadLinks();
    } catch (err) {
      pushToast({ kind: "error", title: "Failed to create link", message: err instanceof Error ? err.message : undefined });
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">PCI-Safe Hosted Payment Links</h2>
          <p className="text-sm text-slate-600">Create hosted checkout links without ever handling card numbers over voice.</p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
        >
          <Plus className="h-4 w-4" />
          Send Payment Link
        </button>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Amount</th>
              <th className="px-4 py-3">Provider</th>
              <th className="px-4 py-3">Recipient</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Checkout</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {links.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                  No payment links generated yet.
                </td>
              </tr>
            ) : (
              links.map((item) => (
                <tr key={item.id}>
                  <td className="px-4 py-3 font-semibold">
                    ${(item.amount_cents / 100).toFixed(2)} {item.currency}
                  </td>
                  <td className="px-4 py-3 capitalize text-xs">{item.provider.replace("_", " ")}</td>
                  <td className="px-4 py-3 text-xs font-mono">
                    {item.customer_phone_e164 || item.customer_email || "Walk-in / Call"}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
                        item.status === "paid"
                          ? "bg-emerald-100 text-emerald-800"
                          : item.status === "sent"
                          ? "bg-blue-100 text-blue-800"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {item.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <a
                      href={item.checkout_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:underline"
                    >
                      <CreditCard className="h-3.5 w-3.5" />
                      Open <ExternalLink className="h-3 w-3" />
                    </a>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form onSubmit={handleCreate} className="w-full max-w-md rounded-2xl bg-white p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold">Generate Hosted Checkout Link</h3>
              <button type="button" onClick={() => setShowCreate(false)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <input
                type="number"
                step="0.01"
                min="1"
                required
                value={amountUsd}
                onChange={(e) => setAmountUsd(e.target.value)}
                placeholder="Amount USD"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <select
                value={provider}
                onChange={(e) => setProvider(e.target.value as "lemon_squeezy" | "stripe")}
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="lemon_squeezy">Lemon Squeezy</option>
                <option value="stripe">Stripe</option>
              </select>
            </div>
            <input
              type="text"
              required
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Payment description"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="Customer Phone E.164 (optional)"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
            />
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Customer Email (optional)"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <button type="submit" className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white">
              Create Hosted Link
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
