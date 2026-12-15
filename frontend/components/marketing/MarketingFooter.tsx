import React from "react";
import { SUPPORT_WHATSAPP_LINK, SUPPORT_WHATSAPP_NUMBER } from "@/lib/auth";

export function MarketingFooter() {
  return (
    <footer className="mt-16 border-t border-slate-800 bg-slate-950/90 text-xs text-slate-400">
      <div className="max-w-6xl mx-auto px-4 sm:px-8 py-12 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-8">
        <div className="space-y-3">
          <a href="/" className="flex items-center gap-2">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 64 64"
              className="h-8 w-8 rounded-lg border border-emerald-500/30"
              role="img"
              aria-label="Teloxtech Logo"
            >
              <rect x="4" y="4" width="56" height="56" rx="14" fill="#0f172a" />
              <path d="M20 20L32 44L44 20" stroke="#f8fafc" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" fill="none" />
              <circle cx="20" cy="20" r="3.5" fill="#10b981" />
              <circle cx="44" cy="20" r="3.5" fill="#10b981" />
              <circle cx="32" cy="44" r="4" fill="#10b981" />
            </svg>
            <span className="text-sm font-extrabold text-white">Teloxtech</span>
          </a>
          <p className="leading-relaxed text-slate-400">
            Managed 24/7 AI Phone Receptionist, WhatsApp Business Concierge, and automated
            Cal.com booking with human-in-the-loop approval controls.
          </p>
        </div>

        <div className="space-y-2.5">
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-200">
            Products
          </p>
          <ul className="space-y-2">
            <li>
              <a href="/ai-voice-receptionist/" className="hover:text-emerald-400 transition">
                AI Voice Receptionist
              </a>
            </li>
            <li>
              <a href="/whatsapp-ai-concierge/" className="hover:text-emerald-400 transition">
                WhatsApp AI Concierge
              </a>
            </li>
            <li>
              <a href="/#pricing" className="hover:text-emerald-400 transition">
                Plans &amp; Pricing
              </a>
            </li>
            <li>
              <a href="/register/" className="hover:text-emerald-400 transition">
                Start Free Workspace Setup
              </a>
            </li>
          </ul>
        </div>

        <div className="space-y-2.5">
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-200">
            Industries &amp; Trust
          </p>
          <ul className="space-y-2">
            <li>
              <a href="/industries/clinics/" className="hover:text-emerald-400 transition">
                Clinics &amp; Hospitals
              </a>
            </li>
            <li>
              <a href="/industries/real-estate/" className="hover:text-emerald-400 transition">
                Real Estate &amp; Property
              </a>
            </li>
            <li>
              <a href="/about/" className="hover:text-emerald-400 transition">
                About Teloxtech
              </a>
            </li>
            <li>
              <a href="/security/" className="hover:text-emerald-400 transition">
                Security &amp; HITL Controls
              </a>
            </li>
            <li>
              <a href="/privacy/" className="hover:text-emerald-400 transition">
                Privacy Policy
              </a>
            </li>
            <li>
              <a href="/terms/" className="hover:text-emerald-400 transition">
                Terms of Service
              </a>
            </li>
          </ul>
        </div>

        <div className="space-y-2.5">
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-200">
            Direct Contact
          </p>
          <ul className="space-y-2">
            <li>
              <a
                href={SUPPORT_WHATSAPP_LINK}
                target="_blank"
                rel="noopener noreferrer"
                className="text-emerald-400 font-semibold hover:underline"
              >
                WhatsApp: {SUPPORT_WHATSAPP_NUMBER}
              </a>
            </li>
            <li>
              <a
                href="https://cal.com/talha-azam-jhhqzd/30min"
                target="_blank"
                rel="noopener noreferrer"
                className="hover:text-white transition"
              >
                Book a 30-Min Live Demo &rarr;
              </a>
            </li>
            <li>
              <a href="/login/" className="hover:text-white transition">
                Client Sign In
              </a>
            </li>
          </ul>
        </div>
      </div>

      <div className="border-t border-slate-900 py-4 px-4 sm:px-8 text-center text-[11px] text-slate-500">
        &copy; {new Date().getFullYear()} Teloxtech. All rights reserved.
      </div>
    </footer>
  );
}
