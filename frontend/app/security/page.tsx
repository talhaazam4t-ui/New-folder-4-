import type { Metadata } from "next";
import React from "react";
import { CheckCircle2, Lock, ShieldCheck, UserCheck } from "lucide-react";
import { MarketingHeader } from "@/components/marketing/MarketingHeader";
import { MarketingFooter } from "@/components/marketing/MarketingFooter";

export const metadata: Metadata = {
  title: "Security, Data Isolation & Human-in-the-Loop Controls",
  description:
    "How Teloxtech protects your business data: PostgreSQL Row Level Security (RLS), encrypted OAuth tokens, PII redaction, and mandatory human approvals.",
  alternates: { canonical: "/security/" },
};

export default function SecurityPage() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-slate-950 text-white">
      <MarketingHeader />
      <main className="px-4 py-12 sm:px-8 sm:py-16">
        <div className="max-w-4xl mx-auto space-y-10">
          <section className="space-y-4 text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-400">
              <ShieldCheck className="h-3.5 w-3.5" /> Enterprise-Grade Safety
            </span>
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight">
              Strict Workspace Isolation &amp; Human-in-the-Loop Control
            </h1>
            <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
              Teloxtech is architected so AI speeds up your operations without ever taking
              unapproved financial or external communication risks.
            </p>
          </section>

          <section className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2.5">
              <Lock className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Multi-Tenant Row Level Security</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Every workspace is isolated at the database layer using strict tenant membership
                policies. Leads, call transcripts, and financial records are never shared across
                clients.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2.5">
              <UserCheck className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Mandatory Human Approvals</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                High-impact actions—outbound outreach campaigns, refunds, and sensitive
                escalations—pause in your Approval Center until an authorized team member clicks
                Approve.
              </p>
            </div>
          </section>

          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-3">
            <h2 className="text-lg font-bold text-white">Core Security Safeguards</h2>
            <ul className="space-y-2 text-xs sm:text-sm text-slate-300">
              {[
                "HTTPS encryption in transit and encrypted storage for OAuth & API integration secrets.",
                "Server-side JWT & role-based access control (Owner, Admin, Manager, Staff, Viewer).",
                "Google API Limited Use compliance for Gmail & Google Calendar connections.",
                "Permanent opt-out and STOP suppression enforcement across messaging channels.",
              ].map((line) => (
                <li key={line} className="flex items-start gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                  <span>{line}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </main>
      <MarketingFooter />
    </div>
  );
}
