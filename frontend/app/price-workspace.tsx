"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiEnabled, apiRequest } from "../lib/api";
import { getSavedCoordinates } from "../lib/location";

type Price = {
  id: string;
  item: string;
  seller: string;
  pack_size: number;
  pack_unit: string;
  price: number;
  unit_price: number;
  observed_at: string;
  stale: boolean;
  source: string;
  is_community: boolean;
  is_verified: boolean;
  distance_km: number | null;
};

type BasketResult = {
  cheapest: { item: string; quantity: number; seller: string; unit_price: number; line_total: number }[];
  split_shop_total: number;
  single_shop: { seller: string; total: number };
  saving_by_split: number;
};

function messageFrom(error: unknown) {
  return error instanceof Error ? error.message : "Could not load fair-price data.";
}

export function PriceWorkspace({ signedIn, onSignIn }: { signedIn: boolean; onSignIn: () => void }) {
  const [tab, setTab] = useState<"Search" | "Publish" | "Basket">("Search");
  const [prices, setPrices] = useState<Price[]>([]);
  const [query, setQuery] = useState("");
  const [latitude, setLatitude] = useState(() => {
    const coordinates = getSavedCoordinates();
    return coordinates ? String(coordinates.lat) : "";
  });
  const [longitude, setLongitude] = useState(() => {
    const coordinates = getSavedCoordinates();
    return coordinates ? String(coordinates.lng) : "";
  });
  const [radius, setRadius] = useState("");
  const [sort, setSort] = useState("unit_price");
  const [basketText, setBasketText] = useState("");
  const [basketResult, setBasketResult] = useState<BasketResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    if (!apiEnabled()) {
      void Promise.resolve().then(() => {
        setLoading(false);
        setError("Price API is not configured.");
      });
      return;
    }
    let active = true;
    const timer = window.setTimeout(() => {
      setLoading(true);
      setError("");
      const params = new URLSearchParams({ sort });
      if (query.trim()) params.set("q", query.trim());
      if (latitude.trim() || longitude.trim() || radius.trim()) {
        if (!latitude.trim() || !longitude.trim()) {
          setLoading(false);
          setError("Enter both latitude and longitude to use distance filtering.");
          setPrices([]);
          return;
        }
        params.set("lat", latitude);
        params.set("lng", longitude);
        if (radius.trim()) params.set("radius_km", radius);
      }
      void apiRequest<{ items: Price[] }>(`/prices/search?${params.toString()}`)
        .then((result) => {
          if (active) setPrices(result.items);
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
  }, [latitude, longitude, query, radius, sort]);

  async function publishPrice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy("publish");
    setError("");
    setNotice("");
    try {
      await apiRequest("/prices", {
        method: "POST",
        body: JSON.stringify({
          item_name: String(form.get("item_name")),
          pack_size: Number(form.get("pack_size")),
          pack_unit: String(form.get("pack_unit")),
          price: Number(form.get("price")),
          seller_name: String(form.get("seller_name")),
          lat: String(form.get("lat") ?? "").trim() ? Number(form.get("lat")) : null,
          lng: String(form.get("lng") ?? "").trim() ? Number(form.get("lng")) : null,
        }),
      });
      setNotice("Price published.");
      formElement.reset();
      setTab("Search");
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function compareBasket(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const items = basketText.split(/\r?\n/).map((line) => line.trim()).filter(Boolean).map((line) => {
      const [item_name, quantity] = line.split("|").map((value) => value.trim());
      return { item_name, quantity: Number(quantity) };
    });
    if (!items.length || items.some((item) => !item.item_name || !Number.isFinite(item.quantity) || item.quantity <= 0)) {
      setError("Basket lines must use: item name | quantity.");
      return;
    }
    setBusy("basket");
    setError("");
    try {
      const result = await apiRequest<BasketResult>("/prices/basket/compare", {
        method: "POST",
        body: JSON.stringify({ items }),
      });
      setBasketResult(result);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="price-workspace">
      <div className="heading-row"><div><p className="eyebrow">Fair price comparison · 96</p><h1 className="page-heading serif">Compare the real unit price.</h1><p className="subheading">Normalised prices, stale warnings, and a cheapest-basket comparison.</p></div></div>
      {error && <div className="notice-panel" role="alert"><p className="notice-text">{error}</p></div>}
      {notice && <div className="notice-panel" role="status"><p className="notice-text">{notice}</p></div>}
      <div className="tab-list" role="tablist" aria-label="Fair price sections">
        {(["Search", "Publish", "Basket"] as const).map((item) => <button key={item} role="tab" aria-selected={tab === item} className={tab === item ? "active" : ""} onClick={() => setTab(item)}>{item}</button>)}
      </div>
      {tab === "Search" && (
        <section>
          <div className="filter-row">
            <label><span className="field-label">Search item</span><input className="field-input" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Rice, atta, oil…" /></label>
            <label><span className="field-label">Sort</span><select className="field-select" value={sort} onChange={(event) => setSort(event.target.value)}><option value="unit_price">Lowest unit price</option><option value="latest">Latest</option></select></label>
            <label><span className="field-label">Latitude</span><input className="field-input" value={latitude} onChange={(event) => setLatitude(event.target.value)} inputMode="decimal" /></label>
            <label><span className="field-label">Longitude</span><input className="field-input" value={longitude} onChange={(event) => setLongitude(event.target.value)} inputMode="decimal" /></label>
            <label><span className="field-label">Radius (km)</span><input className="field-input" type="number" min="0.1" max="500" value={radius} onChange={(event) => setRadius(event.target.value)} /></label>
          </div>
          {loading && <p role="status">Loading prices…</p>}
          {!loading && prices.length === 0 && <div className="empty-state"><strong>No prices found.</strong>Try another item or clear filters.</div>}
          <div className="listing-grid">{prices.map((price) => (
            <article className="listing-card" key={price.id}><div className="listing-body"><div className="inline-row" style={{ justifyContent: "space-between" }}><h2 className="notice-title">{price.item}</h2>{price.is_verified && <span className="badge">Verified</span>}</div><p className="eyebrow">{price.seller}{price.distance_km != null ? ` · ${price.distance_km.toFixed(1)} km` : ""}</p><p className="notice-text">{price.pack_size} {price.pack_unit} · ₹{price.price.toLocaleString("en-IN")}</p><p className="notice-title">₹{price.unit_price.toLocaleString("en-IN")} / base unit</p>{price.stale && <span className="badge">Stale price</span>}<p className="notice-text">{price.source} · observed {new Date(price.observed_at).toLocaleDateString("en-IN")}</p></div></article>
          ))}</div>
        </section>
      )}
      {tab === "Publish" && (
        <section>
          {!signedIn && <div className="empty-state"><strong>Sign in to publish a price.</strong><button className="primary-button" type="button" onClick={onSignIn}>Sign in</button></div>}
          {signedIn && <form onSubmit={publishPrice}><div className="listing-grid"><label className="field-group"><span className="field-label">Item</span><input className="field-input" name="item_name" required /></label><label className="field-group"><span className="field-label">Seller</span><input className="field-input" name="seller_name" required /></label><label className="field-group"><span className="field-label">Pack size</span><input className="field-input" name="pack_size" type="number" min="0.01" step="any" required /></label><label className="field-group"><span className="field-label">Pack unit</span><select className="field-select" name="pack_unit"><option value="kg">kg</option><option value="g">g</option><option value="l">L</option><option value="ml">ml</option><option value="piece">piece</option></select></label><label className="field-group"><span className="field-label">Pack price (₹)</span><input className="field-input" name="price" type="number" min="0.01" step="0.01" required /></label><label className="field-group"><span className="field-label">Latitude</span><input className="field-input" name="lat" inputMode="decimal" /></label><label className="field-group"><span className="field-label">Longitude</span><input className="field-input" name="lng" inputMode="decimal" /></label></div><button className="primary-button" type="submit" disabled={busy === "publish"}>{busy === "publish" ? "Publishing…" : "Publish price"}</button></form>}
        </section>
      )}
      {tab === "Basket" && (
        <section>
          <form onSubmit={compareBasket}><div className="field-group"><label className="field-label" htmlFor="basket-lines">Basket items (one per line: item | quantity)</label><textarea id="basket-lines" className="field-textarea" value={basketText} onChange={(event) => setBasketText(event.target.value)} placeholder={"Atta | 5\nRice | 10"} required /></div><button className="primary-button" type="submit" disabled={busy === "basket"}>{busy === "basket" ? "Comparing…" : "Compare basket"}</button></form>
          {basketResult && <div style={{ marginTop: 24 }}><div className="metric-grid"><div className="metric"><div className="metric-value">₹{basketResult.split_shop_total.toLocaleString("en-IN")}</div><div className="metric-label">Cheapest split-shop total</div></div><div className="metric"><div className="metric-value">₹{basketResult.single_shop.total.toLocaleString("en-IN")}</div><div className="metric-label">One-shop total ({basketResult.single_shop.seller})</div></div><div className="metric"><div className="metric-value">₹{basketResult.saving_by_split.toLocaleString("en-IN")}</div><div className="metric-label">Split-shop saving</div></div></div><div className="plain-list">{basketResult.cheapest.map((item) => <div className="plain-row" key={item.item}><div><div className="item-name">{item.item}</div><div className="item-detail">{item.quantity} · {item.seller} · ₹{item.unit_price}/base unit</div></div><strong>₹{item.line_total.toLocaleString("en-IN")}</strong></div>)}</div></div>}
        </section>
      )}
    </div>
  );
}
