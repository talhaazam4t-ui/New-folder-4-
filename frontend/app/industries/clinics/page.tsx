import type { Metadata } from "next";
import React from "react";
import { ArrowRight, CalendarCheck2, PhoneForwarded, Stethoscope } from "lucide-react";
import { MarketingHeader } from "@/components/marketing/MarketingHeader";
import { MarketingFooter } from "@/components/marketing/MarketingFooter";

export const metadata: Metadata = {
  title: "AI Receptionist & WhatsApp Booking for Clinics",
  description:
    "Capture after-hours patient calls and WhatsApp inquiries for medical and dental clinics. Automated Cal.com scheduling, appointment reminders, and urgent staff transfer.",
  alternates: { canonical: "/industries/clinics/" },
};

export default function ClinicsIndustryPage() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-slate-950 text-white">
      <MarketingHeader />
      <main className="px-4 py-12 sm:px-8 sm:py-16">
        <div className="max-w-5xl mx-auto space-y-12">
          <section className="space-y-5 text-center max-w-3xl mx-auto">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-400">
              <Stethoscope className="h-3.5 w-3.5" /> Healthcare &amp; Dental Playbook
            </span>
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight">
              AI Receptionist &amp; WhatsApp Intake for Clinics &amp; Hospitals
            </h1>
            <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
              Stop losing new patients to voicemail when your front desk is busy or closed.
              Teloxtech answers patient calls and WhatsApp messages 24/7, schedules consultations in
              Cal.com, and escalates urgent cases to on-duty clinical staff.
            </p>
            <div className="flex flex-wrap justify-center gap-3 pt-2">
              <a
                href="/register/?industry=Clinics%20%2F%20Hospitals"
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-6 py-3 text-sm font-semibold text-white transition"
              >
                <span>Setup Clinic Workspace</span>
                <ArrowRight className="h-4 w-4" />
              </a>
              <a
                href="/#live-demo"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 px-6 py-3 text-sm font-semibold text-slate-200 transition"
              >
                <span>Hear Clinic Call Demo</span>
              </a>
            </div>
          </section>

          <section className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2">
              <CalendarCheck2 className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">After-Hours Patient Booking</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Patients calling in the evening or on weekends book directly into available clinic
                slots without waiting until morning.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2">
              <PhoneForwarded className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Urgent Care Escalation</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Emergency keywords trigger immediate live call transfer to your on-call doctor or
                front-desk coordinator.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2">
              <Stethoscope className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">WhatsApp Reminders &amp; Triage</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Automated WhatsApp confirmations, clinic location pins, and pre-visit FAQs reduce
                front-desk phone load.
              </p>
            </div>
          </section>
        </div>
      </main>
      <MarketingFooter />
    </div>
  );
}
