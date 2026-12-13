"use client";

import React, { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";
import { TierLockedCard } from "@/components/voice-os/modals/TierLockedCard";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosAnalyticsSummary } from "@/lib/voice-os/types";

const CHART_COLORS = ["#10b981", "#3b82f6", "#f59e0b", "#ef4444", "#8b5cf6"];

export default function VoiceOsAnalyticsPage() {
  const { tenantConfig } = useVoiceOsAuth();
  const [summary, setSummary] = useState<VosAnalyticsSummary | null>(null);

  useEffect(() => {
    if (!tenantConfig?.crm_dashboard_enabled) return;
    void voiceOsApi.client.analyticsSummary().then(setSummary).catch(() => undefined);
  }, [tenantConfig?.crm_dashboard_enabled]);

  if (tenantConfig && !tenantConfig.crm_dashboard_enabled) {
    return (
      <TierLockedCard
        requiredTier="Growth"
        featureName="Voice CRM & Analytics Dashboard"
        description="Unlock real-time call volume trends, sentiment distribution, AI vs Human breakdown, and collected payment KPIs."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">CRM & Voice Analytics</h2>
        <p className="text-sm text-slate-600">Live metrics calculated strictly from your Voice OS calls, bookings, and paid links.</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold text-slate-500">Total Calls</p>
          <p className="mt-1.5 text-2xl font-bold text-slate-900">{summary?.total_calls ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold text-slate-500">Answer Rate</p>
          <p className="mt-1.5 text-2xl font-bold text-slate-900">{summary?.answer_rate_pct ?? 0}%</p>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold text-slate-500">Avg Duration</p>
          <p className="mt-1.5 text-2xl font-bold text-slate-900">{summary?.avg_duration_seconds ?? 0}s</p>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold text-slate-500">Appointments Booked</p>
          <p className="mt-1.5 text-2xl font-bold text-slate-900">{summary?.appointments_booked ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold text-slate-500">Payments Collected</p>
          <p className="mt-1.5 text-2xl font-bold text-emerald-700">${(summary?.payments_collected_usd ?? 0).toFixed(2)}</p>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Daily Call Volume</h3>
          {!summary || summary.daily_series.length === 0 ? (
            <p className="text-xs text-slate-500 py-12 text-center">No call volume data recorded yet.</p>
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={summary.daily_series}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Area type="monotone" dataKey="calls" stroke="#10b981" fill="#d1fae5" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Sentiment Distribution</h3>
          {!summary || summary.sentiment_breakdown.length === 0 ? (
            <p className="text-xs text-slate-500 py-12 text-center">No sentiment data yet.</p>
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={summary.sentiment_breakdown}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={45}
                    outerRadius={75}
                  >
                    {summary.sentiment_breakdown.map((entry, idx) => (
                      <Cell key={entry.name} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
