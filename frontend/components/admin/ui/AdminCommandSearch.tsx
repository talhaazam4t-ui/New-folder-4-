"use client";

import React, { useEffect, useState } from "react";
import { Search, X } from "lucide-react";

export interface AdminQuickJumpTarget {
  id: string;
  label: string;
  description: string;
  keywords: string;
  href?: string;
}

export const ADMIN_JUMP_TARGETS: AdminQuickJumpTarget[] = [
  {
    id: "overview",
    label: "1. Overview & Approvals",
    description: "KPIs, Bank Transfer Approvals, Pending Human Approvals",
    keywords: "overview kpi bank payment approval",
  },
  {
    id: "clients",
    label: "2. Clients & Workspaces",
    description: "Client directory, provision workspace, industry & quotas",
    keywords: "clients tenants workspaces provision governance",
  },
  {
    id: "services",
    label: "3. 7 Services & Pricing",
    description: "Canonical 7 services, prices, active toggles, live metrics",
    keywords: "service catalog pricing receptionist whatsapp finance marketing",
  },
  {
    id: "voice_os",
    label: "4. Voice OS & Prompts",
    description: "SignalWire SIP, LiveKit, Tenants, Handoff Queue, Prompt Manager",
    keywords: "voice os sip did handoff audit prompts templates",
  },
  {
    id: "leads",
    label: "5. Lead Finder & Growth Hub",
    description: "Maps Lead Generator, AI Score, Lead Hunter, Demo Studio",
    keywords: "lead finder generate qualify hunter revenue intelligence",
  },
  {
    id: "integrations",
    label: "6. Integrations & Settings",
    description: "Master API Keys, WhatsApp OAuth, Google OAuth, Global AI Settings, Legacy Retell",
    keywords: "integrations keys whatsapp gmail calendar oauth settings retell",
  },
  {
    id: "monitoring",
    label: "System Health & Audit Logs",
    description: "AI cost telemetry, dead-letter queue, audit logs",
    keywords: "monitoring logs health cost audit",
  },
  {
    id: "revenue_intel",
    label: "Revenue Intel & Demo Studio",
    description: "15 Agents, Competitor SWOT & Video/PDF Demo Studio",
    keywords: "revenue intelligence demo video swot",
    href: "/revenue-intelligence",
  },
  {
    id: "lead_hunter_page",
    label: "Lead Hunter (Intl & USA Hot Clients)",
    description: "Open full Lead Hunter & Voice OS bridge",
    keywords: "lead hunter usa hot clients",
    href: "/lead-hunter",
  },
];

export function AdminCommandSearch({
  onSelectTarget,
}: {
  onSelectTarget?: (targetId: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const filtered = ADMIN_JUMP_TARGETS.filter((t) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      t.label.toLowerCase().includes(q) ||
      t.description.toLowerCase().includes(q) ||
      t.keywords.toLowerCase().includes(q)
    );
  });

  const handleChoose = (item: AdminQuickJumpTarget) => {
    setOpen(false);
    setQuery("");
    if (item.href) {
      window.location.href = item.href;
      return;
    }
    if (onSelectTarget) {
      onSelectTarget(item.id);
    } else {
      window.dispatchEvent(new CustomEvent("talox:admin-jump", { detail: { id: item.id } }));
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="hidden md:flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-400 hover:border-slate-700 hover:text-white transition"
      >
        <Search className="h-3.5 w-3.5 text-emerald-400" />
        <span>Quick Jump...</span>
        <kbd className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-mono text-slate-300">
          Ctrl+K
        </kbd>
      </button>

      {open && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/75 pt-20 px-4 backdrop-blur-xs"
          onClick={() => setOpen(false)}
        >
          <div
            className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-950 shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2 border-b border-slate-800 px-4 py-3">
              <Search className="h-4 w-4 text-emerald-400 shrink-0" />
              <input
                type="text"
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Type service, lead, whatsapp, voice, keys, client..."
                className="w-full bg-transparent text-sm text-white placeholder-slate-500 focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="max-h-80 overflow-y-auto divide-y divide-slate-900 p-2">
              {filtered.length === 0 ? (
                <p className="p-4 text-center text-xs text-slate-500">No matching admin section.</p>
              ) : (
                filtered.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleChoose(item)}
                    className="w-full text-left rounded-lg px-3 py-2.5 hover:bg-slate-900 transition flex flex-col gap-0.5"
                  >
                    <span className="text-xs font-semibold text-white">{item.label}</span>
                    <span className="text-[11px] text-slate-400">{item.description}</span>
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
