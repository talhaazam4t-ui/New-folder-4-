"use client";

import { useEffect } from "react";
import Link from "next/link";
import { PhoneCall, ArrowRight } from "lucide-react";

export default function LegacyReceptionistRedirectPage() {
  useEffect(() => {
    window.location.replace("/voice-os");
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <div className="max-w-md w-full rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm space-y-4">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
          <PhoneCall className="h-6 w-6" />
        </div>
        <h1 className="text-lg font-bold text-slate-900">
          Upgraded to Open-Source Voice OS
        </h1>
        <p className="text-sm text-slate-600">
          The legacy Retell AI Receptionist has been disabled. Redirecting you to the new Open-Source Voice OS Receptionist console...
        </p>
        <Link
          href="/voice-os"
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-emerald-500 transition"
        >
          <span>Open Voice OS Console</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>
    </div>
  );
}
