"use client";

import React from "react";
import { Plus, Trash2 } from "lucide-react";
import type { VosFaqItem } from "@/lib/voice-os/types";

interface FaqsEditorProps {
  value: VosFaqItem[];
  onChange: (next: VosFaqItem[]) => void;
}

export function FaqsEditor({ value, onChange }: FaqsEditorProps) {
  const addItem = () => {
    onChange([...value, { question: "", answer: "" }]);
  };

  const updateItem = (idx: number, patch: Partial<VosFaqItem>) => {
    onChange(value.map((item, i) => (i === idx ? { ...item, ...patch } : item)));
  };

  const removeItem = (idx: number) => {
    onChange(value.filter((_, i) => i !== idx));
  };

  return (
    <div className="space-y-3">
      {value.map((item, idx) => (
        <div key={idx} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 space-y-2">
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={item.question}
              onChange={(e) => updateItem(idx, { question: e.target.value })}
              placeholder="Caller question (e.g. Do you offer free estimates?)"
              className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium"
            />
            <button
              type="button"
              onClick={() => removeItem(idx)}
              className="rounded-lg border border-rose-200 p-1.5 text-rose-600 hover:bg-rose-50"
              aria-label="Remove FAQ"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
          <textarea
            rows={2}
            value={item.answer}
            onChange={(e) => updateItem(idx, { answer: e.target.value })}
            placeholder="Approved spoken answer"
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
        Add FAQ
      </button>
    </div>
  );
}
