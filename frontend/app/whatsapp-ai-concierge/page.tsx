import type { Metadata } from "next";
import React from "react";
import { ArrowRight, CalendarCheck2, CheckCircle2, MessageSquare, ShieldCheck, Users } from "lucide-react";
import { MarketingHeader } from "@/components/marketing/MarketingHeader";
import { MarketingFooter } from "@/components/marketing/MarketingFooter";
import { FaqAccordion } from "@/components/marketing/HomeInteractiveSections";
import { SUPPORT_WHATSAPP_LINK } from "@/lib/auth";

export const metadata: Metadata = {
  title: "WhatsApp Business AI Concierge",
  description:
    "Reply to every WhatsApp customer inquiry in seconds 24/7. Teloxtech qualifies leads, books Cal.com appointments, sends reminders, and supports seamless human takeover.",
  alternates: { canonical: "/whatsapp-ai-concierge/" },
  openGraph: {
    title: "WhatsApp Business AI Concierge | Teloxtech",
    description:
      "24/7 WhatsApp Cloud API Concierge with instant replies, appointment booking, and human inbox takeover.",
    url: "https://teloxtech.stream/whatsapp-ai-concierge/",
    siteName: "Teloxtech",
    type: "website",
  },
};

const WA_FAQS = [
  {
    question: "Does Teloxtech use the official Meta WhatsApp Cloud API?",
    answer:
      "Yes. Teloxtech connects via the official Meta WhatsApp Cloud API so your business number remains compliant and reliable.",
  },
  {
    question: "Can my team take over a WhatsApp chat manually anytime?",
    answer:
      "Yes. Inside the Live CRM Inbox, your staff can pause AI replies on any conversation with one click and respond directly.",
  },
  {
    question: "Does WhatsApp AI send appointment reminders?",
    answer:
      "Yes. Once an appointment is booked via voice or WhatsApp, automated confirmation and reminder workflows help reduce no-shows.",
  },
];

export default function WhatsAppConciergePage() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-slate-950 text-white">
      <MarketingHeader />

      <main className="px-4 py-12 sm:px-8 sm:py-16">
        <div className="max-w-5xl mx-auto space-y-14">
          <section className="space-y-5 text-center max-w-3xl mx-auto">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-400">
              <MessageSquare className="h-3.5 w-3.5" /> Official Meta Cloud API
            </span>
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight">
              24/7 WhatsApp Business AI Concierge &amp; Auto-Booking
            </h1>
            <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
              Answer customer questions instantly on WhatsApp, qualify inbound leads, book Cal.com
              appointments, and hand off complex inquiries to your staff in real time.
            </p>
            <div className="flex flex-wrap justify-center gap-3 pt-2">
              <a
                href="/register/?service=whatsapp-business-concierge"
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-6 py-3 text-sm font-semibold text-white transition"
              >
                <span>Start Free Workspace Setup</span>
                <ArrowRight className="h-4 w-4" />
              </a>
              <a
                href={SUPPORT_WHATSAPP_LINK}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 px-6 py-3 text-sm font-semibold text-emerald-300 transition"
              >
                <span>Test WhatsApp Demo</span>
              </a>
            </div>
          </section>

          <section className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2.5">
              <CalendarCheck2 className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">In-Chat Appointment Booking</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Customers pick a consultation time right inside WhatsApp synced with Cal.com and
                Google Calendar.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2.5">
              <Users className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">1-Click Human Takeover</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Monitor every WhatsApp thread in your Live CRM Inbox and step in manually whenever
                needed.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2.5">
              <ShieldCheck className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Opt-In &amp; STOP Compliance</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Built-in opt-in tracking and instant STOP suppression ensure compliant business
                messaging.
              </p>
            </div>
          </section>

          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 sm:p-8 space-y-4">
            <h2 className="text-xl font-extrabold text-white">WhatsApp Concierge Plans</h2>
            <ul className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs sm:text-sm text-slate-300">
              {[
                "Starter ($99/mo): 1,000 WhatsApp AI conversations/mo",
                "Growth ($249/mo): 3,000 WhatsApp conversations/mo + Voice + CRM",
                "Enterprise ($599/mo): 10,000+ conversations + multi-agent inbox",
                "Supports English & Urdu inquiries 24/7",
              ].map((item) => (
                <li key={item} className="flex items-start gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </section>

          <section className="space-y-4 max-w-3xl mx-auto">
            <h2 className="text-xl font-extrabold text-white text-center">
              WhatsApp AI Concierge FAQs
            </h2>
            <FaqAccordion items={WA_FAQS} />
          </section>
        </div>
      </main>

      <MarketingFooter />
    </div>
  );
}
