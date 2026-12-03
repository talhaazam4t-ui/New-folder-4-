import type { Metadata } from "next";
import React from "react";
import { ArrowRight, CalendarCheck2, CheckCircle2, PhoneCall, PhoneForwarded, ShieldCheck } from "lucide-react";
import { MarketingHeader } from "@/components/marketing/MarketingHeader";
import { MarketingFooter } from "@/components/marketing/MarketingFooter";
import { FaqAccordion } from "@/components/marketing/HomeInteractiveSections";

export const metadata: Metadata = {
  title: "24/7 AI Voice Receptionist",
  description:
    "Never miss an inbound business phone call. Teloxtech AI Voice Receptionist answers in under 1 second, books directly into Cal.com, and transfers urgent callers to your team.",
  alternates: { canonical: "/ai-voice-receptionist/" },
  openGraph: {
    title: "24/7 AI Voice Receptionist | Teloxtech",
    description:
      "Automated business phone answering, real-time Cal.com booking, and live human call transfer powered by Retell AI and Telnyx.",
    url: "https://teloxtech.stream/ai-voice-receptionist/",
    siteName: "Teloxtech",
    type: "website",
  },
};

const VOICE_FAQS = [
  {
    question: "How does Teloxtech's AI Voice Receptionist handle my existing phone number?",
    answer:
      "Teloxtech provisions a dedicated Telnyx voice number and provides step-by-step call-forwarding instructions so unanswered or after-hours calls route seamlessly to your AI Receptionist.",
  },
  {
    question: "Can the AI Receptionist book appointments while still on the call?",
    answer:
      "Yes. It connects directly to your Cal.com availability, confirms an open time slot with the caller during the conversation, and sends an instant confirmation.",
  },
  {
    question: "What happens if a caller has an emergency or asks for a human?",
    answer:
      "You configure an escalation forwarding number. Whenever an urgent case or human transfer request is detected, the AI bridges the call directly to your staff.",
  },
];

const VOICE_JSON_LD = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Service",
      name: "Teloxtech 24/7 AI Voice Receptionist",
      provider: { "@type": "Organization", name: "Teloxtech", url: "https://teloxtech.stream/" },
      serviceType: "AI Phone Receptionist & Appointment Booking",
      areaServed: ["US", "GB", "AE", "CA", "AU", "PK"],
      offers: { "@type": "Offer", priceCurrency: "USD", price: "99" },
    },
    {
      "@type": "FAQPage",
      mainEntity: VOICE_FAQS.map((f) => ({
        "@type": "Question",
        name: f.question,
        acceptedAnswer: { "@type": "Answer", text: f.answer },
      })),
    },
  ],
};

export default function AiVoiceReceptionistPage() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-slate-950 text-white">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(VOICE_JSON_LD) }}
      />
      <MarketingHeader />

      <main className="px-4 py-12 sm:px-8 sm:py-16">
        <div className="max-w-5xl mx-auto space-y-14">
          <section className="space-y-5 text-center max-w-3xl mx-auto">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-400">
              <PhoneCall className="h-3.5 w-3.5" /> Flagship Voice AI
            </span>
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight">
              24/7 AI Phone Receptionist with Live Cal.com Booking
            </h1>
            <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
              Teloxtech answers every inbound call in under a second—day, night, or weekend—answers
              business FAQs, books appointments in Cal.com, and transfers urgent callers to your
              team.
            </p>
            <div className="flex flex-wrap justify-center gap-3 pt-2">
              <a
                href="/register/?service=office-receptionist"
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-6 py-3 text-sm font-semibold text-white transition"
              >
                <span>Start Free Workspace Setup</span>
                <ArrowRight className="h-4 w-4" />
              </a>
              <a
                href="/#live-demo"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 px-6 py-3 text-sm font-semibold text-slate-200 transition"
              >
                <span>Hear Call Samples</span>
              </a>
            </div>
          </section>

          <section className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2.5">
              <CalendarCheck2 className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Real-Time Cal.com Scheduling</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Checks live calendar slots during the phone call and books confirmed appointments
                without double-booking.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2.5">
              <PhoneForwarded className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Instant Live Human Transfer</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Detects emergency keywords or VIP requests and bridges the call immediately to your
                designated staff line.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-2.5">
              <ShieldCheck className="h-5 w-5 text-emerald-400" />
              <h2 className="text-base font-bold text-white">Transcripts &amp; Call Summaries</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Every call is logged with full transcript, AI summary, caller contact details, and
                booking status in your workspace.
              </p>
            </div>
          </section>

          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 sm:p-8 space-y-4">
            <h2 className="text-xl font-extrabold text-white">
              What is included in AI Voice Receptionist plans?
            </h2>
            <ul className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs sm:text-sm text-slate-300">
              {[
                "Starter ($99/mo): 150 voice mins/mo + Cal.com booking",
                "Growth ($249/mo): 500 voice mins/mo + live human transfer",
                "Enterprise ($599/mo): 1,500+ voice mins/mo + priority routing",
                "Trained on your website URL, PDFs, hours & approved FAQs",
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
              AI Voice Receptionist FAQs
            </h2>
            <FaqAccordion items={VOICE_FAQS} />
          </section>
        </div>
      </main>

      <MarketingFooter />
    </div>
  );
}
