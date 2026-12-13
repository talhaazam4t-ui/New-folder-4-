"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Calendar, Download, Plus, X, XCircle } from "lucide-react";
import { useVosToast } from "@/components/voice-os/ui/ToastProvider";
import { resolveAccessToken, voiceOsApi } from "@/lib/voice-os/api";
import type { VosAppointment, VosOpenSlot } from "@/lib/voice-os/types";

export default function VoiceOsAppointmentsPage() {
  const { pushToast } = useVosToast();
  const [appointments, setAppointments] = useState<VosAppointment[]>([]);
  const [slotDate, setSlotDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [slots, setSlots] = useState<VosOpenSlot[]>([]);
  const [showCreate, setShowCreate] = useState(false);

  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("+14155550100");
  const [serviceName, setServiceName] = useState("Consultation");
  const [selectedStartIso, setSelectedStartIso] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [appts, openSlots] = await Promise.all([
        voiceOsApi.appointments.list(),
        voiceOsApi.appointments.slots(slotDate),
      ]);
      setAppointments(appts.items);
      setSlots(openSlots.slots);
      if (openSlots.slots.length > 0 && !selectedStartIso) {
        setSelectedStartIso(openSlots.slots[0].start_iso);
      }
    } catch {
      // Initial empty state
    }
  }, [selectedStartIso, slotDate]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleBook = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await voiceOsApi.appointments.create({
        customer_name: customerName,
        customer_phone_e164: customerPhone,
        service_name: serviceName,
        start_time_iso: selectedStartIso,
        created_by: "dashboard",
      });
      pushToast({ kind: "success", title: "Appointment confirmed" });
      setShowCreate(false);
      setCustomerName("");
      await loadAll();
    } catch (err) {
      pushToast({ kind: "error", title: "Booking conflict or error", message: err instanceof Error ? err.message : undefined });
    }
  };

  const handleDownloadIcs = async (id: string) => {
    const token = await resolveAccessToken();
    const res = await fetch(voiceOsApi.appointments.inviteUrl(id), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const text = await res.text();
    const blob = new Blob([text], { type: "text/calendar" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `appointment-${id}.ics`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Open-Source Appointments Calendar</h2>
          <p className="text-sm text-slate-600">Double-booking protected via PostgreSQL GIST with downloadable RFC-5545 .ics invites.</p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
        >
          <Plus className="h-4 w-4" />
          New Appointment
        </button>
      </div>

      {/* Slot Preview */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Calendar className="h-4 w-4 text-emerald-600" />
            Available Slots
          </h3>
          <input
            type="date"
            value={slotDate}
            onChange={(e) => setSlotDate(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <div className="flex flex-wrap gap-2">
          {slots.length === 0 ? (
            <p className="text-xs text-slate-500">No open slots on this date.</p>
          ) : (
            slots.map((s) => (
              <button
                key={s.start_iso}
                type="button"
                onClick={() => {
                  setSelectedStartIso(s.start_iso);
                  setShowCreate(true);
                }}
                className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
              >
                {s.display_local}
              </button>
            ))
          )}
        </div>
      </div>

      {/* Appointments Table */}
      <div className="rounded-2xl border border-slate-200 bg-white overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Customer</th>
              <th className="px-4 py-3">Service</th>
              <th className="px-4 py-3">Start Time</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {appointments.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                  No appointments scheduled yet.
                </td>
              </tr>
            ) : (
              appointments.map((appt) => (
                <tr key={appt.id}>
                  <td className="px-4 py-3">
                    <p className="font-semibold text-slate-900">{appt.customer_name}</p>
                    <p className="text-xs font-mono text-slate-500">{appt.customer_phone_e164}</p>
                  </td>
                  <td className="px-4 py-3">{appt.service_name}</td>
                  <td className="px-4 py-3 text-xs">{new Date(appt.start_time).toLocaleString()}</td>
                  <td className="px-4 py-3 capitalize text-xs font-semibold">{appt.status}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button
                      type="button"
                      onClick={() => void handleDownloadIcs(appt.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-semibold hover:bg-slate-100"
                    >
                      <Download className="h-3.5 w-3.5" />
                      .ics
                    </button>
                    {appt.status !== "cancelled" && (
                      <button
                        type="button"
                        onClick={async () => {
                          await voiceOsApi.appointments.cancel(appt.id);
                          pushToast({ kind: "info", title: "Appointment cancelled" });
                          await loadAll();
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Cancel
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form onSubmit={handleBook} className="w-full max-w-md rounded-2xl bg-white p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold">New Manual Appointment</h3>
              <button type="button" onClick={() => setShowCreate(false)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <input
              type="text"
              required
              value={customerName}
              onChange={(e) => setCustomerName(e.target.value)}
              placeholder="Customer Name"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              required
              value={customerPhone}
              onChange={(e) => setCustomerPhone(e.target.value)}
              placeholder="+14155550100"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
            />
            <input
              type="text"
              required
              value={serviceName}
              onChange={(e) => setServiceName(e.target.value)}
              placeholder="Service Name"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              required
              value={selectedStartIso}
              onChange={(e) => setSelectedStartIso(e.target.value)}
              placeholder="ISO Start Time (e.g. 2027-01-12T10:00:00-05:00)"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-mono"
            />
            <button type="submit" className="w-full rounded-xl bg-emerald-600 py-2.5 text-sm font-semibold text-white">
              Confirm Appointment
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
