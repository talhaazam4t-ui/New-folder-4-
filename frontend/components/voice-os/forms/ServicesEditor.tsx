"use client";

import React from "react";
import { Plus, Trash2 } from "lucide-react";
import type { VosServiceItem } from "@/lib/voice-os/types";

interface ServicesEditorProps {
  value: VosServiceItem[];
  onChange: (next: VosServiceItem[]) => void;
}

export function ServicesEditor({ value, onChange }: ServicesEditorProps) {
  const addItem = () => {
    onChange([...value, { name: "", price: "", description: "" }]);
  };

  const updateItem = (idx: number, patch: Partial<VosServiceItem>) => {
    onChange(value.map((item, i) => (i === idx ? { ...item, ...patch } : item)));
  };

  const removeItem = (idx: number) => {
    onChange(value.filter((_, i) => i !== idx));
  };

  return (
    <div className="space-y-3">
      {value.map((item, idx) => (
        <div key={idx} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 space-y-2.5">
          <div className="flex flex-wrap gap-2 items-center">
            <input
              type="text"
              value={item.name}
              onChange={(e) => updateItem(idx, { name: e.target.value })}
              placeholder="Service name (e.g. Emergency HVAC Tune-up)"
              className="flex-1 min-w-[200px] rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
            />
            <input
              type="text"
              value={item.price || ""}
              onChange={(e) => updateItem(idx, { price: e.target.value })}
              placeholder="Starting price (e.g. $99)"
              className="w-40 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={() => removeItem(idx)}
              className="rounded-lg border border-rose-200 p-1.5 text-rose-600 hover:bg-rose-50"
              aria-label="Remove service"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
          <input
            type="text"
            value={item.description || ""}
            onChange={(e) => updateItem(idx, { description: e.target.value })}
            placeholder="Brief spoken description of what this includes"
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
          />
        </div>
      ))}

      <button
        type="button"
        onClick={addItem}
        className="inline-flex items-center gap-1.5 rounded-xl border border-dashed border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
      >
        <Plus className="h-4 w-4" />
        Add Service
      </button>
    </div>
  );
}
