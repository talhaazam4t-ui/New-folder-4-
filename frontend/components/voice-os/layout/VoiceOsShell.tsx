"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  ArrowLeft,
  BarChart3,
  Building2,
  Calendar,
  CreditCard,
  Headphones,
  LayoutDashboard,
  LogOut,
  Menu,
  PhoneCall,
  Radio,
  Rocket,
  Settings,
  Shield,
  Sparkles,
  Target,
  X,
} from "lucide-react";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  visible: boolean;
}

export function VoiceOsShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/voice-os";
  const { user, tenantConfig, loading, error, signOut } = useVoiceOsAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const isAdmin = Boolean(user?.is_super_admin);
  const isHumanRep = user?.role === "human_rep";
  const isAdminArea = pathname.startsWith("/voice-os/admin");

  const adminNav: NavItem[] = [
    { label: "System Overview", href: "/voice-os/admin", icon: Activity, visible: isAdmin },
    { label: "Tenants & Config", href: "/voice-os/admin/tenants", icon: Building2, visible: isAdmin },
    { label: "SIP Number Pool", href: "/voice-os/admin/numbers", icon: Radio, visible: isAdmin },
    { label: "Human Handoff Queue", href: "/voice-os/admin/handoff", icon: Headphones, visible: isAdmin || isHumanRep },
    { label: "Audit Logs", href: "/voice-os/admin/audit", icon: Shield, visible: isAdmin },
  ];

  const clientNav: NavItem[] = [
    { label: "Receptionist Home", href: "/voice-os/client", icon: LayoutDashboard, visible: true },
    { label: "Voice Onboarding", href: "/voice-os/onboarding", icon: Sparkles, visible: true },
    { label: "Settings & Audio", href: "/voice-os/client/settings", icon: Settings, visible: true },
    { label: "Appointments", href: "/voice-os/client/appointments", icon: Calendar, visible: true },
    { label: "Call Logs & DTMF", href: "/voice-os/client/calls", icon: PhoneCall, visible: true },
    { label: "Payment Links", href: "/voice-os/client/payments", icon: CreditCard, visible: true },
    { label: "CRM Analytics", href: "/voice-os/client/analytics", icon: BarChart3, visible: true },
    { label: "Lead Discovery", href: "/voice-os/client/leads", icon: Target, visible: true },
    { label: "Outbound Campaigns", href: "/voice-os/client/campaigns", icon: Rocket, visible: true },
  ];

  const navItems = (isAdminArea ? adminNav : clientNav).filter((i) => i.visible);

  const used = Number(tenantConfig?.minutes_used || 0);
  const limit = Number(tenantConfig?.monthly_minute_limit || 0);
  const usagePct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col lg:flex-row">
      {/* Mobile backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/50 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-slate-950 text-slate-100 flex flex-col transition-transform lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between px-4 py-4 border-b border-slate-800">
          <div>
            <span className="text-[10px] font-bold uppercase tracking-widest text-emerald-400">
              Open-Source Voice
            </span>
            <h1 className="text-base font-bold text-white">TeloxTech Voice OS</h1>
          </div>
          <button
            type="button"
            className="lg:hidden text-slate-400 hover:text-white"
            onClick={() => setMobileOpen(false)}
            aria-label="Close sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href || pathname === `${item.href}/`;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-emerald-500 text-slate-950 font-semibold"
                    : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}

          {isAdmin && (
            <div className="pt-4 mt-4 border-t border-slate-800">
              <Link
                href={isAdminArea ? "/voice-os/client" : "/voice-os/admin"}
                onClick={() => setMobileOpen(false)}
                className="flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold text-amber-300 hover:bg-slate-800"
              >
                {isAdminArea ? "Switch to Client View" : "Switch to Admin Console"}
              </Link>
            </div>
          )}
        </nav>

        <div className="p-3 border-t border-slate-800 space-y-2">
          <Link
            href="/dashboard"
            className="flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Main TeloxTech Portal
          </Link>
          <button
            type="button"
            onClick={() => void signOut()}
            className="w-full flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-rose-300 hover:bg-slate-800"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 bg-white border-b border-slate-200 px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden rounded-lg border border-slate-200 p-2 text-slate-700"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex flex-wrap items-center gap-2">
              {user && (
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700 capitalize">
                  {user.is_super_admin ? "Super Admin" : user.role.replace("_", " ")}
                </span>
              )}
              {tenantConfig && (
                <>
                  <span className="rounded-full bg-blue-50 border border-blue-200 px-2.5 py-0.5 text-xs font-semibold text-blue-800 capitalize">
                    {tenantConfig.plan_tier}
                  </span>
                  <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                    {tenantConfig.primary_voice_provider === "open_source" ? "Open-Source Engine" : "Retell AI"}
                  </span>
                  <span className="rounded-full bg-violet-50 border border-violet-200 px-2.5 py-0.5 text-xs font-semibold text-violet-800 capitalize">
                    {tenantConfig.active_mode.replace("_", " ")}
                  </span>
                </>
              )}
            </div>
          </div>

          {tenantConfig && (
            <div className="flex items-center gap-3 min-w-[200px]">
              <div className="text-right">
                <p className="text-[11px] font-semibold text-slate-600">
                  {used} / {limit} mins used
                </p>
                <div className="w-36 h-2 rounded-full bg-slate-200 overflow-hidden mt-0.5">
                  <div
                    className={`h-full ${usagePct > 85 ? "bg-rose-500" : "bg-emerald-500"}`}
                    style={{ width: `${usagePct}%` }}
                  />
                </div>
              </div>
            </div>
          )}
        </header>

        <main className="flex-1 p-4 sm:p-6">
          {loading ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              Loading Voice OS workspace...
            </div>
          ) : error ? (
            <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
              {error}
            </div>
          ) : (
            children
          )}
        </main>
      </div>
    </div>
  );
}
