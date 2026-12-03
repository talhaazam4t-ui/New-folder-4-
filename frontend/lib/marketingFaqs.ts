export interface FaqItem {
  question: string;
  answer: string;
}

export const HOMEPAGE_FAQS: FaqItem[] = [
  {
    question: "What does Teloxtech automate?",
    answer:
      "Teloxtech automates inbound business phone calls with a 24/7 AI Voice Receptionist, instant WhatsApp Business customer replies, Cal.com appointment booking, lead qualification, and optional back-office financial tracking and outreach.",
  },
  {
    question: "How do live phone calls and Cal.com bookings work?",
    answer:
      "You receive a dedicated Telnyx voice number (or forward your existing business line). When a customer calls, the AI Receptionist answers in under a second, checks real-time Cal.com availability, books the slot, and sends a confirmation.",
  },
  {
    question: "Do I need coding skills to set up Teloxtech?",
    answer:
      "No coding is required. Our 5-minute guided onboarding wizard only asks for your business hours, FAQs, Cal.com booking link, and WhatsApp or phone forwarding details.",
  },
  {
    question: "What does Human-in-the-Loop (HITL) approval mean?",
    answer:
      "Teloxtech handles routine call answering, scheduling, and draft creation automatically, while high-impact actions—such as outbound marketing campaigns, sensitive escalations, and financial adjustments—wait for your one-click approval.",
  },
  {
    question: "Which industries does Teloxtech support?",
    answer:
      "Teloxtech includes ready playbooks for Medical Clinics & Hospitals, Real Estate & Property Agencies, Financing & Advisory firms, and E-Commerce & Local Services, plus custom industry workflows configured during onboarding.",
  },
  {
    question: "How much does Teloxtech cost?",
    answer:
      "Core plans start at $99/mo (Starter), $249/mo (Growth — Most Popular), and $599/mo (Enterprise), with clear monthly voice minute and WhatsApp conversation quotas and zero hidden fees.",
  },
  {
    question: "Is Teloxtech available outside Pakistan?",
    answer:
      "Yes. Teloxtech supports businesses globally across the USA, UK, UAE, Canada, Australia, Singapore, and Pakistan in English and Urdu.",
  },
  {
    question: "How is my business data isolated and protected?",
    answer:
      "Every workspace is strictly isolated using PostgreSQL Row Level Security (RLS), encrypted OAuth/API credentials, and server-side PII protection so client records are never shared across workspaces.",
  },
];
