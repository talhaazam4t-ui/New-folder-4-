"use client";

import React from "react";
import Link from "next/link";
import { Lock, Sparkles } from "lucide-react";

interface TierLockedCardProps {
  requiredTier: "Growth" | "Enterprise";
  featureName: string;
  description: string;
}

export function TierLockedCard({ requiredTier, featureName, description }: TierLockedCardProps) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm max-w-2xl mx-auto my-8">
      <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-amber-50 text-amber-600 border border-amber-200">
        <Lock className="h-7 w-7" />
      </div>
      <span className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
        <Sparkles className="h-3.5 w-3.5" />
        Requires {requiredTier} Plan
      </span>
      <h2 className="mt-3 text-xl font-bold text-slate-900">{featureName} is Locked</h2>
      <p className="mt-2 text-sm text-slate-600 max-w-md mx-auto">{description}</p>
      <div className="mt-6 flex items-center justify-center gap-3">
        <Link
          href="/billing"
          className="rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 transition"
        >
          View Plan Upgrades
        </Link>
        <Link
          href="/voice-os/client"
          className="rounded-xl border border-slate-200 px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 transition"
        >
          Back to Receptionist Home
        </Link>
      </div>
    </div>
  );
}
