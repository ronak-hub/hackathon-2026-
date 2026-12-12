"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiEnabled, apiRequest } from "../lib/api";

type TourismService = {
  id: string;
  title: string;
  category: string;
  base_price: number;
  taxes_pct: number;
  fees: number;
  capacity: number;
  lat: number | null;
  lng: number | null;
  duration: string;
  inclusions: string[];
  exclusions: string[];
  languages: string[];
  meeting_point: string;
  cancellation_policy: string;
  photos: string[];
};

type Booking = {
  id: string;
  service_id: string;
  service_title: string;
  date: string;
  participants: number;
  total_price: number;
  code: string;
  status: string;
  can_manage: boolean;
  is_tourist: boolean;
};

function messageFrom(error: unknown) {
  return error instanceof Error ? error.message : "Could not load tourism data.";
}

export function TourismWorkspace({ signedIn, role, onSignIn }: { signedIn: boolean; role: string; onSignIn: () => void }) {
  const [services, setServices] = useState<TourismService[]>([]);
  const [selectedServiceId, setSelectedServiceId] = useState("");
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [category, setCategory] = useState("");
  const [language, setLanguage] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  const selectedService = services.find((item) => item.id === selectedServiceId);

  useEffect(() => {
    if (!apiEnabled()) return;
    let active = true;
    const params = new URLSearchParams();
    if (category) params.set("category", category);
    if (language) params.set("lang", language);
    if (maxPrice) params.set("max_price", maxPrice);
    void apiRequest<{ items: TourismService[] }>(`/tourism/search?${params.toString()}`)
      .then((result) => {
        if (active) {
          setServices(result.items);
          setSelectedServiceId((current) => result.items.some((item) => item.id === current) ? current : result.items[0]?.id ?? "");
        }
      })
      .catch((requestError: unknown) => {
        if (active) setError(messageFrom(requestError));
      });
    return () => { active = false; };
  }, [category, language, maxPrice]);

  useEffect(() => {
    if (!apiEnabled() || !signedIn) return;
    let active = true;
    void apiRequest<{ items: Booking[] }>("/tourism/bookings/mine")
      .then((result) => {
        if (active) setBookings(result.items);
      })
      .catch((requestError: unknown) => {
        if (active) setError(messageFrom(requestError));
      });
    return () => { active = false; };
  }, [signedIn]);

  async function createService(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy("service");
    setError("");
    try {
      await apiRequest("/tourism/services", {
        method: "POST",
        body: JSON.stringify({
          title: String(form.get("title")),
          category: String(form.get("category")),
          base_price: Number(form.get("base_price")),
          taxes_pct: Number(form.get("taxes_pct") || 0),
          fees: Number(form.get("fees") || 0),
          capacity: Number(form.get("capacity") || 1),
          duration: String(form.get("duration") ?? ""),
          inclusions: String(form.get("inclusions") ?? "").split(",").map((item) => item.trim()).filter(Boolean),
          exclusions: String(form.get("exclusions") ?? "").split(",").map((item) => item.trim()).filter(Boolean),
          languages: String(form.get("languages") ?? "").split(",").map((item) => item.trim()).filter(Boolean),
          meeting_point: String(form.get("meeting_point") ?? ""),
          cancellation_policy: String(form.get("cancellation_policy") ?? ""),
          lat: String(form.get("lat") ?? "").trim() ? Number(form.get("lat")) : null,
          lng: String(form.get("lng") ?? "").trim() ? Number(form.get("lng")) : null,
        }),
      });
      setNotice("Tour service published.");
      formElement.reset();
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function book(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    if (!selectedServiceId) return;
    const form = new FormData(event.currentTarget);
    setBusy("booking");
    setError("");
    try {
      const result = await apiRequest<Booking>(`/tourism/services/${selectedServiceId}/bookings`, {
        method: "POST",
        body: JSON.stringify({ date: new Date(String(form.get("date"))).toISOString(), participants: Number(form.get("participants")) }),
      });
      setBookings((current) => [result, ...current.filter((item) => item.id !== result.id)]);
      setNotice(`Booking code ${result.code}.`);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function setAvailability(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    if (!selectedServiceId) return;
    const form = new FormData(event.currentTarget);
    setBusy("availability");
    try {
      await apiRequest(`/tourism/services/${selectedServiceId}/availability`, {
        method: "PUT",
        body: JSON.stringify({ date: new Date(String(form.get("date"))).toISOString(), capacity: Number(form.get("capacity")), blackout: form.get("blackout") === "on" }),
      });
      setNotice("Availability saved.");
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function updateBooking(bookingId: string, status: string) {
    setBusy(`booking-status-${bookingId}`);
    try {
      await apiRequest(`/tourism/bookings/${bookingId}`, { method: "PATCH", body: JSON.stringify({ status }) });
      setBookings((current) => current.map((item) => item.id === bookingId ? { ...item, status } : item));
      setNotice(`Booking ${status}.`);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="tourism-workspace">
      <div className="heading-row"><div><p className="eyebrow">Tourism microbusiness · 103</p><h1 className="page-heading serif">Book a local experience.</h1><p className="subheading">Browse transparent services, choose a date, and manage capacity-safe bookings.</p></div></div>
      {error && <div className="notice-panel" role="alert"><p className="notice-text">{error}</p></div>}
      {notice && <div className="notice-panel" role="status"><p className="notice-text">{notice}</p></div>}
      <div className="filter-row"><label><span className="field-label">Category</span><input className="field-input" value={category} onChange={(event) => setCategory(event.target.value)} /></label><label><span className="field-label">Language</span><input className="field-input" value={language} onChange={(event) => setLanguage(event.target.value)} /></label><label><span className="field-label">Maximum base price</span><input className="field-input" type="number" min="0" value={maxPrice} onChange={(event) => setMaxPrice(event.target.value)} /></label></div>
      <div className="listing-grid">{services.map((service) => <article className="listing-card" key={service.id}><div className="listing-body"><h2 className="notice-title">{service.title}</h2><p className="eyebrow">{service.category} · {service.duration || "Duration not listed"}</p><p className="notice-text">From ₹{service.base_price.toLocaleString("en-IN")} · {service.languages.join(", ") || "Languages not listed"} · capacity {service.capacity}</p><p className="notice-text">{service.inclusions.join(", ") || "Inclusions not listed"}</p><button className="quiet-button" type="button" onClick={() => setSelectedServiceId(service.id)}>Choose service</button></div></article>)}</div>
      {selectedService && (
        <section style={{ marginTop: 28 }}>
          <h2 className="section-title">{selectedService.title}</h2>
          <p className="notice-text">{selectedService.meeting_point || "Meeting point not listed"} · {selectedService.cancellation_policy || "Cancellation terms not listed"}</p>
          <div className="content-columns">
            <form onSubmit={book}><div className="field-group"><label className="field-label" htmlFor="tour-date">Date</label><input id="tour-date" className="field-input" name="date" type="datetime-local" required /></div><div className="field-group"><label className="field-label" htmlFor="tour-participants">Participants</label><input id="tour-participants" className="field-input" name="participants" type="number" min="1" max={selectedService.capacity} required /></div><button className="primary-button" type="submit" disabled={busy === "booking"}>Review & book</button></form>
            {signedIn && (role === "vendor" || role === "shop_owner") && <form onSubmit={setAvailability}><h3 className="section-title">Set availability</h3><div className="field-group"><label className="field-label" htmlFor="availability-date">Date</label><input id="availability-date" className="field-input" name="date" type="datetime-local" required /></div><div className="field-group"><label className="field-label" htmlFor="availability-capacity">Capacity</label><input id="availability-capacity" className="field-input" name="capacity" type="number" min="0" required /></div><label className="inline-row" style={{ justifyContent: "start" }}><input type="checkbox" name="blackout" /> Blackout date</label><button className="quiet-button" type="submit" disabled={busy === "availability"}>Save availability</button></form>}
          </div>
        </section>
      )}
      {signedIn && <section style={{ marginTop: 28 }}>
        <h2 className="section-title">{role === "vendor" || role === "shop_owner" ? "Tour bookings" : "Your bookings"}</h2>
        {bookings.length === 0 ? <div className="empty-state">No tour bookings yet.</div> : <div className="plain-list">{bookings.map((item) => <article className="plain-row" key={item.id}>
          <div>
            <div className="item-name">{item.service_title}</div>
            <div className="item-detail">{new Date(item.date).toLocaleString("en-IN")} · {item.participants} participant(s) · ₹{item.total_price.toLocaleString("en-IN")}</div>
            <div className="item-detail">Booking {item.code} · {item.status}</div>
          </div>
          <div className="inline-row">
            {item.can_manage && item.status === "pending" && <>
              <button className="quiet-button" type="button" disabled={busy === `booking-status-${item.id}`} onClick={() => void updateBooking(item.id, "confirmed")}>Confirm</button>
              <button className="quiet-button" type="button" disabled={busy === `booking-status-${item.id}`} onClick={() => void updateBooking(item.id, "declined")}>Decline</button>
            </>}
            {item.can_manage && item.status === "confirmed" && <button className="quiet-button" type="button" disabled={busy === `booking-status-${item.id}`} onClick={() => void updateBooking(item.id, "completed")}>Complete</button>}
            {item.is_tourist && (item.status === "pending" || item.status === "confirmed") && <button className="quiet-button" type="button" disabled={busy === `booking-status-${item.id}`} onClick={() => void updateBooking(item.id, "cancelled")}>Cancel booking</button>}
          </div>
        </article>)}</div>}
      </section>}
      {signedIn && (role === "vendor" || role === "shop_owner") && (
        <section style={{ marginTop: 28 }}>
          <h2 className="section-title">Publish a tourism service</h2>
          <form onSubmit={createService}><div className="listing-grid"><label className="field-group"><span className="field-label">Title</span><input className="field-input" name="title" required /></label><label className="field-group"><span className="field-label">Category</span><input className="field-input" name="category" required /></label><label className="field-group"><span className="field-label">Base price</span><input className="field-input" name="base_price" type="number" min="0.01" step="0.01" required /></label><label className="field-group"><span className="field-label">Taxes (%)</span><input className="field-input" name="taxes_pct" type="number" min="0" step="0.01" defaultValue="0" /></label><label className="field-group"><span className="field-label">Fees</span><input className="field-input" name="fees" type="number" min="0" step="0.01" defaultValue="0" /></label><label className="field-group"><span className="field-label">Capacity</span><input className="field-input" name="capacity" type="number" min="1" defaultValue="1" /></label><label className="field-group"><span className="field-label">Duration</span><input className="field-input" name="duration" /></label><label className="field-group"><span className="field-label">Languages</span><input className="field-input" name="languages" /></label><label className="field-group"><span className="field-label">Meeting point</span><input className="field-input" name="meeting_point" /></label></div><label className="field-group"><span className="field-label">Inclusions</span><textarea className="field-textarea" name="inclusions" /></label><label className="field-group"><span className="field-label">Exclusions</span><textarea className="field-textarea" name="exclusions" /></label><label className="field-group"><span className="field-label">Cancellation policy</span><textarea className="field-textarea" name="cancellation_policy" /></label><button className="primary-button" type="submit" disabled={busy === "service"}>Publish service</button></form>
        </section>
      )}
    </div>
  );
}
