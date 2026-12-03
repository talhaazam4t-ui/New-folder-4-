import type { Metadata } from "next";
import React from "react";
import { ArrowRight, Globe2, MessageSquare, Sparkles } from "lucide-react";
import { MarketingHeader } from "@/components/marketing/MarketingHeader";
import { MarketingFooter } from "@/components/marketing/MarketingFooter";
import { SUPPORT_WHATSAPP_LINK, SUPPORT_WHATSAPP_NUMBER } from "@/lib/auth";

export const metadata: Metadata = {
  title: "About Teloxtech",
  description:
    "Learn about Teloxtech's mission to help clinics, real estate agencies, and service businesses never miss a phone call or WhatsApp lead.",
  alternates: { canonical: "/about/" },
};

export default function AboutPage() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-slate-950 text-white">
      <MarketingHeader />
      <main className="px-4 py-12 sm:px-8 sm:py-16">
        <div className="max-w-4xl mx-auto space-y-10">
          <section className="space-y-4 text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-400">
              <Sparkles className="h-3.5 w-3.5" /> About Teloxtech
            </span>
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight">
              Built So Growing Businesses Never Lose a Lead to Voicemail
            </h1>
            <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
              Teloxtech combines 24/7 AI Phone Reception, official WhatsApp Cloud API concierge
              automation, and Cal.com scheduling with human-in-the-loop safety controls—without
              requiring you to hire an engineering team.
            </p>
          </section>

          <section className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2.5">
              <Globe2 className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Global &amp; Bilingual Ready</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Serving clinics, property agencies, financial advisors, and e-commerce brands
                across the USA, UK, UAE, Canada, Australia, and Pakistan in English and Urdu.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-3">
              <MessageSquare className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Direct Support &amp; Walkthrough</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Reach our team directly on WhatsApp at{" "}
                <span className="text-emerald-400 font-mono font-semibold">
                  {SUPPORT_WHATSAPP_NUMBER}
                </span>{" "}
                or start your guided workspace setup online.
              </p>
              <div className="flex flex-wrap gap-2.5 pt-1">
                <a
                  href={SUPPORT_WHATSAPP_LINK}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-xs font-semibold text-white transition"
                >
                  <span>Chat on WhatsApp</span>
                </a>
                <a
                  href="/register/"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 px-4 py-2 text-xs font-semibold text-slate-200 transition"
                >
                  <span>Start Free Workspace Setup</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </a>
              </div>
            </div>
          </section>
        </div>
      </main>
      <MarketingFooter />
    </div>
  );
}
