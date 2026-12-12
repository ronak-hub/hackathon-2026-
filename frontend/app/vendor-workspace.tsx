"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { apiEnabled, apiRequest } from "../lib/api";
import { getSavedCoordinates } from "../lib/location";

type Vendor = {
  id: string;
  name: string;
  category: string;
  description: string;
  phone: string;
  lat: number | null;
  lng: number | null;
  services: string[];
  price_min: number | null;
  price_max: number | null;
  area: string;
  radius_km: number;
  hours: Record<string, string>;
  languages: string[];
  whatsapp: string;
  social_links: Record<string, string>;
  is_open: boolean;
  verified_level: string;
  verification_status: string;
  rating: number | null;
  review_count: number;
  distance_km?: number | null;
  lead_count?: number;
  favourite_count?: number;
};

type Props = {
  signedIn: boolean;
  role: string;
  onSignIn: () => void;
};

function messageFrom(error: unknown) {
  return error instanceof Error ? error.message : "Could not load vendor information.";
}

export function VendorWorkspace({ signedIn, role, onSignIn }: Props) {
  const [tab, setTab] = useState<"Browse" | "My profile">("Browse");
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [mine, setMine] = useState<Vendor[]>([]);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [openNow, setOpenNow] = useState(false);
  const [latitude, setLatitude] = useState(() => {
    const coordinates = getSavedCoordinates();
    return coordinates ? String(coordinates.lat) : "";
  });
  const [longitude, setLongitude] = useState(() => {
    const coordinates = getSavedCoordinates();
    return coordinates ? String(coordinates.lng) : "";
  });
  const [radius, setRadius] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  const canManage = role === "vendor" || role === "shop_owner";
  const visibleVendors = useMemo(() => vendors.filter((vendor) => !category || vendor.category === category), [category, vendors]);

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      if (!apiEnabled()) {
        setLoading(false);
        setError("Vendor API is not configured.");
        return;
      }
      setLoading(true);
      setError("");
      const params = new URLSearchParams({ sort: "name" });
      if (query.trim()) params.set("q", query.trim());
      if (verifiedOnly) params.set("verified_only", "true");
      if (openNow) params.set("open_now", "true");
      if (latitude.trim() || longitude.trim() || radius.trim()) {
        if (!latitude.trim() || !longitude.trim()) {
          setLoading(false);
          setError("Enter both latitude and longitude to use distance filtering.");
          setVendors([]);
          return;
        }
        params.set("lat", latitude);
        params.set("lng", longitude);
        if (radius.trim()) params.set("radius_km", radius);
      }
      void apiRequest<{ items: Vendor[] }>(`/vendors?${params.toString()}`)
        .then((result) => {
          if (active) setVendors(result.items);
        })
        .catch((requestError: unknown) => {
          if (active) setError(messageFrom(requestError));
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 250);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [latitude, longitude, openNow, query, radius, verifiedOnly]);

  useEffect(() => {
    if (!signedIn || !canManage) return;
    let active = true;
    void apiRequest<{ items: Vendor[] }>("/vendors/mine/dashboard")
      .then((result) => {
        if (active) setMine(result.items);
      })
      .catch((requestError: unknown) => {
        if (active) setError(messageFrom(requestError));
      });
    return () => { active = false; };
  }, [canManage, signedIn]);

  async function createProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy("profile");
    setError("");
    setNotice("");
    try {
      await apiRequest("/vendors", {
        method: "POST",
        body: JSON.stringify({
          name: String(form.get("name")),
          category: String(form.get("category")),
          description: String(form.get("description") ?? ""),
          phone: String(form.get("phone") ?? ""),
          lat: String(form.get("lat") ?? "").trim() ? Number(form.get("lat")) : null,
          lng: String(form.get("lng") ?? "").trim() ? Number(form.get("lng")) : null,
          services: String(form.get("services") ?? "").split(",").map((item) => item.trim()).filter(Boolean),
          price_min: String(form.get("price_min") ?? "").trim() ? Number(form.get("price_min")) : null,
          price_max: String(form.get("price_max") ?? "").trim() ? Number(form.get("price_max")) : null,
          area: String(form.get("area") ?? ""),
          radius_km: Number(form.get("radius_km") || 10),
          languages: String(form.get("languages") ?? "").split(",").map((item) => item.trim()).filter(Boolean),
          whatsapp: String(form.get("whatsapp") ?? ""),
          is_open: form.get("is_open") === "on",
        }),
      });
      setNotice("Vendor profile published.");
      formElement.reset();
      setTab("My profile");
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function toggleFavourite(vendor: Vendor) {
    if (!signedIn) return onSignIn();
    setBusy(`fav-${vendor.id}`);
    try {
      await apiRequest(`/vendors/${vendor.id}/favourite`, { method: "POST" });
      setNotice("Favourite updated.");
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function recordLead(vendor: Vendor, leadType: "call" | "whatsapp" | "message") {
    if (!signedIn) return onSignIn();
    setBusy(`lead-${vendor.id}`);
    try {
      await apiRequest(`/vendors/${vendor.id}/lead`, { method: "POST", body: JSON.stringify({ lead_type: leadType }) });
      setNotice(`${leadType} lead recorded.`);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function requestVerification(vendor: Vendor) {
    setBusy(`verify-${vendor.id}`);
    setError("");
    try {
      await apiRequest(`/vendors/${vendor.id}/verify-request`, {
        method: "POST",
        body: JSON.stringify({ proof_ref: `user-provided-proof:${vendor.id}` }),
      });
      setNotice("Verification request submitted.");
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="vendor-workspace">
      <div className="heading-row">
        <div><p className="eyebrow">Local vendor discovery · 92</p><h1 className="page-heading serif">Find trusted local help.</h1><p className="subheading">Search verified vendors, compare services, and record a contact lead.</p></div>
      </div>
      {error && <div className="notice-panel" role="alert"><p className="notice-text">{error}</p></div>}
      {notice && <div className="notice-panel" role="status"><p className="notice-text">{notice}</p></div>}
      <div className="tab-list" role="tablist" aria-label="Vendor sections">
        <button role="tab" aria-selected={tab === "Browse"} className={tab === "Browse" ? "active" : ""} onClick={() => setTab("Browse")}>Browse</button>
        <button role="tab" aria-selected={tab === "My profile"} className={tab === "My profile" ? "active" : ""} onClick={() => setTab("My profile")}>My profile</button>
      </div>
      {tab === "Browse" && (
        <section>
          <div className="filter-row">
            <label><span className="field-label">Search</span><input className="field-input" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Name, service or area" /></label>
            <label><span className="field-label">Category</span><input className="field-input" value={category} onChange={(event) => setCategory(event.target.value)} placeholder="Repair, tailor..." /></label>
            <label><span className="field-label">Latitude</span><input className="field-input" value={latitude} onChange={(event) => setLatitude(event.target.value)} inputMode="decimal" /></label>
            <label><span className="field-label">Longitude</span><input className="field-input" value={longitude} onChange={(event) => setLongitude(event.target.value)} inputMode="decimal" /></label>
            <label><span className="field-label">Radius (km)</span><input className="field-input" type="number" min="0.1" max="500" value={radius} onChange={(event) => setRadius(event.target.value)} /></label>
            <label className="filter-chip"><input type="checkbox" checked={verifiedOnly} onChange={(event) => setVerifiedOnly(event.target.checked)} /> Verified only</label>
            <label className="filter-chip"><input type="checkbox" checked={openNow} onChange={(event) => setOpenNow(event.target.checked)} /> Open now</label>
          </div>
          {loading && <p role="status">Loading vendors…</p>}
          {!loading && visibleVendors.length === 0 && <div className="empty-state"><strong>No vendors match.</strong>Try another search or clear filters.</div>}
          <div className="listing-grid">{visibleVendors.map((vendor) => (
            <article className="listing-card" key={vendor.id}>
              <div className="listing-body">
                <div className="inline-row" style={{ justifyContent: "space-between" }}><h2 className="notice-title">{vendor.name}</h2>{vendor.verified_level === "admin_verified" && <span className="badge">Verified</span>}</div>
                <p className="eyebrow">{vendor.category}{vendor.distance_km != null ? ` · ${vendor.distance_km.toFixed(1)} km` : ""}</p>
                <p className="notice-text">{vendor.description || "No description provided."}</p>
                <p className="notice-text">{vendor.services.join(", ") || "Services not listed"} · {vendor.area || "Area not listed"} · {vendor.is_open ? "Open now" : "Currently closed"}</p>
                {vendor.rating != null && <p className="notice-text">{vendor.rating}/5 · {vendor.review_count} reviews</p>}
                {vendor.lat != null && vendor.lng != null && <a className="text-action" href={`https://www.openstreetmap.org/?mlat=${vendor.lat}&mlon=${vendor.lng}#map=16/${vendor.lat}/${vendor.lng}`} target="_blank" rel="noreferrer">Open map ↗</a>}
                <div className="inline-row" style={{ flexWrap: "wrap", marginTop: 12 }}>
                  {vendor.phone && <a className="quiet-button" href={`tel:${vendor.phone}`} onClick={() => void recordLead(vendor, "call")}>Call</a>}
                  {vendor.whatsapp && <a className="quiet-button" href={`https://wa.me/${vendor.whatsapp.replace(/\D/g, "")}`} target="_blank" rel="noreferrer" onClick={() => void recordLead(vendor, "whatsapp")}>WhatsApp</a>}
                  <button className="quiet-button" type="button" disabled={busy === `fav-${vendor.id}`} onClick={() => void toggleFavourite(vendor)}>Favourite</button>
                  <button className="quiet-button" type="button" disabled={busy === `lead-${vendor.id}`} onClick={() => void recordLead(vendor, "message")}>Message lead</button>
                </div>
              </div>
            </article>
          ))}</div>
        </section>
      )}
      {tab === "My profile" && (
        <section>
          {!signedIn && <div className="empty-state"><strong>Sign in to manage your vendor profile.</strong><button className="primary-button" type="button" onClick={onSignIn}>Sign in</button></div>}
          {signedIn && !canManage && <div className="empty-state"><strong>Vendor or shop-owner role required.</strong></div>}
          {signedIn && canManage && (
            <>
              {mine.length > 0 && <div className="listing-grid">{mine.map((vendor) => (
                <article className="listing-card" key={vendor.id}><div className="listing-body"><h2 className="notice-title">{vendor.name}</h2><p className="notice-text">{vendor.verification_status} · {vendor.verified_level}</p><p className="notice-text">{vendor.lead_count ?? 0} leads · {vendor.favourite_count ?? 0} favourites · {vendor.review_count} reviews</p><button className="quiet-button" type="button" disabled={busy === `verify-${vendor.id}`} onClick={() => void requestVerification(vendor)}>Request admin verification</button></div></article>
              ))}</div>}
              <form onSubmit={createProfile} style={{ marginTop: 28 }}>
                <div className="section-head"><h2 className="section-title">Create vendor profile</h2></div>
                <div className="listing-grid">
                  <label className="field-group"><span className="field-label">Business name</span><input className="field-input" name="name" required /></label>
                  <label className="field-group"><span className="field-label">Category</span><input className="field-input" name="category" required /></label>
                  <label className="field-group"><span className="field-label">Phone</span><input className="field-input" name="phone" /></label>
                  <label className="field-group"><span className="field-label">WhatsApp</span><input className="field-input" name="whatsapp" /></label>
                  <label className="field-group"><span className="field-label">Area</span><input className="field-input" name="area" /></label>
                  <label className="field-group"><span className="field-label">Radius (km)</span><input className="field-input" name="radius_km" type="number" min="0.1" max="500" defaultValue="10" /></label>
                  <label className="field-group"><span className="field-label">Latitude</span><input className="field-input" name="lat" inputMode="decimal" /></label>
                  <label className="field-group"><span className="field-label">Longitude</span><input className="field-input" name="lng" inputMode="decimal" /></label>
                  <label className="field-group"><span className="field-label">Services (comma-separated)</span><input className="field-input" name="services" /></label>
                  <label className="field-group"><span className="field-label">Languages (comma-separated)</span><input className="field-input" name="languages" /></label>
                  <label className="field-group"><span className="field-label">Minimum price</span><input className="field-input" name="price_min" type="number" min="0" /></label>
                  <label className="field-group"><span className="field-label">Maximum price</span><input className="field-input" name="price_max" type="number" min="0" /></label>
                </div>
                <label className="field-group"><span className="field-label">Description</span><textarea className="field-textarea" name="description" maxLength={2000} /></label>
                <label className="inline-row" style={{ justifyContent: "start", marginBottom: 16 }}><input type="checkbox" name="is_open" defaultChecked /> Open now</label>
                <button className="primary-button" type="submit" disabled={busy === "profile"}>{busy === "profile" ? "Publishing…" : "Publish profile"}</button>
              </form>
            </>
          )}
        </section>
      )}
    </div>
  );
}
