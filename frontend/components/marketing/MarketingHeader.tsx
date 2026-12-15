"use client";

import React, { useState } from "react";
import { ArrowRight, ChevronDown, Menu, X } from "lucide-react";

export function MarketingHeader() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [industriesOpen, setIndustriesOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md">
      <div className="max-w-6xl mx-auto flex items-center justify-between gap-4 px-4 sm:px-8 h-16">
        <a href="/" className="flex items-center gap-2.5 group shrink-0">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 64 64"
            className="h-9 w-9 rounded-xl border border-emerald-500/30 shadow-md shadow-emerald-900/40 group-hover:border-emerald-400 transition"
            role="img"
            aria-label="Teloxtech Logo"
          >
            <rect x="4" y="4" width="56" height="56" rx="14" fill="#0f172a" />
            <path d="M20 20L32 44L44 20" stroke="#f8fafc" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" fill="none" />
            <circle cx="20" cy="20" r="3.5" fill="#10b981" />
            <circle cx="44" cy="20" r="3.5" fill="#10b981" />
            <circle cx="32" cy="44" r="4" fill="#10b981" />
          </svg>
          <div className="leading-tight">
            <span className="text-base font-extrabold tracking-tight text-white block">
              Teloxtech
            </span>
            <span className="text-[10px] font-semibold uppercase tracking-wider text-emerald-400 block">
              Managed AI Reception
            </span>
          </div>
        </a>

        <nav className="hidden md:flex items-center gap-6 text-xs font-semibold text-slate-300">
          <a href="/ai-voice-receptionist/" className="hover:text-emerald-400 transition">
            AI Receptionist
          </a>
          <a href="/whatsapp-ai-concierge/" className="hover:text-emerald-400 transition">
            WhatsApp AI
          </a>

          <div
            className="relative"
            onMouseEnter={() => setIndustriesOpen(true)}
            onMouseLeave={() => setIndustriesOpen(false)}
          >
            <button
              type="button"
              onClick={() => setIndustriesOpen((prev) => !prev)}
              className="inline-flex items-center gap-1 hover:text-emerald-400 transition py-2"
            >
              <span>Industries</span>
              <ChevronDown className="h-3.5 w-3.5" />
            </button>
            {industriesOpen && (
              <div className="absolute left-0 top-full w-56 rounded-xl border border-slate-800 bg-slate-950 p-2 shadow-xl shadow-black/40">
                <a
                  href="/industries/clinics/"
                  className="block rounded-lg px-3 py-2 text-xs text-slate-200 hover:bg-slate-900 hover:text-emerald-400 transition"
                >
                  Clinics &amp; Hospitals
                </a>
                <a
                  href="/industries/real-estate/"
                  className="block rounded-lg px-3 py-2 text-xs text-slate-200 hover:bg-slate-900 hover:text-emerald-400 transition"
                >
                  Real Estate &amp; Property
                </a>
                <a
                  href="/#industries"
                  className="block rounded-lg px-3 py-2 text-xs text-slate-200 hover:bg-slate-900 hover:text-emerald-400 transition"
                >
                  Financing &amp; Advisory
                </a>
                <a
                  href="/#industries"
                  className="block rounded-lg px-3 py-2 text-xs text-slate-200 hover:bg-slate-900 hover:text-emerald-400 transition"
                >
                  E-Commerce &amp; Local Services
                </a>
              </div>
            )}
          </div>

          <a href="/#pricing" className="hover:text-emerald-400 transition">
            Pricing
          </a>
        </nav>

        <div className="flex items-center gap-2.5">
          <a
            href="/login/"
            className="hidden sm:inline-flex rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 hover:text-white transition"
          >
            Client Sign In
          </a>
          <a
            href="/#live-demo"
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-md shadow-emerald-900/30 hover:bg-emerald-500 transition"
          >
            <span>Start Free Demo</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </a>

          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-label="Toggle navigation menu"
            className="md:hidden rounded-lg border border-slate-800 bg-slate-900 p-2 text-slate-300 hover:text-white"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="md:hidden border-t border-slate-800 bg-slate-950 px-4 py-4 space-y-2 text-xs font-semibold text-slate-200">
          <a href="/ai-voice-receptionist/" className="block py-1.5 hover:text-emerald-400">
            AI Receptionist
          </a>
          <a href="/whatsapp-ai-concierge/" className="block py-1.5 hover:text-emerald-400">
            WhatsApp AI
          </a>
          <a href="/industries/clinics/" className="block py-1.5 hover:text-emerald-400">
            Clinics &amp; Hospitals
          </a>
          <a href="/industries/real-estate/" className="block py-1.5 hover:text-emerald-400">
            Real Estate &amp; Property
          </a>
          <a href="/#pricing" className="block py-1.5 hover:text-emerald-400">
            Pricing
          </a>
          <a href="/login/" className="block py-1.5 text-emerald-400">
            Client Sign In
          </a>
        </div>
      )}
    </header>
  );
}
