import React from "react";
import {
  ArrowRight,
  Building2,
  CalendarCheck2,
  CheckCircle2,
  MessageSquare,
  PhoneCall,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Stethoscope,
  Users,
  Wallet,
  Zap,
} from "lucide-react";
import { MarketingHeader } from "@/components/marketing/MarketingHeader";
import { MarketingFooter } from "@/components/marketing/MarketingFooter";
import {
  FaqAccordion,
  LiveDemoSection,
  RoiCalculatorWidget,
} from "@/components/marketing/HomeInteractiveSections";
import { HOMEPAGE_FAQS } from "@/lib/marketingFaqs";

const HOME_JSON_LD = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": "https://teloxtech.stream/#organization",
      name: "Teloxtech",
      url: "https://teloxtech.stream/",
      contactPoint: {
        "@type": "ContactPoint",
        telephone: "+92-323-8300330",
        contactType: "sales",
        availableLanguage: ["English", "Urdu"],
      },
    },
    {
      "@type": "SoftwareApplication",
      "@id": "https://teloxtech.stream/#software",
      name: "Teloxtech Managed AI Automation Suite",
      applicationCategory: "BusinessApplication",
      operatingSystem: "Web",
      url: "https://teloxtech.stream/",
      offers: {
        "@type": "AggregateOffer",
        priceCurrency: "USD",
        lowPrice: "99",
        highPrice: "599",
        offerCount: "3",
      },
    },
    {
      "@type": "FAQPage",
      "@id": "https://teloxtech.stream/#faq",
      mainEntity: HOMEPAGE_FAQS.map((faq) => ({
        "@type": "Question",
        name: faq.question,
        acceptedAnswer: {
          "@type": "Answer",
          text: faq.answer,
        },
      })),
    },
  ],
};

const PRICING_TIERS = [
  {
    name: "Starter",
    price: 99,
    audience: "Solo clinics, agents & small shops",
    popular: false,
    features: [
      "150 voice mins/mo (or WhatsApp-only)",
      "1,000 WhatsApp AI conversations/mo",
      "Cal.com booking + basic lead log",
      "5-minute guided onboarding",
    ],
    ctaLabel: "Start Free Workspace Setup",
    href: "/register/?plan=starter",
  },
  {
    name: "Growth",
    price: 249,
    audience: "Growing teams needing Voice + WhatsApp",
    popular: true,
    features: [
      "500 voice mins/mo + live human transfer",
      "3,000 WhatsApp AI conversations/mo",
      "Full AI lead qualification + CRM sync",
      "Human approval dashboard & analytics",
    ],
    ctaLabel: "Launch Growth Workspace",
    href: "/register/?plan=growth",
  },
  {
    name: "Enterprise",
    price: 599,
    audience: "Multi-location & high-volume businesses",
    popular: false,
    features: [
      "1,500+ voice mins/mo + priority routing",
      "10,000+ WhatsApp conversations + multi-agent inbox",
      "Custom CRM/API + dedicated onboarding",
      "Compliance vault + SLA support",
    ],
    ctaLabel: "Configure Enterprise",
    href: "/register/?plan=enterprise",
  },
];

export default function Home() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-slate-950 text-white">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(HOME_JSON_LD) }}
      />

      {/* 1. Header / Navigation Bar */}
      <MarketingHeader />

      <main className="px-4 py-12 sm:px-8 sm:py-16">
        <div className="max-w-6xl mx-auto space-y-20">
          {/* 2. Hero Section (Above the Fold) */}
          <section className="max-w-3xl mx-auto text-center space-y-6">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 shadow-sm">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              24/7 Managed AI Voice &amp; WhatsApp Reception
            </div>

            <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight leading-[1.1] bg-clip-text text-transparent bg-gradient-to-r from-white via-slate-100 to-emerald-200">
              Never Miss a Call or WhatsApp Lead Again — 24/7
            </h1>

            <p className="text-base sm:text-lg text-slate-300 max-w-2xl mx-auto leading-relaxed">
              Teloxtech answers your business phone calls, replies on WhatsApp, qualifies leads,
              and books appointments directly into your calendar—with human-in-the-loop approval
              controls so you stay in charge.
            </p>

            <div className="flex flex-wrap items-center justify-center gap-3.5 pt-2">
              <a
                href="/register/"
                className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-semibold transition shadow-lg shadow-emerald-900/40"
              >
                <Zap className="h-4 w-4" />
                <span>Start Free Workspace Setup</span>
                <ArrowRight className="h-4 w-4" />
              </a>

              <a
                href="#live-demo"
                className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-slate-100 text-sm font-semibold border border-slate-700 transition"
              >
                <PhoneCall className="h-4 w-4 text-emerald-400" />
                <span>Hear Live AI Call Demo &darr;</span>
              </a>
            </div>

            <p className="text-xs text-slate-400 font-medium">
              5-minute guided setup &middot; Zero coding &middot; Live human call transfer
            </p>
          </section>

          {/* 3. Interactive "Hear & Test It Live" Demo Block */}
          <LiveDemoSection />

          {/* 4. How It Works (3 Steps) */}
          <section
            id="how-it-works"
            className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 sm:p-8 space-y-6"
          >
            <div className="text-center space-y-1.5">
              <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-400">
                Zero Coding Required
              </span>
              <h2 className="text-2xl sm:text-3xl font-extrabold text-white">
                How Teloxtech Works in 3 Simple Steps
              </h2>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-5 space-y-2">
                <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-xs font-extrabold text-emerald-400">
                  1
                </span>
                <h3 className="text-sm font-bold text-white">Pick Your Industry Playbook</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Select Clinics, Real Estate, Financing, E-Commerce, or a custom workflow tailored
                  to your customer intake process.
                </p>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-5 space-y-2">
                <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-xs font-extrabold text-emerald-400">
                  2
                </span>
                <h3 className="text-sm font-bold text-white">5-Minute Guided Onboarding</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Enter your business hours, approved FAQs, Cal.com booking link, and WhatsApp or
                  phone forwarding preferences.
                </p>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-5 space-y-2">
                <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-xs font-extrabold text-emerald-400">
                  3
                </span>
                <h3 className="text-sm font-bold text-white">Go Live with Human Control</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Review call recordings, transcripts, Cal.com bookings, and 1-click outreach
                  approvals inside your isolated dashboard.
                </p>
              </div>
            </div>
          </section>

          {/* 5. Core Capabilities (4 Buyer-Friendly Cards + Integrations Strip + GEO Comparison) */}
          <section className="space-y-6">
            <div className="text-center space-y-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-400">
                Core Platform Capabilities
              </span>
              <h2 className="text-2xl sm:text-3xl font-extrabold text-white">
                Everything Needed to Capture &amp; Book Inbound Demand 24/7
              </h2>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              <a
                href="/ai-voice-receptionist/"
                className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 hover:border-emerald-500/50 transition space-y-2.5"
              >
                <PhoneCall className="h-5 w-5 text-emerald-400" />
                <h3 className="text-sm font-bold text-white">24/7 AI Phone Receptionist</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Simultaneous call handling, real-time Cal.com booking, and instant urgent human
                  transfer.
                </p>
              </a>

              <a
                href="/whatsapp-ai-concierge/"
                className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 hover:border-emerald-500/50 transition space-y-2.5"
              >
                <MessageSquare className="h-5 w-5 text-emerald-400" />
                <h3 className="text-sm font-bold text-white">WhatsApp Business Concierge</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Instant 24/7 WhatsApp replies, lead qualification, appointment reminders, and human
                  takeover.
                </p>
              </a>

              <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-2.5">
                <Users className="h-5 w-5 text-emerald-400" />
                <h3 className="text-sm font-bold text-white">Smart Lead CRM &amp; Qualification</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Automatic capture, deduplication, AI intent scoring, and instant staff handoff.
                </p>
              </div>

              <a
                href="/security/"
                className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 hover:border-emerald-500/50 transition space-y-2.5"
              >
                <ShieldCheck className="h-5 w-5 text-emerald-400" />
                <h3 className="text-sm font-bold text-white">Human-in-the-Loop Safety</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  One-click human approval for outbound campaigns, escalations, and financial
                  payouts.
                </p>
              </a>
            </div>

            <div className="text-center text-xs text-slate-400 pt-1">
              <span className="font-semibold text-slate-300">Powered by &amp; Integrates with:</span>{" "}
              Cal.com &middot; WhatsApp Cloud API &middot; Gmail &middot; Retell AI &middot; Telnyx
            </div>

            {/* GEO Fact-Dense Comparison Table */}
            <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/50">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-950/90 text-slate-300 uppercase text-[11px]">
                  <tr>
                    <th className="py-3 px-4">Capability</th>
                    <th className="py-3 px-4 text-emerald-400">Teloxtech AI Reception</th>
                    <th className="py-3 px-4">Voicemail / Missed Calls</th>
                    <th className="py-3 px-4">Traditional Call Center</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800 text-slate-300">
                  <tr>
                    <td className="py-3 px-4 font-semibold text-white">Response Speed</td>
                    <td className="py-3 px-4 text-emerald-300 font-semibold">Under 1 second, 24/7</td>
                    <td className="py-3 px-4 text-slate-400">Unanswered after hours</td>
                    <td className="py-3 px-4 text-slate-400">Hold queues / shift limits</td>
                  </tr>
                  <tr>
                    <td className="py-3 px-4 font-semibold text-white">Direct Calendar Booking</td>
                    <td className="py-3 px-4 text-emerald-300 font-semibold">Live Cal.com sync</td>
                    <td className="py-3 px-4 text-slate-400">Manual callback next day</td>
                    <td className="py-3 px-4 text-slate-400">Message taking only</td>
                  </tr>
                  <tr>
                    <td className="py-3 px-4 font-semibold text-white">Starting Cost</td>
                    <td className="py-3 px-4 text-emerald-300 font-semibold">From $99 / month</td>
                    <td className="py-3 px-4 text-slate-400">Lost inbound opportunities</td>
                    <td className="py-3 px-4 text-slate-400">$1,200+ / month staffing</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          {/* 6. Industry Playbooks (4 Cards with Internal Links) */}
          <section id="industries" className="scroll-mt-20 space-y-6">
            <div className="text-center space-y-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-400">
                Industry Playbooks
              </span>
              <h2 className="text-2xl sm:text-3xl font-extrabold text-white">
                Built for High-Intent Service Businesses
              </h2>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <a
                href="/industries/clinics/"
                className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 hover:border-emerald-500/50 transition space-y-2"
              >
                <Stethoscope className="h-5 w-5 text-emerald-400" />
                <h3 className="text-sm font-bold text-white">Clinics &amp; Hospitals</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  After-hours patient intake, Cal.com slot booking, WhatsApp reminders, and urgent
                  escalation.
                </p>
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-400 pt-1">
                  Explore Clinic Playbook <ArrowRight className="h-3 w-3" />
                </span>
              </a>

              <a
                href="/industries/real-estate/"
                className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 hover:border-emerald-500/50 transition space-y-2"
              >
                <Building2 className="h-5 w-5 text-emerald-400" />
                <h3 className="text-sm font-bold text-white">Real Estate &amp; Property</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Instant buyer/renter qualification on budget, location &amp; timeline plus automated
                  viewing booking.
                </p>
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-400 pt-1">
                  Explore Real Estate <ArrowRight className="h-3 w-3" />
                </span>
              </a>

              <a
                href="/register/?industry=Financing"
                className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 hover:border-emerald-500/50 transition space-y-2"
              >
                <Wallet className="h-5 w-5 text-emerald-400" />
                <h3 className="text-sm font-bold text-white">Financing &amp; Advisory</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  Consultation scheduling, pre-qualification intake, and strict human approval for
                  sensitive cases.
                </p>
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-400 pt-1">
                  Configure Workspace <ArrowRight className="h-3 w-3" />
                </span>
              </a>

              <a
                href="/register/?industry=E-Commerce"
                className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 hover:border-emerald-500/50 transition space-y-2"
              >
                <ShoppingBag className="h-5 w-5 text-emerald-400" />
                <h3 className="text-sm font-bold text-white">E-Commerce &amp; Local Services</h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  24/7 WhatsApp order inquiries, delivery FAQs, and instant customer support triage.
                </p>
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-400 pt-1">
                  Configure Workspace <ArrowRight className="h-3 w-3" />
                </span>
              </a>
            </div>
          </section>

          {/* 7. Interactive Missed-Call ROI Calculator + Transparent Pricing */}
          <section id="pricing" className="scroll-mt-20 space-y-8">
            <div className="text-center space-y-2">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-400">
                <Sparkles className="h-3.5 w-3.5" />
                Transparent Plans &amp; Quotas
              </span>
              <h2 className="text-2xl sm:text-3xl font-extrabold text-white">
                Simple Monthly Pricing — Zero Hidden Fees
              </h2>
            </div>

            <RoiCalculatorWidget />

            <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
              {PRICING_TIERS.map((tier) => (
                <div
                  key={tier.name}
                  className={`rounded-2xl p-6 flex flex-col justify-between space-y-6 border ${
                    tier.popular
                      ? "border-emerald-500 bg-gradient-to-b from-emerald-950/30 to-slate-950 shadow-xl shadow-emerald-950/30"
                      : "border-slate-800 bg-slate-900/70"
                  }`}
                >
                  <div className="space-y-4">
                    <div className="flex items-center justify-between">
                      <h3 className="text-lg font-extrabold text-white">{tier.name}</h3>
                      {tier.popular && (
                        <span className="rounded-full bg-emerald-500/20 border border-emerald-500/40 px-2.5 py-0.5 text-[10px] font-bold uppercase text-emerald-300">
                          Most Popular
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-400">{tier.audience}</p>
                    <p className="text-3xl font-extrabold text-white">
                      ${tier.price}
                      <span className="text-xs font-normal text-slate-400"> / mo</span>
                    </p>
                    <ul className="space-y-2.5 text-xs text-slate-300 pt-2 border-t border-slate-800">
                      {tier.features.map((f) => (
                        <li key={f} className="flex items-start gap-2">
                          <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                          <span>{f}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <a
                    href={tier.href}
                    className={`w-full inline-flex items-center justify-center gap-1.5 rounded-xl px-4 py-2.5 text-xs font-semibold transition ${
                      tier.popular
                        ? "bg-emerald-600 hover:bg-emerald-500 text-white"
                        : "bg-slate-800 hover:bg-slate-700 text-slate-100"
                    }`}
                  >
                    <span>{tier.ctaLabel}</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </a>
                </div>
              ))}
            </div>

            {/* Optional Back-Office Add-Ons */}
            <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-emerald-400">
                  Optional Back-Office Add-Ons
                </p>
                <p className="text-xs text-slate-400 mt-0.5">
                  Expand your workspace anytime inside onboarding or billing:
                </p>
              </div>
              <div className="flex flex-wrap gap-2.5 text-xs">
                <span className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-slate-200">
                  Business Financial Tracking &amp; Ledger <b className="text-emerald-400">+$99/mo</b>
                </span>
                <span className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-slate-200">
                  AI Marketing &amp; Outreach <b className="text-emerald-400">+$149/mo</b>
                </span>
                <span className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-slate-200">
                  Executive Analytics &amp; Compliance <b className="text-emerald-400">+$99/mo</b>
                </span>
              </div>
            </div>
          </section>

          {/* 8. Frequently Asked Questions (8 Expandable Items) */}
          <section id="faq" className="scroll-mt-20 space-y-6 max-w-4xl mx-auto">
            <div className="text-center space-y-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-400">
                Frequently Asked Questions
              </span>
              <h2 className="text-2xl sm:text-3xl font-extrabold text-white">
                Answers for Business Owners &amp; Operations Teams
              </h2>
            </div>
            <FaqAccordion items={HOMEPAGE_FAQS} />
          </section>
        </div>
      </main>

      <MarketingFooter />
    </div>
  );
}
