import type { Metadata } from "next";
import React from "react";
import { ArrowRight, Building2, CalendarCheck2, Users } from "lucide-react";
import { MarketingHeader } from "@/components/marketing/MarketingHeader";
import { MarketingFooter } from "@/components/marketing/MarketingFooter";

export const metadata: Metadata = {
  title: "AI Lead Qualification & Viewing Scheduler for Real Estate",
  description:
    "Respond to real estate buyer and renter inquiries in under 5 seconds on phone and WhatsApp. Qualify budget, location, and timeline, then book property viewings in Cal.com.",
  alternates: { canonical: "/industries/real-estate/" },
};

export default function RealEstateIndustryPage() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-slate-950 text-white">
      <MarketingHeader />
      <main className="px-4 py-12 sm:px-8 sm:py-16">
        <div className="max-w-5xl mx-auto space-y-12">
          <section className="space-y-5 text-center max-w-3xl mx-auto">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-400">
              <Building2 className="h-3.5 w-3.5" /> Real Estate &amp; Property Playbook
            </span>
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight">
              AI Lead Qualification &amp; Viewing Scheduler for Real Estate
            </h1>
            <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
              Property buyers move to the next agency within minutes if nobody answers. Teloxtech
              answers calls and WhatsApp messages 24/7, qualifies budget, preferred area, and
              timeline, and schedules viewings straight onto your agents&apos; calendars.
            </p>
            <div className="flex flex-wrap justify-center gap-3 pt-2">
              <a
                href="/register/?industry=Real%20Estate%20%2F%20Property"
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-6 py-3 text-sm font-semibold text-white transition"
              >
                <span>Setup Real Estate Workspace</span>
                <ArrowRight className="h-4 w-4" />
              </a>
              <a
                href="/#live-demo"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 px-6 py-3 text-sm font-semibold text-slate-200 transition"
              >
                <span>Hear Real Estate Demo</span>
              </a>
            </div>
          </section>

          <section className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2">
              <Users className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Budget &amp; Timeline Qualification</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Captures buy vs. rent intent, target neighborhood, budget range, and move-in date
                before routing to your agent.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2">
              <CalendarCheck2 className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Automated Viewing Bookings</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Books qualified prospects into open Cal.com viewing slots and sends WhatsApp
                location confirmations.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2">
              <Building2 className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Rent &amp; Tenant Follow-Up</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Optional Financial Tracking add-on logs property rent schedules and prepares payment
                reminders with human approval.
              </p>
            </div>
          </section>
        </div>
      </main>
      <MarketingFooter />
    </div>
  );
}
