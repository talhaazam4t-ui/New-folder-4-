"use client";

import React from "react";
import type { VosDaySchedule } from "@/lib/voice-os/types";

const WEEKDAYS = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
] as const;

interface BusinessHoursEditorProps {
  value: Record<string, VosDaySchedule>;
  onChange: (next: Record<string, VosDaySchedule>) => void;
}

export function BusinessHoursEditor({ value, onChange }: BusinessHoursEditorProps) {
  const getDay = (day: string): VosDaySchedule =>
    value[day] || { open: "09:00", close: "17:00", closed: day === "sunday" };

  const updateDay = (day: string, patch: Partial<VosDaySchedule>) => {
    const next: Record<string, VosDaySchedule> = {};
    for (const key of WEEKDAYS) {
      next[key] = key === day ? { ...getDay(key), ...patch } : getDay(key);
    }
    onChange(next);
  };

  return (
    <div className="space-y-2">
      {WEEKDAYS.map((day) => {
        const cfg = getDay(day);
        return (
          <div
            key={day}
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5"
          >
            <span className="w-28 text-sm font-semibold capitalize text-slate-800">{day}</span>

            <label className="flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={!cfg.closed}
                onChange={(e) => updateDay(day, { closed: !e.target.checked })}
                className="h-4 w-4 rounded border-slate-300 text-blue-600"
              />
              <span>{cfg.closed ? "Closed" : "Open"}</span>
            </label>

            <div className="flex items-center gap-2">
              <input
                type="time"
                value={cfg.open}
                disabled={cfg.closed}
                onChange={(e) => updateDay(day, { open: e.target.value })}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs disabled:opacity-40"
              />
              <span className="text-xs text-slate-400">to</span>
              <input
                type="time"
                value={cfg.close}
                disabled={cfg.closed}
                onChange={(e) => updateDay(day, { close: e.target.value })}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs disabled:opacity-40"
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
