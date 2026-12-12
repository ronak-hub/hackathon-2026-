"use client";

import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { apiEnabled, apiRequest } from "../lib/api";
import { getSavedCoordinates } from "../lib/location";

type MarketplaceWorkspaceProps = {
  signedIn: boolean;
  role: string;
  onSignIn: () => void;
};

type Listing = {
  id: string;
  title: string;
  category: string;
  description: string;
  quantity: number;
  total_quantity?: number;
  unit: string;
  price_type: "free" | "fixed" | "negotiable";
  price_per_unit: number | null;
  available_until: string | null;
  status: string;
  hazardous?: boolean;
  lat?: number | null;
  lng?: number | null;
  supplier_verified?: boolean | null;
  recurrence?: "none" | "daily" | "weekly" | "monthly";
  next_publish_at?: string | null;
  distance_km?: number | null;
  score?: number;
  reasons?: string[];
};

type PickupRequest = {
  id: string;
  listing_id: string;
  quantity: number;
  status: string;
  pickup_slot: string | null;
  pickup_code: string | null;
  supplier_confirmed: boolean;
  buyer_confirmed: boolean;
};

type Message = {
  id: string;
  sender_id: string;
  body: string;
  created_at: string;
};

type Impact = {
  completed_pickups: number;
  kg_diverted_estimate: number;
  co2e_avoided_estimate: number;
  value_recovered_estimate: number;
};

type OrgWorkspace = {
  profile: {
    org_name: string;
    org_type: string;
    lat: number | null;
    lng: number | null;
    pickup_radius_km: number;
    is_verified: boolean;
  } | null;
  preferences: {
    categories: string[];
    min_quantity: number;
    max_quantity: number | null;
    vehicle_capacity_kg: number | null;
    pickup_days: string[];
  } | null;
};

type Tab = "Browse" | "My listings" | "Organisation" | "Requests" | "Impact";

const categories = [
  "Food surplus",
  "Food scraps",
  "Packaging",
  "Textile",
  "Wood/Metal/Construction",
  "Used oil / liquids",
  "Paper/Cardboard",
  "Other",
];
const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

function messageFrom(error: unknown) {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

function formatPrice(listing: Listing) {
  if (listing.price_type === "free") return "Free";
  if (listing.price_type === "negotiable") return "Negotiable";
  return `₹${listing.price_per_unit ?? 0} / ${listing.unit}`;
}

function formatDate(value: string | null) {
  if (!value) return "No end time set";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("en-IN");
}

function StateMessage({ children, error = false }: { children: string; error?: boolean }) {
  return (
    <p role={error ? "alert" : "status"} style={{ color: error ? "#a33b2d" : undefined }}>
      {children}
    </p>
  );
}

export function MarketplaceWorkspace({ signedIn, role, onSignIn }: MarketplaceWorkspaceProps) {
  const [tab, setTab] = useState<Tab>("Browse");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [paymentFilter, setPaymentFilter] = useState("all");
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [minimumListingQuantity, setMinimumListingQuantity] = useState("");
  const [maximumListingQuantity, setMaximumListingQuantity] = useState("");
  const [latitude, setLatitude] = useState(() => {
    const coordinates = getSavedCoordinates();
    return coordinates ? String(coordinates.lat) : "";
  });
  const [longitude, setLongitude] = useState(() => {
    const coordinates = getSavedCoordinates();
    return coordinates ? String(coordinates.lng) : "";
  });
  const [radius, setRadius] = useState("");
  const [listings, setListings] = useState<Listing[]>([]);
  const [mine, setMine] = useState<Listing[]>([]);
  const [matches, setMatches] = useState<Listing[]>([]);
  const [requests, setRequests] = useState<PickupRequest[]>([]);
  const [impact, setImpact] = useState<Impact | null>(null);
  const [browseLoading, setBrowseLoading] = useState(true);
  const [mineLoading, setMineLoading] = useState(false);
  const [requestsLoading, setRequestsLoading] = useState(false);
  const [matchesLoading, setMatchesLoading] = useState(false);
  const [impactLoading, setImpactLoading] = useState(false);
  const [orgLoading, setOrgLoading] = useState(false);
  const [browseError, setBrowseError] = useState("");
  const [mineError, setMineError] = useState("");
  const [requestsError, setRequestsError] = useState("");
  const [matchesError, setMatchesError] = useState("");
  const [impactError, setImpactError] = useState("");
  const [orgLoadError, setOrgLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [busy, setBusy] = useState("");
  const [requestingListing, setRequestingListing] = useState("");
  const [openThread, setOpenThread] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [messagesRequestId, setMessagesRequestId] = useState("");
  const [currentUserId, setCurrentUserId] = useState("");
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [messageError, setMessageError] = useState("");

  const [orgName, setOrgName] = useState("");
  const [orgType, setOrgType] = useState("NGO");
  const [orgLatitude, setOrgLatitude] = useState("");
  const [orgLongitude, setOrgLongitude] = useState("");
  const [orgRadius, setOrgRadius] = useState("10");
  const [preferenceCategories, setPreferenceCategories] = useState<string[]>([]);
  const [minQuantity, setMinQuantity] = useState("0");
  const [maxQuantity, setMaxQuantity] = useState("");
  const [vehicleCapacity, setVehicleCapacity] = useState("");
  const [pickupDays, setPickupDays] = useState<string[]>([]);

  const isSupplier = role === "shop_owner" || role === "vendor";
  const isBuyer = role === "customer" || role === "org_buyer";
  const visibleListings = useMemo(
    () => listings.filter((listing) => {
      const priceMatches = paymentFilter === "all" || listing.price_type === paymentFilter;
      const minimumMatches = !minimumListingQuantity || listing.quantity >= Number(minimumListingQuantity);
      const maximumMatches = !maximumListingQuantity || listing.quantity <= Number(maximumListingQuantity);
      return priceMatches && minimumMatches && maximumMatches;
    }),
    [listings, maximumListingQuantity, minimumListingQuantity, paymentFilter],
  );
  const listingById = useMemo(() => {
    const lookup = new Map<string, Listing>();
    [...listings, ...mine, ...matches].forEach((listing) => lookup.set(listing.id, listing));
    return lookup;
  }, [listings, matches, mine]);

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      const params = new URLSearchParams({ page: "1", page_size: "50" });
      if (search.trim()) params.set("q", search.trim());
      if (category) params.set("category", category);
      if (verifiedOnly) params.set("verified_only", "true");
      if (latitude.trim() || longitude.trim() || radius.trim()) {
        if (!latitude.trim() || !longitude.trim()) {
          setBrowseError("Enter both latitude and longitude to use a radius filter.");
          setBrowseLoading(false);
          setListings([]);
          return;
        }
        params.set("lat", latitude);
        params.set("lng", longitude);
        if (radius.trim()) params.set("radius_km", radius);
      }
      if (!apiEnabled()) {
        setBrowseError("Marketplace API is not configured. Set NEXT_PUBLIC_API_URL to browse live listings.");
        setBrowseLoading(false);
        return;
      }
      setBrowseLoading(true);
      setBrowseError("");
      void apiRequest<{ items: Listing[] }>(`/waste/listings?${params.toString()}`)
        .then((result) => {
          if (active) setListings(result.items);
        })
        .catch((error: unknown) => {
          if (active) setBrowseError(messageFrom(error));
        })
        .finally(() => {
          if (active) setBrowseLoading(false);
        });
    }, 250);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [category, latitude, longitude, radius, refreshKey, search, verifiedOnly]);

  useEffect(() => {
    if (!signedIn) {
      return;
    }

    let active = true;
    void Promise.resolve().then(() => {
      if (!active) return;
      setMineLoading(true);
      setRequestsLoading(true);
      setImpactLoading(true);
      setMineError("");
      setRequestsError("");
      setImpactError("");
    });

    void apiRequest<{ id: string }>("/me")
      .then((result) => {
        if (active) setCurrentUserId(result.id);
      })
      .catch(() => {
        if (active) setCurrentUserId("");
      });

    void apiRequest<{ items: Listing[] }>("/waste/listings/mine")
      .then((result) => {
        if (active) setMine(result.items);
      })
      .catch((error: unknown) => {
        if (active) setMineError(messageFrom(error));
      })
      .finally(() => {
        if (active) setMineLoading(false);
      });

    void apiRequest<{ items: PickupRequest[] }>("/waste/requests")
      .then((result) => {
        if (active) setRequests(result.items);
      })
      .catch((error: unknown) => {
        if (active) setRequestsError(messageFrom(error));
      })
      .finally(() => {
        if (active) setRequestsLoading(false);
      });

    void apiRequest<Impact>("/waste/impact/me")
      .then((result) => {
        if (active) setImpact(result);
      })
      .catch((error: unknown) => {
        if (active) setImpactError(messageFrom(error));
      })
      .finally(() => {
        if (active) setImpactLoading(false);
      });

    return () => {
      active = false;
    };
  }, [refreshKey, role, signedIn]);

  useEffect(() => {
    if (!signedIn || role !== "org_buyer") {
      return;
    }
    let active = true;
    void Promise.resolve().then(() => {
      if (!active) return;
      setMatchesLoading(true);
      setMatchesError("");
    });
    void apiRequest<{ items: Listing[] }>("/waste/matches/me")
      .then((result) => {
        if (active) setMatches(result.items);
      })
      .catch((error: unknown) => {
        if (active) setMatchesError(messageFrom(error));
      })
      .finally(() => {
        if (active) setMatchesLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refreshKey, role, signedIn]);

  useEffect(() => {
    if (!signedIn || role !== "org_buyer") {
      return;
    }

    let active = true;
    void Promise.resolve().then(() => {
      if (!active) return;
      setOrgLoading(true);
      setOrgLoadError("");
    });
    void apiRequest<OrgWorkspace>("/waste/org/me")
      .then((workspace) => {
        if (!active) return;
        setOrgName(workspace.profile?.org_name ?? "");
        setOrgType(workspace.profile?.org_type ?? "NGO");
        setOrgLatitude(workspace.profile?.lat == null ? "" : String(workspace.profile.lat));
        setOrgLongitude(workspace.profile?.lng == null ? "" : String(workspace.profile.lng));
        setOrgRadius(String(workspace.profile?.pickup_radius_km ?? 10));
        setPreferenceCategories(workspace.preferences?.categories ?? []);
        setMinQuantity(String(workspace.preferences?.min_quantity ?? 0));
        setMaxQuantity(workspace.preferences?.max_quantity == null ? "" : String(workspace.preferences.max_quantity));
        setVehicleCapacity(workspace.preferences?.vehicle_capacity_kg == null ? "" : String(workspace.preferences.vehicle_capacity_kg));
        setPickupDays(workspace.preferences?.pickup_days ?? []);
      })
      .catch((error: unknown) => {
        if (active) setOrgLoadError(messageFrom(error));
      })
      .finally(() => {
        if (active) setOrgLoading(false);
      });

    return () => {
      active = false;
    };
  }, [refreshKey, role, signedIn]);

  useEffect(() => {
    if (!openThread || !signedIn) {
      return;
    }
    let active = true;
    void Promise.resolve().then(() => {
      if (!active) return;
      setMessagesLoading(true);
      setMessageError("");
    });
    void apiRequest<{ items: Message[] }>(`/waste/requests/${openThread}/messages`)
      .then((result) => {
        if (active) {
          setMessages(result.items);
          setMessagesRequestId(openThread);
        }
      })
      .catch((error: unknown) => {
        if (active) setMessageError(messageFrom(error));
      })
      .finally(() => {
        if (active) setMessagesLoading(false);
      });
    return () => {
      active = false;
    };
  }, [openThread, refreshKey, signedIn]);

  function refresh() {
    setRefreshKey((current) => current + 1);
  }

  function requireSignIn() {
    setActionError("");
    onSignIn();
  }

  async function createListing(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    if (!signedIn) return requireSignIn();
    if (!isSupplier) {
      setActionError("Only a shop owner or vendor can publish a listing.");
      return;
    }
    setBusy("create-listing");
    setActionError("");
    setNotice("");
    const form = new FormData(formElement);
    const availableUntil = String(form.get("available_until") ?? "");
    const nextPublishAt = String(form.get("next_publish_at") ?? "");
    const priceType = String(form.get("price_type")) as Listing["price_type"];
    try {
      await apiRequest<Listing>("/waste/listings", {
        method: "POST",
        body: JSON.stringify({
          title: String(form.get("title")),
          category: String(form.get("category")),
          description: String(form.get("description") ?? ""),
          quantity: Number(form.get("quantity")),
          unit: String(form.get("unit")),
          price_type: priceType,
          price_per_unit: priceType === "fixed" ? Number(form.get("price_per_unit")) : null,
          available_until: availableUntil ? new Date(availableUntil).toISOString() : null,
          lat: String(form.get("lat") ?? "").trim() ? Number(form.get("lat")) : null,
          lng: String(form.get("lng") ?? "").trim() ? Number(form.get("lng")) : null,
          recurrence: String(form.get("recurrence") ?? "none"),
          next_publish_at: nextPublishAt ? new Date(nextPublishAt).toISOString() : null,
        }),
      });
      setNotice("Listing published.");
      formElement.reset();
      refresh();
    } catch (error) {
      setActionError(messageFrom(error));
    } finally {
      setBusy("");
    }
  }

  async function requestPickup(event: FormEvent<HTMLFormElement>, listing: Listing) {
    event.preventDefault();
    const formElement = event.currentTarget;
    if (!signedIn) return requireSignIn();
    if (!isBuyer) {
      setActionError("This account cannot request marketplace pickups.");
      return;
    }
    setBusy(`request-${listing.id}`);
    setActionError("");
    setNotice("");
    const form = new FormData(formElement);
    try {
      await apiRequest(`/waste/listings/${listing.id}/requests`, {
        method: "POST",
        body: JSON.stringify({
          quantity: Number(form.get("quantity")),
          message: String(form.get("message") ?? ""),
        }),
      });
      setRequestingListing("");
      setNotice("Pickup request sent.");
      refresh();
    } catch (error) {
      setActionError(messageFrom(error));
    } finally {
      setBusy("");
    }
  }

  async function updateRequest(request: PickupRequest, status: string, extra?: { pickup_slot?: string; pickup_code?: string }) {
    if (!signedIn) return requireSignIn();
    setBusy(`request-action-${request.id}`);
    setActionError("");
    setNotice("");
    try {
      await apiRequest(`/waste/requests/${request.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          status,
          ...(extra?.pickup_slot ? { pickup_slot: new Date(extra.pickup_slot).toISOString() } : {}),
          ...(extra?.pickup_code ? { pickup_code: extra.pickup_code } : {}),
        }),
      });
      setNotice(status === "picked_up" ? "Pickup confirmation saved." : `Request updated: ${status.replaceAll("_", " ")}.`);
      refresh();
    } catch (error) {
      setActionError(messageFrom(error));
    } finally {
      setBusy("");
    }
  }

  async function changeListingStatus(listing: Listing, status: string) {
    if (!signedIn) return requireSignIn();
    setBusy(`listing-${listing.id}`);
    setActionError("");
    setNotice("");
    try {
      await apiRequest(`/waste/listings/${listing.id}?status=${encodeURIComponent(status)}`, { method: "PATCH" });
      setNotice(`Listing set to ${status}.`);
      refresh();
    } catch (error) {
      setActionError(messageFrom(error));
    } finally {
      setBusy("");
    }
  }

  async function repeatListing(listing: Listing) {
    if (!signedIn) return requireSignIn();
    setBusy(`listing-${listing.id}`);
    setActionError("");
    setNotice("");
    try {
      await apiRequest(`/waste/listings/${listing.id}/repeat`, { method: "POST" });
      setNotice("Next recurring listing created as a draft.");
      refresh();
    } catch (error) {
      setActionError(messageFrom(error));
    } finally {
      setBusy("");
    }
  }

  async function saveOrgProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return requireSignIn();
    if (role !== "org_buyer") {
      setActionError("Only reuse organisations can manage an organisation profile.");
      return;
    }
    setBusy("org-profile");
    setActionError("");
    setNotice("");
    try {
      await apiRequest("/waste/org/profile", {
        method: "PUT",
        body: JSON.stringify({
          org_name: orgName,
          org_type: orgType,
          lat: orgLatitude.trim() ? Number(orgLatitude) : null,
          lng: orgLongitude.trim() ? Number(orgLongitude) : null,
          pickup_radius_km: Number(orgRadius),
        }),
      });
      setNotice("Organisation profile saved.");
      refresh();
    } catch (error) {
      setActionError(messageFrom(error));
    } finally {
      setBusy("");
    }
  }

  async function savePreferences(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return requireSignIn();
    if (role !== "org_buyer") {
      setActionError("Only reuse organisations can manage material preferences.");
      return;
    }
    setBusy("org-preferences");
    setActionError("");
    setNotice("");
    try {
      await apiRequest("/waste/org/preferences", {
        method: "PUT",
        body: JSON.stringify({
          categories: preferenceCategories,
          min_quantity: Number(minQuantity),
          max_quantity: maxQuantity.trim() ? Number(maxQuantity) : null,
          vehicle_capacity_kg: vehicleCapacity.trim() ? Number(vehicleCapacity) : null,
          pickup_days: pickupDays,
        }),
      });
      setNotice("Material preferences saved.");
      refresh();
    } catch (error) {
      setActionError(messageFrom(error));
    } finally {
      setBusy("");
    }
  }

  async function sendMessage(event: FormEvent<HTMLFormElement>, requestId: string) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const body = String(form.get("body") ?? "").trim();
    if (!body) return;
    setBusy(`message-${requestId}`);
    setMessageError("");
    try {
      await apiRequest(`/waste/requests/${requestId}/messages`, {
        method: "POST",
        body: JSON.stringify({ body }),
      });
      formElement.reset();
      const result = await apiRequest<{ items: Message[] }>(`/waste/requests/${requestId}/messages`);
      setMessages(result.items);
      setMessagesRequestId(requestId);
    } catch (error) {
      setMessageError(messageFrom(error));
    } finally {
      setBusy("");
    }
  }

  async function rateRequest(event: FormEvent<HTMLFormElement>, requestId: string) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy(`rating-${requestId}`);
    setActionError("");
    setNotice("");
    try {
      await apiRequest(`/waste/requests/${requestId}/rating`, {
        method: "POST",
        body: JSON.stringify({
          stars: Number(form.get("stars")),
          tags: String(form.get("tags") ?? "").split(",").map((tag) => tag.trim()).filter(Boolean).slice(0, 5),
          comment: String(form.get("comment") ?? ""),
        }),
      });
      setNotice("Thank you — your rating was saved.");
      formElement.reset();
    } catch (error) {
      setActionError(messageFrom(error));
    } finally {
      setBusy("");
    }
  }

  function toggleValue(values: string[], value: string, setter: (next: string[]) => void) {
    setter(values.includes(value) ? values.filter((item) => item !== value) : [...values, value]);
  }

  function renderListing(listing: Listing, matched = false) {
    const showRequestForm = requestingListing === listing.id;
    return (
      <article className="listing-card" key={`${matched ? "match-" : ""}${listing.id}`}>
        <div className={`listing-visual ${listing.category === "Packaging" ? "yellow" : listing.category.includes("Food") ? "orange" : ""}`}>
          <span className="badge">{listing.status.replaceAll("_", " ")}</span>
          <span className="listing-emoji" aria-hidden="true">♻️</span>
        </div>
        <div className="listing-body">
          <p className="eyebrow">{listing.category}{matched && listing.score !== undefined ? ` · ${listing.score}% match` : ""}</p>
          <h3 className="notice-title">{listing.title}</h3>
          <p className="notice-text">{listing.description || "No description provided."}</p>
          <p className="notice-text">
            {listing.quantity} {listing.unit} available · {formatPrice(listing)}
            {listing.distance_km != null ? ` · ${listing.distance_km.toFixed(1)} km away` : ""}
          </p>
          <p className="notice-text">Available until: {formatDate(listing.available_until)}</p>
          {listing.supplier_verified && <span className="badge">Verified supplier</span>}
          {listing.lat != null && listing.lng != null && (
            <a
              className="text-action"
              href={`https://www.openstreetmap.org/?mlat=${listing.lat}&mlon=${listing.lng}#map=16/${listing.lat}/${listing.lng}`}
              target="_blank"
              rel="noreferrer"
              style={{ display: "inline-block", marginTop: 10 }}
            >
              Open listing location ↗
            </a>
          )}
          {listing.hazardous && <span className="badge">Regulated material</span>}
          {matched && listing.reasons?.length ? (
            <p className="notice-text">Match reasons: {listing.reasons.join(" · ")}</p>
          ) : null}
          {isBuyer && (
            <div style={{ marginTop: 14 }}>
              {!signedIn ? (
                <button className="quiet-button" type="button" onClick={requireSignIn}>Sign in to request</button>
              ) : (
                <button
                  className="quiet-button"
                  type="button"
                  onClick={() => setRequestingListing(showRequestForm ? "" : listing.id)}
                  disabled={listing.quantity <= 0}
                >
                  {showRequestForm ? "Close request" : "Request pickup"}
                </button>
              )}
              {showRequestForm && (
                <form onSubmit={(event) => void requestPickup(event, listing)} style={{ marginTop: 14 }}>
                  <label className="field-group">
                    <span className="field-label">Quantity ({listing.unit})</span>
                    <input className="field-input" type="number" name="quantity" min="0.01" max={listing.quantity} step="any" required />
                  </label>
                  <label className="field-group">
                    <span className="field-label">Message to supplier</span>
                    <textarea className="field-textarea" name="message" maxLength={500} placeholder="Share your intended use or ask a question." />
                  </label>
                  <p className="notice-text">Pickup time is arranged after the supplier accepts.</p>
                  <button className="primary-button" type="submit" disabled={busy === `request-${listing.id}`}>
                    {busy === `request-${listing.id}` ? "Sending…" : "Send request"}
                  </button>
                </form>
              )}
            </div>
          )}
        </div>
      </article>
    );
  }

  function renderRequest(request: PickupRequest) {
    const listing = listingById.get(request.listing_id);
    const buyerCanWithdraw = ["pending", "accepted", "pickup_scheduled", "mock_paid"].includes(request.status) && !isSupplier;
    const canAccept = isSupplier && request.status === "pending";
    const canMockPay = !isSupplier && request.status === "accepted" && listing?.price_type === "fixed";
    const canSchedule = ["accepted", "mock_paid"].includes(request.status);
    const canConfirm = request.status === "pickup_scheduled" || request.status === "picked_up";
    const threadOpen = openThread === request.id;
    const busyAction = busy === `request-action-${request.id}`;
    return (
      <article className="listing-card" key={request.id}>
        <div className="listing-body">
          <div className="inline-row" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
            <h3 className="notice-title">{listing?.title ?? `Marketplace request ${request.id.slice(0, 8)}`}</h3>
            <span className="badge">{request.status.replaceAll("_", " ")}</span>
          </div>
          <p className="notice-text">
            {request.quantity} {listing?.unit ?? "units"} · Requested {listing ? `for ${listing.category}` : ""}
            {request.pickup_slot ? ` · Pickup ${formatDate(request.pickup_slot)}` : ""}
          </p>
          {request.pickup_code && (
            <p className="notice-text"><strong>Pickup code: {request.pickup_code}</strong> — share it at handover; each side confirms separately.</p>
          )}
          {canAccept && (
            <div className="inline-row" style={{ flexWrap: "wrap", marginTop: 12 }}>
              <button className="primary-button" type="button" disabled={busyAction} onClick={() => void updateRequest(request, "accepted")}>Accept</button>
              <button className="quiet-button" type="button" disabled={busyAction} onClick={() => void updateRequest(request, "rejected")}>Reject</button>
            </div>
          )}
          {canMockPay && (
            <button className="primary-button" type="button" style={{ marginTop: 12 }} disabled={busyAction} onClick={() => void updateRequest(request, "mock_paid")}>
              Mark mock payment complete
            </button>
          )}
          {canSchedule && (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                const pickupSlot = String(form.get("pickup_slot") ?? "");
                if (pickupSlot) void updateRequest(request, "pickup_scheduled", { pickup_slot: pickupSlot });
              }}
              style={{ marginTop: 14 }}
            >
              <label className="field-group">
                <span className="field-label">Schedule pickup</span>
                <input className="field-input" type="datetime-local" name="pickup_slot" required />
              </label>
              <button className="quiet-button" type="submit" disabled={busyAction}>Save pickup time</button>
            </form>
          )}
          {canConfirm && (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                void updateRequest(request, "picked_up", { pickup_code: String(form.get("pickup_code") ?? "") });
              }}
              style={{ marginTop: 14 }}
            >
              <p className="notice-text">
                Confirmed by supplier: {request.supplier_confirmed ? "yes" : "no"} · buyer: {request.buyer_confirmed ? "yes" : "no"}
              </p>
              <label className="field-group">
                <span className="field-label">Enter the 4-digit code from the buyer</span>
                <input className="field-input" name="pickup_code" inputMode="numeric" pattern="[0-9]{4}" maxLength={4} required />
              </label>
              <button className="quiet-button" type="submit" disabled={busyAction}>Confirm handover</button>
            </form>
          )}
          {buyerCanWithdraw && (
            <button className="quiet-button" type="button" style={{ marginTop: 12 }} disabled={busyAction} onClick={() => void updateRequest(request, "withdrawn")}>
              Withdraw request
            </button>
          )}
          <div style={{ marginTop: 12 }}>
            <button className="text-action" type="button" onClick={() => setOpenThread(threadOpen ? "" : request.id)}>
              {threadOpen ? "Close messages" : "Open request messages"}
            </button>
          </div>
          {threadOpen && (
            <div style={{ marginTop: 12 }}>
              {messagesLoading ? <StateMessage>Loading messages…</StateMessage> : null}
              {messageError ? <StateMessage error>{messageError}</StateMessage> : null}
              {!messagesLoading && !messageError && messagesRequestId === request.id && messages.length === 0 ? <StateMessage>No messages yet.</StateMessage> : null}
              {(messagesRequestId === request.id ? messages : []).map((message) => (
                <p className="notice-text" key={message.id}>
                  <strong>{message.sender_id === currentUserId ? "You" : "Participant"} · {formatDate(message.created_at)}:</strong> {message.body}
                </p>
              ))}
              <form onSubmit={(event) => void sendMessage(event, request.id)} style={{ marginTop: 12 }}>
                <label className="field-group">
                  <span className="field-label">Send a message</span>
                  <textarea className="field-textarea" name="body" maxLength={2000} required />
                </label>
                <button className="quiet-button" type="submit" disabled={busy === `message-${request.id}`}>Send message</button>
              </form>
            </div>
          )}
          {request.status === "completed" && (
            <form onSubmit={(event) => void rateRequest(event, request.id)} style={{ marginTop: 16 }}>
              <p className="notice-title">Rate this completed pickup</p>
              <label className="field-group">
                <span className="field-label">Rating</span>
                <select className="field-select" name="stars" defaultValue="5">
                  {[5, 4, 3, 2, 1].map((stars) => <option key={stars} value={stars}>{stars} star{stars === 1 ? "" : "s"}</option>)}
                </select>
              </label>
              <label className="field-group">
                <span className="field-label">Tags (comma-separated, optional)</span>
                <input className="field-input" name="tags" placeholder="On time, quantity accurate, polite" />
              </label>
              <label className="field-group">
                <span className="field-label">Comment (optional)</span>
                <textarea className="field-textarea" name="comment" maxLength={1000} />
              </label>
              <button className="quiet-button" type="submit" disabled={busy === `rating-${request.id}`}>Submit rating</button>
            </form>
          )}
        </div>
      </article>
    );
  }

  const tabs: Tab[] = ["Browse", "My listings", "Organisation", "Requests", "Impact"];

  return (
    <div className="marketplace-workspace">
      <div className="heading-row">
        <div>
          <p className="eyebrow">Module 97 · Waste-to-Value</p>
          <h1 className="page-heading serif">Marketplace workspace</h1>
          <p className="subheading">Find useful surplus, coordinate pickups and track verified completion.</p>
        </div>
        {!signedIn && <button className="primary-button" type="button" onClick={requireSignIn}>Sign in</button>}
      </div>

      {!apiEnabled() && (
        <div className="notice-panel">
          <p className="notice-title">Live marketplace unavailable</p>
          <p className="notice-text">This workspace requires the backend API. Configure NEXT_PUBLIC_API_URL; no demo listings or local-only changes are shown.</p>
        </div>
      )}
      {!signedIn && (
        <div className="notice-panel">
          <p className="notice-title">Browse without signing in</p>
          <p className="notice-text">Sign in to publish, request pickups, manage your organisation, message participants or see impact totals.</p>
        </div>
      )}
      {actionError && <StateMessage error>{actionError}</StateMessage>}
      {notice && <StateMessage>{notice}</StateMessage>}

      <div className="filter-row" role="tablist" aria-label="Marketplace sections">
        {tabs.map((item) => (
          <button
            className={`filter-chip ${tab === item ? "selected" : ""}`}
            type="button"
            role="tab"
            aria-selected={tab === item}
            key={item}
            onClick={() => setTab(item)}
          >
            {item}
          </button>
        ))}
      </div>

      {tab === "Browse" && (
        <section aria-label="Browse marketplace listings">
          <div className="section-head">
            <h2 className="section-title">Browse available materials</h2>
            <span className="notice-text">{visibleListings.length} results</span>
          </div>
          <label className="search-wrap">
            <span className="field-label">Search listings</span>
            <input className="search-input" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search title" />
          </label>
          <div className="filter-row">
            <label>
              <span className="field-label">Category</span>
              <select className="field-select" value={category} onChange={(event) => setCategory(event.target.value)}>
                <option value="">All categories</option>
                {categories.map((item) => <option key={item}>{item}</option>)}
              </select>
            </label>
            <label>
              <span className="field-label">Price</span>
              <select className="field-select" value={paymentFilter} onChange={(event) => setPaymentFilter(event.target.value)}>
                <option value="all">Any price</option>
                <option value="free">Free</option>
                <option value="fixed">Fixed price</option>
                <option value="negotiable">Negotiable</option>
              </select>
            </label>
            <label>
              <span className="field-label">Minimum quantity</span>
              <input className="field-input" type="number" min="0" step="any" value={minimumListingQuantity} onChange={(event) => setMinimumListingQuantity(event.target.value)} />
            </label>
            <label>
              <span className="field-label">Maximum quantity</span>
              <input className="field-input" type="number" min="0" step="any" value={maximumListingQuantity} onChange={(event) => setMaximumListingQuantity(event.target.value)} />
            </label>
            <label>
              <span className="field-label">Your latitude</span>
              <input className="field-input" inputMode="decimal" value={latitude} onChange={(event) => setLatitude(event.target.value)} placeholder="e.g. 12.97" />
            </label>
            <label>
              <span className="field-label">Your longitude</span>
              <input className="field-input" inputMode="decimal" value={longitude} onChange={(event) => setLongitude(event.target.value)} placeholder="e.g. 77.59" />
            </label>
            <label>
              <span className="field-label">Radius (km)</span>
              <input className="field-input" type="number" min="0.1" max="500" step="any" value={radius} onChange={(event) => setRadius(event.target.value)} placeholder="Any distance" />
            </label>
            <label className="filter-chip" style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
              <input type="checkbox" checked={verifiedOnly} onChange={(event) => setVerifiedOnly(event.target.checked)} />
              Verified suppliers only
            </label>
          </div>
          <p className="notice-text">Distance filtering uses coordinates supplied above. Map links open OpenStreetMap for listings with coordinates.</p>
          {browseLoading && <StateMessage>Loading listings…</StateMessage>}
          {browseError && <StateMessage error>{browseError}</StateMessage>}
          {!browseLoading && !browseError && visibleListings.length === 0 && (
            <div className="empty-state"><strong>No listings found</strong>Try another search or clear a filter.</div>
          )}
          <div className="listing-grid">{visibleListings.map((listing) => renderListing(listing))}</div>
        </section>
      )}

      {tab === "My listings" && (
        <section>
          <div className="section-head"><h2 className="section-title">Your listings</h2></div>
          {!signedIn ? <StateMessage>Sign in as a shop owner or vendor to manage listings.</StateMessage> : null}
          {signedIn && !isSupplier ? <StateMessage error>Only business supplier roles can manage listings.</StateMessage> : null}
          {mineLoading && <StateMessage>Loading your listings…</StateMessage>}
          {mineError && <StateMessage error>{mineError}</StateMessage>}
          {signedIn && isSupplier && !mineLoading && !mineError && mine.length === 0 && (
            <div className="empty-state"><strong>You have no listings yet</strong>Publish a listing below to make reusable material available.</div>
          )}
          <div className="listing-grid">
            {mine.map((listing) => (
              <article className="listing-card" key={listing.id}>
                <div className="listing-body">
                  <div className="inline-row" style={{ justifyContent: "space-between" }}>
                    <h3 className="notice-title">{listing.title}</h3>
                    <span className="badge">{listing.status.replaceAll("_", " ")}</span>
                  </div>
                  <p className="notice-text">{listing.category} · {listing.quantity} {listing.unit} available · {formatPrice(listing)}</p>
                  <p className="notice-text">{listing.description || "No description provided."}</p>
                  {listing.recurrence && listing.recurrence !== "none" && (
                    <p className="notice-text">Repeats {listing.recurrence}{listing.next_publish_at ? ` · next ${formatDate(listing.next_publish_at)}` : ""}</p>
                  )}
                  {["active", "draft", "cancelled"].includes(listing.status) && (
                    <button
                      className="quiet-button"
                      type="button"
                      disabled={busy === `listing-${listing.id}`}
                      onClick={() => void changeListingStatus(listing, listing.status === "active" ? "draft" : "active")}
                    >
                      {listing.status === "active" ? "Pause listing" : "Publish listing"}
                    </button>
                  )}
                  {listing.status === "active" && (
                    <button className="text-action" type="button" disabled={busy === `listing-${listing.id}`} onClick={() => void changeListingStatus(listing, "cancelled")}>
                      Cancel listing
                    </button>
                  )}
                  {listing.recurrence && listing.recurrence !== "none" && (
                    <button className="text-action" type="button" disabled={busy === `listing-${listing.id}`} onClick={() => void repeatListing(listing)}>
                      Create next recurring draft
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>

          {signedIn && isSupplier && (
            <form onSubmit={(event) => void createListing(event)} style={{ marginTop: 28 }}>
              <div className="section-head"><h2 className="section-title">Publish a listing</h2></div>
              <p className="notice-text">Listings are published through the marketplace API. Food surplus requires an availability end time. Prohibited materials are rejected by the server.</p>
              <div className="listing-grid">
                <label className="field-group"><span className="field-label">Title</span><input className="field-input" name="title" minLength={3} maxLength={160} required /></label>
                <label className="field-group"><span className="field-label">Category</span>
                  <select className="field-select" name="category" required>{categories.map((item) => <option key={item}>{item}</option>)}</select>
                </label>
                <label className="field-group"><span className="field-label">Quantity</span><input className="field-input" name="quantity" type="number" min="0.01" step="any" required /></label>
                <label className="field-group"><span className="field-label">Unit</span><input className="field-input" name="unit" maxLength={30} placeholder="kg, pieces, litres" required /></label>
                <label className="field-group"><span className="field-label">Price type</span>
                  <select className="field-select" name="price_type"><option value="free">Free</option><option value="fixed">Fixed</option><option value="negotiable">Negotiable</option></select>
                </label>
                <label className="field-group"><span className="field-label">Price per unit (for fixed)</span><input className="field-input" name="price_per_unit" type="number" min="0" step="any" defaultValue="0" /></label>
                <label className="field-group"><span className="field-label">Available until (required for food surplus)</span><input className="field-input" name="available_until" type="datetime-local" /></label>
                <label className="field-group"><span className="field-label">Latitude (optional)</span><input className="field-input" name="lat" inputMode="decimal" /></label>
                <label className="field-group"><span className="field-label">Longitude (optional)</span><input className="field-input" name="lng" inputMode="decimal" /></label>
                <label className="field-group"><span className="field-label">Repeat schedule</span><select className="field-select" name="recurrence" defaultValue="none"><option value="none">No repeat</option><option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option></select></label>
                <label className="field-group"><span className="field-label">First repeat date</span><input className="field-input" name="next_publish_at" type="datetime-local" /></label>
              </div>
              <label className="field-group"><span className="field-label">Description</span><textarea className="field-textarea" name="description" maxLength={2000} /></label>
              <div className="notice-panel">
                <p className="notice-title">Not available in this workspace</p>
                <p className="notice-text">AI/voice drafting, photo assistance, image uploads, map pins and listing edits are not supported by the current backend routes. Recurring listings create a draft on demand.</p>
              </div>
              <button className="primary-button" type="submit" disabled={busy === "create-listing"}>{busy === "create-listing" ? "Publishing…" : "Publish listing"}</button>
            </form>
          )}
        </section>
      )}

      {tab === "Organisation" && (
        <section>
          <div className="section-head"><h2 className="section-title">Organisation profile & preferences</h2></div>
          {!signedIn ? <StateMessage>Sign in as a reuse organisation to edit your profile and preferences.</StateMessage> : null}
          {signedIn && role !== "org_buyer" ? <StateMessage error>Only reuse organisations can manage this section.</StateMessage> : null}
          {signedIn && role === "org_buyer" && orgLoading && <StateMessage>Loading your saved organisation settings…</StateMessage>}
          {signedIn && role === "org_buyer" && orgLoadError && (
            <>
              <StateMessage error>{orgLoadError}</StateMessage>
              <button className="quiet-button" type="button" onClick={() => setRefreshKey((current) => current + 1)}>Retry</button>
            </>
          )}
          {signedIn && role === "org_buyer" && !orgLoading && !orgLoadError && (
            <>
              <form onSubmit={(event) => void saveOrgProfile(event)} style={{ marginTop: 20 }}>
                <h3 className="section-title">Organisation profile</h3>
                <div className="listing-grid">
                  <label className="field-group"><span className="field-label">Organisation name</span><input className="field-input" value={orgName} onChange={(event) => setOrgName(event.target.value)} minLength={2} maxLength={160} required /></label>
                  <label className="field-group"><span className="field-label">Organisation type</span><input className="field-input" value={orgType} onChange={(event) => setOrgType(event.target.value)} minLength={2} maxLength={60} required /></label>
                  <label className="field-group"><span className="field-label">Latitude</span><input className="field-input" inputMode="decimal" value={orgLatitude} onChange={(event) => setOrgLatitude(event.target.value)} /></label>
                  <label className="field-group"><span className="field-label">Longitude</span><input className="field-input" inputMode="decimal" value={orgLongitude} onChange={(event) => setOrgLongitude(event.target.value)} /></label>
                  <label className="field-group"><span className="field-label">Pickup radius (km)</span><input className="field-input" type="number" min="0.1" max="500" step="any" value={orgRadius} onChange={(event) => setOrgRadius(event.target.value)} required /></label>
                </div>
                <button className="quiet-button" type="submit" disabled={busy === "org-profile"}>Save profile</button>
              </form>
              <form onSubmit={(event) => void savePreferences(event)} style={{ marginTop: 28 }}>
                <h3 className="section-title">Material preferences</h3>
                <p className="notice-text">A profile must be saved before preferences. Match recommendations require organisation verification.</p>
                <div className="filter-row">
                  {categories.map((item) => (
                    <label className="filter-chip" key={item} style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
                      <input type="checkbox" checked={preferenceCategories.includes(item)} onChange={() => toggleValue(preferenceCategories, item, setPreferenceCategories)} />{item}
                    </label>
                  ))}
                </div>
                <div className="listing-grid">
                  <label className="field-group"><span className="field-label">Minimum quantity</span><input className="field-input" type="number" min="0" step="any" value={minQuantity} onChange={(event) => setMinQuantity(event.target.value)} /></label>
                  <label className="field-group"><span className="field-label">Maximum quantity (optional)</span><input className="field-input" type="number" min="0.01" step="any" value={maxQuantity} onChange={(event) => setMaxQuantity(event.target.value)} /></label>
                  <label className="field-group"><span className="field-label">Vehicle capacity (kg)</span><input className="field-input" type="number" min="0.01" step="any" value={vehicleCapacity} onChange={(event) => setVehicleCapacity(event.target.value)} /></label>
                </div>
                <p className="field-label">Preferred pickup days</p>
                <div className="filter-row">
                  {weekdays.map((day) => (
                    <label className="filter-chip" key={day} style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
                      <input type="checkbox" checked={pickupDays.includes(day)} onChange={() => toggleValue(pickupDays, day, setPickupDays)} />{day}
                    </label>
                  ))}
                </div>
                <button className="quiet-button" type="submit" disabled={busy === "org-preferences"}>Save preferences</button>
              </form>
              <div className="section-head"><h3 className="section-title">Your matches</h3></div>
              {matchesLoading && <StateMessage>Loading matches…</StateMessage>}
              {matchesError && <StateMessage error>{matchesError}</StateMessage>}
              {!matchesLoading && !matchesError && matches.length === 0 && (
                <div className="empty-state"><strong>No matches available</strong>Save preferences and check that your organisation is verified.</div>
              )}
              <div className="listing-grid">{matches.map((listing) => renderListing(listing, true))}</div>
            </>
          )}
        </section>
      )}

      {tab === "Requests" && (
        <section>
          <div className="section-head"><h2 className="section-title">Request inbox & pickup lifecycle</h2></div>
          {!signedIn && <StateMessage>Sign in to view your requests and pickup inbox.</StateMessage>}
          {requestsLoading && <StateMessage>Loading requests…</StateMessage>}
          {requestsError && <StateMessage error>{requestsError}</StateMessage>}
          {signedIn && !requestsLoading && !requestsError && requests.length === 0 && (
            <div className="empty-state"><strong>No pickup requests yet</strong>Requests you make or receive will appear here.</div>
          )}
          {signedIn && requests.length > 0 && (
            <div className="listing-grid">{requests.map((request) => renderRequest(request))}</div>
          )}
          <p className="notice-text" style={{ marginTop: 18 }}>Pickup is completed only after both buyer and supplier confirm with the request code. Messages are text-only; the current API does not expose counterpart names or contact details here.</p>
        </section>
      )}

      {tab === "Impact" && (
        <section>
          <div className="section-head"><h2 className="section-title">Your impact summary</h2></div>
          {!signedIn && <StateMessage>Sign in to view completed pickup impact.</StateMessage>}
          {impactLoading && <StateMessage>Loading impact summary…</StateMessage>}
          {impactError && <StateMessage error>{impactError}</StateMessage>}
          {signedIn && impact && (
            <>
              <div className="metric-grid">
                <div className="metric"><div className="metric-value">{impact.completed_pickups}</div><div className="metric-label">Completed pickups</div></div>
                <div className="metric"><div className="metric-value">{impact.kg_diverted_estimate.toLocaleString("en-IN")}</div><div className="metric-label">kg diverted (estimate)</div></div>
                <div className="metric"><div className="metric-value">{impact.co2e_avoided_estimate.toLocaleString("en-IN")}</div><div className="metric-label">kg CO₂e avoided (estimate)</div></div>
                <div className="metric"><div className="metric-value">₹{impact.value_recovered_estimate.toLocaleString("en-IN")}</div><div className="metric-label">Value recovered (estimate)</div></div>
              </div>
              <p className="notice-text">Impact values are estimates returned by the API, not independently verified measurements. The backend currently estimates CO₂e using 1.8 kg per kg diverted.</p>
            </>
          )}
        </section>
      )}
    </div>
  );
}
