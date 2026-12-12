"use client";

import { ChangeEvent, FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { createWorker } from "tesseract.js";
import { apiEnabled, apiRequest, setApiSession, setApiToken } from "../lib/api";
import { BankingGuide } from "./banking-guide";
import { CashflowWorkspace } from "./cashflow-workspace";
import { GroupBuyingWorkspace } from "./group-buying-workspace";
import { InvoiceManager } from "./invoice-manager";
import { JobWorkspace } from "./job-workspace";
import { MarketplaceWorkspace } from "./marketplace-workspace";
import { PriceWorkspace } from "./price-workspace";
import { ScamShield } from "./scam-shield";
import { TourismWorkspace } from "./tourism-workspace";
import { VendorWorkspace } from "./vendor-workspace";
import { getSavedCoordinates } from "../lib/location";

type Section = "Overview" | "Stock & expiry" | "Waste marketplace" | "Money" | "Invoices" | "Safety" | "Discover" | "Fair prices" | "Group buying" | "Jobs & skills" | "Banking guide" | "Local trips";
type Listing = { id: string | number; title: string; category: string; quantity: string; distance: string; price: string; supplier: string; symbol: string; tint: string; status: string };
type StockBatch = { id: string; quantity: number; expiry_date: string | null; storage_type?: string; opened_on?: string | null; opened_shelf_life_days?: number | null };
type Product = { id: string | number; name: string; detail: string; quantity: number; unit: string; expiry: string; symbol: string; batches?: StockBatch[]; isFood?: boolean; reorderLevel?: number; barcode?: string | null; mrp?: number | null; costPrice?: number | null; sellingPrice?: number | null };
type ApiListing = { id: string; title: string; category: string; quantity: number; unit: string; price_type: string; price_per_unit: number | null; status: string };
type ApiProduct = { id: string; name: string; category: string; quantity: number; unit: string; is_food: boolean; reorder_level: number; barcode: string | null; mrp: number | null; cost_price: number | null; selling_price: number | null; batches: StockBatch[] };
type ExpiryRow = { product_id: string; product: string; batch_id: string; quantity: number; unit: string; days_to_expiry: number | null; priority: "red" | "orange" | "yellow" | "green"; suggestion: string; storage_type?: string; opened_on?: string | null; effective_expiry?: string | null };
type WasteReport = { month: string; log_count: number; value_lost: number; quantity_by_unit: Record<string, number>; top_items: { product: string; unit: string; quantity: number; value_lost: number }[] };
type InventoryReport = { product_count: number; units_available: number; stock_value: number; potential_sales_value: number; estimated_profit_30_days: number; low_stock: number; expiring_soon: number; fast_movers: { product_id: string; product: string; sold_30_days: number }[]; slow_movers: { product_id: string; product: string; quantity: number }[] };
type BillScanItem = { name: string; quantity: number; unit: string; cost_price: number };
type ApiNotification = { id: string; type: string; title: string; body: string; data: Record<string, string | number>; read_at: string | null; created_at: string };

function fromApiListing(item: ApiListing): Listing {
  const symbol = item.category === "Food scraps" ? "🥬" : item.category === "Packaging" ? "🫙" : item.category === "Textile" ? "🧵" : "🥖";
  const price = item.price_type === "free" ? "Free" : item.price_type === "fixed" ? `₹${item.price_per_unit ?? 0} / ${item.unit}` : "Negotiable";
  return { id: item.id, title: item.title, category: item.category, quantity: `${item.quantity} ${item.unit}`, distance: "Nearby", price, supplier: "Local supplier", symbol, tint: item.category === "Packaging" ? "yellow" : "orange", status: item.status === "active" ? "Available now" : item.status };
}

function fromApiProduct(item: ApiProduct): Product {
  const firstExpiry = item.batches
    .map((batch) => batch.expiry_date)
    .filter((expiry): expiry is string => Boolean(expiry))
    .sort((left, right) => new Date(left).getTime() - new Date(right).getTime())[0];
  const expiry = firstExpiry ? `Expires ${new Date(firstExpiry).toLocaleDateString("en-IN")}` : "No expiry entered";
  return { id: item.id, name: item.name, detail: item.category, quantity: item.quantity, unit: item.unit, expiry, symbol: "📦", batches: item.batches, isFood: item.is_food, reorderLevel: item.reorder_level, barcode: item.barcode, mrp: item.mrp, costPrice: item.cost_price, sellingPrice: item.selling_price };
}

function toLocalDateTime(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function toDateInput(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toISOString().slice(0, 10);
}

function parseCsvRows(text: string): Record<string, string>[] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (character === "\"") {
      if (quoted && text[index + 1] === "\"") {
        cell += "\"";
        index += 1;
      } else {
        quoted = !quoted;
      }
    } else if (character === "," && !quoted) {
      row.push(cell);
      cell = "";
    } else if ((character === "\n" || character === "\r") && !quoted) {
      if (character === "\r" && text[index + 1] === "\n") index += 1;
      row.push(cell);
      if (row.some((value) => value.trim())) rows.push(row);
      row = [];
      cell = "";
    } else {
      cell += character;
    }
  }
  row.push(cell);
  if (row.some((value) => value.trim())) rows.push(row);
  if (rows.length < 2) return [];
  const headers = rows[0].map((header) => header.trim().toLowerCase());
  return rows.slice(1).map((values) => Object.fromEntries(headers.map((header, index) => [header, values[index]?.trim() ?? ""])));
}

function parseBillText(text: string): BillScanItem[] {
  const pattern = /([A-Za-z][A-Za-z0-9 &()./-]*?)\s+(\d+(?:\.\d+)?)\s*(kg|g|l|ml|pcs|pieces|packs|boxes|bags|tubs)\s+(?:₹|rs\.?\s*)?(\d+(?:\.\d+)?)/i;
  const items: BillScanItem[] = [];
  for (const line of text.split(/\r?\n/)) {
    const match = pattern.exec(line);
    if (!match) continue;
    const quantity = Number(match[2]);
    const cost = Number(match[4]);
    items.push({ name: match[1].trim(), quantity, unit: match[3].toLowerCase(), cost_price: quantity > 0 ? Math.round((cost / quantity) * 100) / 100 : 0 });
  }
  return items;
}

const navGroups: { label: string; items: { name: Section; symbol: string }[] }[] = [
  { label: "Your business", items: [{ name: "Overview", symbol: "⌂" }, { name: "Stock & expiry", symbol: "▤" }, { name: "Waste marketplace", symbol: "↗" }, { name: "Money", symbol: "₹" }, { name: "Invoices", symbol: "≡" }] },
  { label: "Your neighbourhood", items: [{ name: "Safety", symbol: "◇" }, { name: "Discover", symbol: "⌖" }, { name: "Group buying", symbol: "＋" }] },
  { label: "More tools", items: [{ name: "Fair prices", symbol: "₹" }, { name: "Jobs & skills", symbol: "▣" }, { name: "Banking guide", symbol: "▥" }, { name: "Local trips", symbol: "⌁" }] },
];
const mobilePrimaryNames: Section[] = ["Overview", "Stock & expiry", "Waste marketplace", "Safety", "Banking guide"];
const mobileMoreItems = navGroups.flatMap((group) => group.items).filter((item) => !mobilePrimaryNames.includes(item.name));

const initialListings: Listing[] = [
  { id: 1, title: "Fresh bakery surplus", category: "Food surplus", quantity: "12 kg", distance: "1.8 km", price: "Free", supplier: "Meera's Oven", symbol: "🥖", tint: "orange", status: "Available today" },
  { id: 2, title: "Vegetable prep scraps", category: "Food scraps", quantity: "18 kg", distance: "3.2 km", price: "₹4 / kg", supplier: "Green Basket Kitchen", symbol: "🥬", tint: "", status: "Pickup by 6 pm" },
  { id: 3, title: "Clean glass jars", category: "Packaging", quantity: "46 pieces", distance: "4.6 km", price: "Negotiable", supplier: "Asha's Pantry", symbol: "🫙", tint: "yellow", status: "Available this week" },
];

const initialProducts: Product[] = [
  { id: 1, name: "Whole wheat flour", detail: "Staples · 5 kg bags", quantity: 18, unit: "bags", expiry: "Best before 22 Dec", symbol: "🌾", batches: [{ id: "demo-flour-batch", quantity: 18, expiry_date: new Date(Date.now() + 11 * 86400000).toISOString() }], isFood: true },
  { id: 2, name: "Fresh paneer", detail: "Chilled · 1 kg packs", quantity: 4, unit: "packs", expiry: "Use within 2 days", symbol: "🥛", batches: [{ id: "demo-paneer-batch", quantity: 4, expiry_date: new Date(Date.now() + 2 * 86400000).toISOString() }], isFood: true },
  { id: 3, name: "Sunflower oil", detail: "Cooking · 1 L bottles", quantity: 9, unit: "bottles", expiry: "Best before 18 Mar", symbol: "🫗", batches: [{ id: "demo-oil-batch", quantity: 9, expiry_date: new Date(Date.now() + 97 * 86400000).toISOString() }], isFood: true },
];


function readStored<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try {
    const stored = window.localStorage.getItem(key);
    return stored ? (JSON.parse(stored) as T) : fallback;
  } catch {
    return fallback;
  }
}

export default function Home() {
  const [section, setSection] = useState<Section>("Overview");
  const [listings, setListings] = useState(initialListings);
  const [products, setProducts] = useState(initialProducts);
    const [expiryRows, setExpiryRows] = useState<ExpiryRow[]>([]);
    const [wasteReport, setWasteReport] = useState<WasteReport | null>(null);
    const [inventoryReport, setInventoryReport] = useState<InventoryReport | null>(null);
    const [apiNotifications, setApiNotifications] = useState<ApiNotification[]>([]);
    const [unreadNotificationCount, setUnreadNotificationCount] = useState(0);
  const [modal, setModal] = useState<"listing" | "product" | "batch" | "wastage" | "bill" | "location" | "login" | null>(null);
  const [listingSource, setListingSource] = useState<{ batchId: string; productId: string | number; title: string; category: string; quantity: number; unit: string; expiryDate: string | null } | null>(null);
  const [batchProduct, setBatchProduct] = useState<Product | null>(null);
  const [editingProduct, setEditingProduct] = useState<Product | null>(null);
  const [billScanJobId, setBillScanJobId] = useState("");
  const [billScanItems, setBillScanItems] = useState<BillScanItem[]>([]);
  const [billScanning, setBillScanning] = useState(false);
  const [locationLabel, setLocationLabel] = useState("Pune, Maharashtra");
  const [locationAddress, setLocationAddress] = useState("Near Deccan Gymkhana");
  const [locationDraftName, setLocationDraftName] = useState("");
  const [locationDraftAddress, setLocationDraftAddress] = useState("");
  const [locationDraftCoordinates, setLocationDraftCoordinates] = useState(getSavedCoordinates);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [wastageProduct, setWastageProduct] = useState<Product | null>(null);
  const [toast, setToast] = useState("");
  const [phone, setPhone] = useState("");
  const [role, setRole] = useState("shop_owner");
  const [otp, setOtp] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [hydrated, setHydrated] = useState(false);
  const [currentTime, setCurrentTime] = useState<number | null>(null);
  const [mobileMoreOpen, setMobileMoreOpen] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setListings(readStored("kc-listings", initialListings));
      setLocationLabel(readStored("kc-location-label", "Pune, Maharashtra"));
      setLocationAddress(readStored("kc-location-address", "Near Deccan Gymkhana"));
      const savedProducts = readStored<Product[]>("kc-products", initialProducts);
      setProducts(savedProducts.map((saved) => {
        const demoProduct = initialProducts.find((product) => product.id === saved.id);
        if (!demoProduct) return saved;
        const batches = saved.batches?.length ? saved.batches : demoProduct.batches?.map((batch, index) => ({ ...batch, quantity: index === 0 ? saved.quantity : batch.quantity }));
        return { ...demoProduct, ...saved, batches, isFood: saved.isFood ?? demoProduct.isFood };
      }));
      window.localStorage.removeItem("kc-signed-in");
      setSignedIn(apiEnabled() && Boolean(window.sessionStorage.getItem("kc-access-token")));
      setCurrentTime(Date.now());
      setHydrated(true);
      if (apiEnabled()) {
        void apiRequest<{ items: ApiListing[] }>("/waste/listings").then((result) => setListings(result.items.map(fromApiListing))).catch(() => undefined);
        if (window.sessionStorage.getItem("kc-access-token")) {
          void apiRequest<{ items: ApiProduct[] }>("/inventory/products").then((result) => setProducts(result.items.map(fromApiProduct))).catch(() => undefined);
        }
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    if (!apiEnabled() || !signedIn) return;
    let active = true;
    void apiRequest<{ items: ExpiryRow[] }>("/expiry/dashboard").then((result) => {
      if (active) setExpiryRows(result.items);
    }).catch((error) => {
      if (active) setToast(error instanceof Error ? error.message : "Could not load expiry alerts.");
    });
    return () => { active = false; };
  }, [signedIn, products]);

  useEffect(() => {
    if (!apiEnabled() || !signedIn) return;
    let active = true;
    void apiRequest<{ items: ApiNotification[]; unread_count: number }>("/notifications").then((result) => {
      if (!active) return;
      setApiNotifications(result.items);
      setUnreadNotificationCount(result.unread_count);
    }).catch((error) => {
      if (active) setToast(error instanceof Error ? error.message : "Could not load notifications.");
    });
    return () => { active = false; };
  }, [products, signedIn]);

  useEffect(() => {
    if (!apiEnabled() || !signedIn || section !== "Stock & expiry") return;
    let active = true;
    void apiRequest<InventoryReport>("/inventory/reports/summary").then((result) => {
      if (active) setInventoryReport(result);
    }).catch((error) => {
      if (active) setToast(error instanceof Error ? error.message : "Could not load inventory reports.");
    });
    return () => { active = false; };
  }, [section, signedIn, products]);

  useEffect(() => {
    if (!apiEnabled() || !signedIn || section !== "Stock & expiry") return;
    const now = new Date();
    const month = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
    let active = true;
    void apiRequest<WasteReport>(`/expiry/reports/waste?month=${month}`).then((result) => {
      if (active) setWasteReport(result);
    }).catch((error) => {
      if (active) setToast(error instanceof Error ? error.message : "Could not load the monthly waste report.");
    });
    return () => { active = false; };
  }, [section, signedIn, products]);

  useEffect(() => {
    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator) {
      void navigator.serviceWorker.register("/sw.js").catch(() => undefined);
    }
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    window.localStorage.setItem("kc-listings", JSON.stringify(listings));
    window.localStorage.setItem("kc-products", JSON.stringify(products));
  }, [hydrated, listings, products]);

  useEffect(() => {
    if (!toast) return;
    const timeout = window.setTimeout(() => setToast(""), 2800);
    return () => window.clearTimeout(timeout);
  }, [toast]);

  const visibleExpiryRows = useMemo<ExpiryRow[]>(() => {
    if (apiEnabled() && signedIn) return expiryRows;
    if (currentTime === null) return [];
    const now = new Date(currentTime);
    return products.flatMap((product) => (product.batches ?? []).map((batch) => {
      const expiry = batch.expiry_date ? new Date(batch.expiry_date) : null;
      const days = expiry ? (expiry.getTime() - now.getTime()) / 86400000 : null;
      const priority = days !== null && days <= 1 ? "red" : days !== null && days <= 3 ? "orange" : days !== null && days <= 7 ? "yellow" : "green";
      return { product_id: String(product.id), product: product.name, batch_id: batch.id, quantity: batch.quantity, unit: product.unit, days_to_expiry: days === null ? null : Math.max(0, Math.round(days)), priority, suggestion: days !== null && days <= 0 ? "Expired: list or safely discard" : days !== null && days <= 3 ? "Rotate to front and use first" : "Monitor expiry" } satisfies ExpiryRow;
    })).filter((row) => row.quantity > 0);
  }, [currentTime, expiryRows, products, signedIn]);
  const lowStockProducts = products.filter((product) => product.quantity <= (product.reorderLevel ?? 4));
  const urgentExpiryRows = visibleExpiryRows.filter((row) => row.priority === "red" || row.priority === "orange");
  const persistedNotificationsEnabled = apiEnabled() && signedIn;
  const notificationBadgeCount = persistedNotificationsEnabled
    ? unreadNotificationCount
    : lowStockProducts.length + urgentExpiryRows.length;

  async function markNotificationRead(notification: ApiNotification) {
    if (notification.read_at) return;
    try {
      const updated = await apiRequest<ApiNotification>(`/notifications/${notification.id}/read`, { method: "PATCH" });
      setApiNotifications((current) => current.map((item) => item.id === updated.id ? updated : item));
      setUnreadNotificationCount((current) => Math.max(0, current - 1));
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Could not update notification.");
    }
  }

  async function createListing(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const category = String(form.get("category"));
    const quantity = String(form.get("quantity"));
    const unit = String(form.get("unit"));
    const title = String(form.get("title"));
    const priceValue = String(form.get("price"));
    if (listingSource && Number(quantity) > listingSource.quantity) return setToast("Listing quantity exceeds the selected batch.");
    const nextListing: Listing = {
      id: Date.now(), title, category, quantity: `${quantity} ${unit}`, distance: "Your shop", price: priceValue === "0" ? "Free" : `₹${priceValue} / ${unit}`, supplier: "Your business", symbol: category === "Food scraps" ? "🥬" : category === "Packaging" ? "🫙" : "🥖", tint: category === "Packaging" ? "yellow" : "orange", status: "Just listed",
    };
    if (apiEnabled()) {
      if (!signedIn) {
        setModal("login");
        return setToast("Sign in before publishing a listing.");
      }
      try {
        const availableUntil = String(form.get("until"));
        const listingPayload = { title, category, quantity: Number(quantity), unit, description: listingSource ? "Prepared from an expiry-managed inventory batch." : "", price_type: priceValue === "0" ? "free" : "fixed", price_per_unit: Number(priceValue), available_until: availableUntil ? new Date(availableUntil).toISOString() : null };
        if (listingSource) {
          const draft = await apiRequest<ApiListing>(`/expiry/batches/${listingSource.batchId}/to-listing`, { method: "POST", body: JSON.stringify(listingPayload) });
          const published = await apiRequest<ApiListing>(`/waste/listings/${draft.id}?status=active`, { method: "PATCH" });
          nextListing.id = published.id;
          void apiRequest<{ items: ApiProduct[] }>("/inventory/products").then((response) => setProducts(response.items.map(fromApiProduct))).catch(() => undefined);
        } else {
          const saved = await apiRequest<ApiListing>("/waste/listings", { method: "POST", body: JSON.stringify(listingPayload) });
          nextListing.id = saved.id;
        }
      } catch (error) {
        return setToast(error instanceof Error ? error.message : "Could not publish listing.");
      }
    }
    setListings((current) => [nextListing, ...current]);
    if (listingSource && !apiEnabled()) {
      const listedQuantity = Number(quantity);
      setProducts((current) => current.map((product) => product.id === listingSource.productId ? {
        ...product,
        quantity: product.quantity - listedQuantity,
        batches: product.batches?.map((batch) => batch.id === listingSource.batchId ? { ...batch, quantity: batch.quantity - listedQuantity } : batch),
      } : product));
    }
    setModal(null);
    setListingSource(null);
    setSection("Waste marketplace");
    setToast("Your listing is live in the local demo marketplace.");
  }

  async function createProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const expiryDate = editingProduct ? toDateInput(editingProduct.batches?.find((batch) => batch.expiry_date)?.expiry_date ?? null) : String(form.get("expiry"));
    const quantity = editingProduct ? editingProduct.quantity : Number(form.get("quantity"));
    const storageType = editingProduct ? editingProduct.batches?.[0]?.storage_type ?? "ambient" : String(form.get("storage_type") || "ambient");
    const openedOn = editingProduct ? toDateInput(editingProduct.batches?.find((batch) => batch.opened_on)?.opened_on ?? null) : String(form.get("opened_on"));
    const openedShelfLife = editingProduct ? Number(editingProduct.batches?.find((batch) => batch.opened_shelf_life_days)?.opened_shelf_life_days ?? 0) : Number(form.get("opened_shelf_life_days"));
    const reorderLevel = Number(form.get("reorder_level"));
    const barcode = String(form.get("barcode") ?? "").trim();
    const mrp = Number(form.get("mrp"));
    const costPrice = Number(form.get("cost_price"));
    const sellingPrice = Number(form.get("selling_price"));
    const isFood = form.get("is_food") === "on";
    const nextProduct: Product = {
      id: editingProduct?.id ?? Date.now(),
      name: String(form.get("name")),
      detail: String(form.get("category")),
      quantity,
      unit: String(form.get("unit")),
      expiry: editingProduct?.expiry ?? (expiryDate || "No expiry entered"),
      symbol: "📦",
      isFood,
      reorderLevel,
      barcode: barcode || null,
      mrp: Number.isFinite(mrp) && mrp > 0 ? mrp : null,
      costPrice: Number.isFinite(costPrice) && costPrice > 0 ? costPrice : null,
      sellingPrice: Number.isFinite(sellingPrice) && sellingPrice > 0 ? sellingPrice : null,
      batches: editingProduct?.batches ?? (quantity > 0 ? [{ id: `local-${Date.now()}`, quantity, expiry_date: expiryDate ? new Date(`${expiryDate}T00:00:00`).toISOString() : null, storage_type: storageType, opened_on: openedOn ? new Date(`${openedOn}T00:00:00`).toISOString() : null, opened_shelf_life_days: Number.isFinite(openedShelfLife) && openedShelfLife > 0 ? openedShelfLife : null }] : []),
    };
    if (apiEnabled()) {
      if (!signedIn) {
        setModal("login");
        return setToast("Sign in before changing stock.");
      }
      try {
        const payload = {
          name: nextProduct.name,
          category: nextProduct.detail,
          unit: nextProduct.unit,
          reorder_level: reorderLevel,
          is_food: nextProduct.isFood,
          storage_type: storageType,
          opened_on: openedOn ? new Date(`${openedOn}T00:00:00`).toISOString() : null,
          opened_shelf_life_days: Number.isFinite(openedShelfLife) && openedShelfLife > 0 ? openedShelfLife : null,
          barcode: nextProduct.barcode,
          mrp: nextProduct.mrp,
          cost_price: nextProduct.costPrice,
          selling_price: nextProduct.sellingPrice,
        };
        const saved = editingProduct
          ? await apiRequest<ApiProduct>(`/inventory/products/${editingProduct.id}`, { method: "PATCH", body: JSON.stringify(payload) })
          : await apiRequest<ApiProduct>("/inventory/products", { method: "POST", body: JSON.stringify({ ...payload, quantity: nextProduct.quantity, expiry_date: expiryDate ? new Date(`${expiryDate}T00:00:00`).toISOString() : null }) });
        Object.assign(nextProduct, fromApiProduct(saved));
      } catch (error) {
        return setToast(error instanceof Error ? error.message : "Could not save stock item.");
      }
    }
    setProducts((current) => editingProduct ? current.map((product) => product.id === editingProduct.id ? nextProduct : product) : [nextProduct, ...current]);
    setModal(null);
    setEditingProduct(null);
    setToast(editingProduct ? "Stock item updated." : "Stock item added.");
  }

  async function deleteProduct(product: Product) {
    if (!window.confirm(`Delete ${product.name}? This also removes its stock movement history.`)) return;
    if (apiEnabled()) {
      if (!signedIn) {
        setModal("login");
        return setToast("Sign in before deleting stock.");
      }
      try {
        await apiRequest(`/inventory/products/${product.id}`, { method: "DELETE" });
      } catch (error) {
        return setToast(error instanceof Error ? error.message : "Could not delete stock item.");
      }
    }
    setProducts((current) => current.filter((item) => item.id !== product.id));
    setToast("Stock item deleted.");
  }

  async function importInventoryCsv(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = parseCsvRows(text).map((row) => ({
        name: row.name,
        category: row.category || "Other",
        unit: row.unit || "pieces",
        quantity: Number(row.quantity),
        expiry_date: row.expiry_date ? new Date(row.expiry_date).toISOString() : null,
        reorder_level: Number(row.reorder_level || 0),
        is_food: ["true", "1", "yes", "on"].includes((row.is_food || "").toLowerCase()),
        barcode: row.barcode || null,
        cost_price: row.cost_price ? Number(row.cost_price) : null,
        selling_price: row.selling_price ? Number(row.selling_price) : null,
      }));
      if (!parsed.length || parsed.some((row) => !row.name || !Number.isFinite(row.quantity) || row.quantity < 0)) {
        throw new Error("CSV needs name and a valid non-negative quantity in every row.");
      }
      if (apiEnabled()) {
        if (!signedIn) {
          setModal("login");
          throw new Error("Sign in before importing stock.");
        }
        const result = await apiRequest<{ items: ApiProduct[] }>("/inventory/import/csv", { method: "POST", body: JSON.stringify({ rows: parsed }) });
        setProducts((current) => [...result.items.map(fromApiProduct), ...current]);
      } else {
        setProducts((current) => [
          ...parsed.map((row, index) => ({
            id: `csv-${Date.now()}-${index}`,
            name: row.name,
            detail: row.category,
            quantity: row.quantity,
            unit: row.unit,
            expiry: row.expiry_date ? `Expires ${new Date(row.expiry_date).toLocaleDateString("en-IN")}` : "No expiry entered",
            symbol: "📦",
            isFood: row.is_food,
            reorderLevel: row.reorder_level,
            barcode: row.barcode,
            costPrice: row.cost_price,
            sellingPrice: row.selling_price,
            batches: row.quantity > 0 ? [{ id: `csv-batch-${Date.now()}-${index}`, quantity: row.quantity, expiry_date: row.expiry_date }] : [],
          })),
          ...current,
        ]);
      }
      setToast(`${parsed.length} inventory row${parsed.length === 1 ? "" : "s"} imported.`);
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Could not import the CSV file.");
    } finally {
      input.value = "";
    }
  }

  async function scanBill(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;
    setBillScanning(true);
    setToast("Reading the bill image…");
    let worker: Awaited<ReturnType<typeof createWorker>> | null = null;
    try {
      worker = await createWorker("eng");
      const result = await worker.recognize(file);
      const text = result.data.text.trim();
      if (!text) throw new Error("No readable text was found in that image.");
      if (apiEnabled()) {
        if (!signedIn) {
          setModal("login");
          throw new Error("Sign in before scanning a bill.");
        }
        const scan = await apiRequest<{ id: string; parsed_items: BillScanItem[] }>("/inventory/bill-scan", {
          method: "POST",
          body: JSON.stringify({ ocr_text: text }),
        });
        setBillScanJobId(scan.id);
        setBillScanItems(scan.parsed_items);
      } else {
        setBillScanJobId("");
        setBillScanItems(parseBillText(text));
      }
      setModal("bill");
      setToast("Bill read. Review the items before adding stock.");
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Could not read the bill.");
    } finally {
      if (worker) await worker.terminate();
      input.value = "";
      setBillScanning(false);
    }
  }

  async function confirmBillScan() {
    if (!billScanItems.length) return setToast("No bill items are ready to add.");
    if (apiEnabled()) {
      if (!signedIn || !billScanJobId) {
        setModal("login");
        return setToast("Sign in and scan the bill again before confirming.");
      }
      try {
        const result = await apiRequest<{ items: ApiProduct[] }>(`/inventory/bill-scan/${billScanJobId}/confirm`, {
          method: "POST",
          body: JSON.stringify({ items: billScanItems }),
        });
        setProducts((current) => [...result.items.map(fromApiProduct), ...current]);
      } catch (error) {
        return setToast(error instanceof Error ? error.message : "Could not add scanned stock.");
      }
    } else {
      setProducts((current) => [
        ...billScanItems.map((item, index) => ({
          id: `bill-${Date.now()}-${index}`,
          name: item.name,
          detail: "Imported",
          quantity: item.quantity,
          unit: item.unit,
          expiry: "No expiry entered",
          symbol: "📦",
          costPrice: item.cost_price,
          batches: [{ id: `bill-batch-${Date.now()}-${index}`, quantity: item.quantity, expiry_date: null }],
        })),
        ...current,
      ]);
    }
    setModal(null);
    setBillScanItems([]);
    setBillScanJobId("");
    setToast("Scanned bill items added to stock.");
  }

  async function addBatch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!batchProduct) return;
    const form = new FormData(event.currentTarget);
    const quantity = Number(form.get("quantity"));
    const expiryValue = String(form.get("expiry"));
    const expiryDate = expiryValue ? new Date(`${expiryValue}T00:00:00`).toISOString() : null;
    const storageType = String(form.get("storage_type") || "ambient");
    const openedOn = String(form.get("opened_on"));
    const openedShelfLife = Number(form.get("opened_shelf_life_days"));
    if (apiEnabled()) {
      if (!signedIn) {
        setModal("login");
        return setToast("Sign in before changing stock.");
      }
      try {
        const saved = await apiRequest<ApiProduct>(`/inventory/products/${batchProduct.id}/batches`, { method: "POST", body: JSON.stringify({ quantity, expiry_date: expiryDate, storage_type: storageType, opened_on: openedOn ? new Date(`${openedOn}T00:00:00`).toISOString() : null, opened_shelf_life_days: Number.isFinite(openedShelfLife) && openedShelfLife > 0 ? openedShelfLife : null }) });
        setProducts((current) => current.map((product) => product.id === saved.id ? fromApiProduct(saved) : product));
      } catch (error) {
        return setToast(error instanceof Error ? error.message : "Could not add stock batch.");
      }
    } else {
      setProducts((current) => current.map((product) => product.id === batchProduct.id ? { ...product, quantity: product.quantity + quantity, batches: [...(product.batches ?? []), { id: `local-${Date.now()}`, quantity, expiry_date: expiryDate, storage_type: storageType, opened_on: openedOn ? new Date(`${openedOn}T00:00:00`).toISOString() : null, opened_shelf_life_days: Number.isFinite(openedShelfLife) && openedShelfLife > 0 ? openedShelfLife : null }] } : product));
    }
    setModal(null);
    setBatchProduct(null);
    setToast("Stock batch added.");
  }

  async function logWastage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!wastageProduct) return;
    const form = new FormData(event.currentTarget);
    const quantity = Number(form.get("quantity"));
    const reason = String(form.get("reason"));
    const valueLost = Number(form.get("value_lost"));
    if (apiEnabled()) {
      if (!signedIn) {
        setModal("login");
        return setToast("Sign in before logging wastage.");
      }
      try {
        await apiRequest("/inventory/wastage", {
          method: "POST",
          body: JSON.stringify({ product_id: wastageProduct.id, quantity, reason, value_lost: valueLost }),
        });
        const result = await apiRequest<{ items: ApiProduct[] }>("/inventory/products");
        setProducts(result.items.map(fromApiProduct));
      } catch (error) {
        return setToast(error instanceof Error ? error.message : "Could not log wastage.");
      }
    } else {
      setProducts((current) => current.map((product) => {
        if (product.id !== wastageProduct.id) return product;
        let remaining = quantity;
        const batches = [...(product.batches ?? [])]
          .sort((left, right) => (left.expiry_date ?? "9999").localeCompare(right.expiry_date ?? "9999"))
          .map((batch) => {
            const removed = Math.min(remaining, batch.quantity);
            remaining -= removed;
            return { ...batch, quantity: batch.quantity - removed };
          });
        return { ...product, quantity: product.quantity - quantity, batches };
      }));
    }
    setModal(null);
    setWastageProduct(null);
    setToast("Wastage logged.");
  }

  function exportInventoryCsv() {
    const columns = ["Product", "Category", "Quantity", "Unit", "Expiry"];
    const escapeCell = (value: string | number) => {
      const text = String(value).replace(/[\r\n]+/g, " ");
      const safe = /^[\s]*[=+\-@]/.test(text) ? `'${text}` : text;
      return `"${safe.replace(/"/g, '""')}"`;
    };
    const rows = products.map((product) => [product.name, product.detail, product.quantity, product.unit, product.expiry]);
    const csv = [columns, ...rows].map((row) => row.map(escapeCell).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "kirana-connect-inventory.csv";
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  function openBatchListing(product: Product, preferredBatchId?: string) {
    const batch = product.batches?.find((item) => item.id === preferredBatchId && item.quantity > 0) ?? product.batches?.find((item) => item.quantity > 0);
    setListingSource(batch ? { batchId: batch.id, productId: product.id, title: product.name, category: product.isFood ? "Food surplus" : "Other", quantity: batch.quantity, unit: product.unit, expiryDate: batch.expiry_date } : null);
    setSection("Waste marketplace");
    setModal("listing");
  }

  async function sellProduct(product: Product) {
    if (product.quantity <= 0) return setToast("This item is out of stock.");
    if (apiEnabled()) {
      if (!signedIn) {
        setModal("login");
        return setToast("Sign in before recording a sale.");
      }
      try {
        await apiRequest("/inventory/sales", { method: "POST", body: JSON.stringify({ items: [{ product_id: product.id, quantity: 1 }], payment_mode: "cash" }) });
        const result = await apiRequest<{ items: ApiProduct[] }>("/inventory/products");
        setProducts(result.items.map(fromApiProduct));
        setToast(`One ${product.unit} of ${product.name} recorded as sold.`);
        return;
      } catch (error) {
        return setToast(error instanceof Error ? error.message : "Could not record sale.");
      }
    }
    setProducts((current) => current.map((item) => item.id === product.id ? { ...item, quantity: item.quantity - 1, batches: item.batches?.map((batch, index) => index === 0 ? { ...batch, quantity: Math.max(0, batch.quantity - 1) } : batch) } : item));
    setToast(`One ${product.unit} of ${product.name} recorded as sold.`);
  }

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!otpSent) {
      if (apiEnabled()) {
        try {
          const result = await apiRequest<{ demo_code?: string }>("/auth/otp/request", { method: "POST", body: JSON.stringify({ phone }) });
          setOtpSent(true);
          return setToast(result.demo_code ? `Demo OTP: ${result.demo_code}` : "OTP sent to your mobile.");
        } catch (error) {
          return setToast(error instanceof Error ? error.message : "Could not request an OTP.");
        }
      }
      setOtpSent(true);
      setToast("Demo OTP sent. Use 123456 to continue.");
      return;
    }
    if (apiEnabled()) {
      try {
        const result = await apiRequest<{ access_token: string; csrf_token: string }>("/auth/otp/verify", { method: "POST", body: JSON.stringify({ phone, code: otp, role }) });
        setApiSession(result.access_token, result.csrf_token);
        void apiRequest<{ items: ApiProduct[] }>("/inventory/products").then((response) => setProducts(response.items.map(fromApiProduct))).catch(() => undefined);
        void apiRequest<{ items: ApiListing[] }>("/waste/listings").then((response) => setListings(response.items.map(fromApiListing))).catch(() => undefined);
      } catch (error) {
        return setToast(error instanceof Error ? error.message : "Could not verify the code.");
      }
    } else if (otp !== "123456") return setToast("That demo code did not match. Try 123456.");
    setApiNotifications([]);
    setUnreadNotificationCount(0);
    setSignedIn(true);
    setModal(null);
    setOtpSent(false);
    setOtp("");
    setToast("Signed in to your demo shop.");
  }

  function openLocation() {
    setLocationDraftName(locationLabel);
    setLocationDraftAddress(locationAddress);
    setLocationDraftCoordinates(getSavedCoordinates());
    setModal("location");
  }

  function saveLocation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const label = locationDraftName.trim();
    if (!label) return setToast("Enter a location name.");
    setLocationLabel(label);
    setLocationAddress(locationDraftAddress.trim());
    window.localStorage.setItem("kc-location-label", JSON.stringify(label));
    window.localStorage.setItem("kc-location-address", JSON.stringify(locationDraftAddress.trim()));
    if (locationDraftCoordinates) {
      window.localStorage.setItem("kc-location-coordinates", JSON.stringify(locationDraftCoordinates));
    } else {
      window.localStorage.removeItem("kc-location-coordinates");
    }
    setModal(null);
    setToast("Location updated.");
  }

  function useCurrentLocation() {
    if (!navigator.geolocation) return setToast("Location access is not supported by this browser.");
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const coordinates = { lat: position.coords.latitude, lng: position.coords.longitude };
        setLocationDraftCoordinates(coordinates);
        setLocationDraftName("Current location");
        setLocationDraftAddress(`${coordinates.lat.toFixed(4)}, ${coordinates.lng.toFixed(4)}`);
        setToast("Current coordinates added.");
      },
      () => setToast("Location access was not granted."),
      { enableHighAccuracy: false, timeout: 8000 },
    );
  }

  async function signOut() {
    if (apiEnabled() && signedIn) {
      try {
        await apiRequest("/auth/logout", { method: "POST" });
      } catch {
        setToast("Server logout could not be confirmed; this device was signed out.");
      }
    }
    setApiToken(null);
    setApiNotifications([]);
    setUnreadNotificationCount(0);
    setSignedIn(false);
    setToast("You are signed out.");
  }

  async function requestPickup(listing: Listing) {
    if (!apiEnabled()) return setToast(`Request started for ${listing.title}. Sign in to confirm pickup.`);
    if (!signedIn) {
      setModal("login");
      return setToast("Sign in before requesting a pickup.");
    }
    try {
      await apiRequest(`/waste/listings/${listing.id}/requests`, { method: "POST", body: JSON.stringify({ quantity: Number.parseFloat(listing.quantity), message: "Please share an available pickup slot." }) });
      setToast("Pickup request sent to the supplier.");
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Could not request pickup.");
    }
  }

  const navButton = (name: Section, symbol: string, mobile = false) => (
    <button key={name} className={`${mobile ? "mobile-nav-item" : "nav-item"} ${section === name ? "active" : ""}`} onClick={() => { setSection(name); if (mobile) setMobileMoreOpen(false); }} aria-current={section === name ? "page" : undefined}>
      <span className={mobile ? "mobile-nav-glyph" : "nav-glyph"} aria-hidden="true">{symbol}</span><span>{name}</span>
    </button>
  );

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand-mark"><div className="brand-symbol">k</div><div className="brand-name">Kirana Connect</div></div>
        {navGroups.map((group) => <div key={group.label}><p className="nav-label">{group.label}</p><nav className="nav-list" aria-label={group.label}>{group.items.map((item) => navButton(item.name, item.symbol))}</nav></div>)}
        <div className="sidebar-bottom"><div className="profile-chip"><div className="avatar">{signedIn ? "L" : "D"}</div><div><div className="profile-name">{signedIn ? "Lakshita's Shop" : "Demo shop"}</div><div className="profile-role">{role.replaceAll("_", " ")} · Pune</div></div></div></div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <button className="location-line location-button" type="button" onClick={openLocation} aria-label="Change location"><span className="location-dot" /><span>{locationLabel}</span>{locationAddress && <span className="location-address">· {locationAddress}</span>}</button>
          <div className="top-actions">
            <button className="quiet-button" onClick={() => setSection("Waste marketplace")}>Marketplace <span aria-hidden="true">↗</span></button>
            {signedIn ? <button className="icon-button" title="Sign out" aria-label="Sign out" onClick={signOut}>↪</button> : <button className="quiet-button" onClick={() => setModal("login")}>Sign in</button>}
            <div className="notification-wrap">
              <button className="icon-button" title="Notifications" aria-label="Notifications" aria-expanded={notificationsOpen} onClick={() => setNotificationsOpen((open) => !open)}>♧{notificationBadgeCount > 0 && <span className="notification-badge">{notificationBadgeCount}</span>}</button>
              {notificationsOpen && (
                <div className="notification-popover" role="dialog" aria-label="Notifications">
                  <div className="section-head"><h2 className="section-title">Notifications</h2><button className="text-action" type="button" onClick={() => setNotificationsOpen(false)}>Close</button></div>
                  {persistedNotificationsEnabled
                    ? apiNotifications.map((notification) => <button className="notification-item" type="button" key={notification.id} onClick={() => { void markNotificationRead(notification); setSection("Stock & expiry"); setNotificationsOpen(false); }}><strong>{notification.title}</strong><span>{notification.body}</span>{!notification.read_at && <span>New</span>}</button>)
                    : <>
                        {lowStockProducts.slice(0, 3).map((product) => <button className="notification-item" type="button" key={`stock-${product.id}`} onClick={() => { setSection("Stock & expiry"); setNotificationsOpen(false); }}><strong>Restock {product.name}</strong><span>{product.quantity} {product.unit} remaining</span></button>)}
                        {urgentExpiryRows.slice(0, 3).map((row) => <button className="notification-item" type="button" key={`expiry-${row.batch_id}`} onClick={() => { setSection("Stock & expiry"); setNotificationsOpen(false); }}><strong>{row.product} needs attention</strong><span>{row.suggestion}</span></button>)}
                      </>}
                  {(persistedNotificationsEnabled ? apiNotifications.length === 0 : lowStockProducts.length === 0 && urgentExpiryRows.length === 0) && <p className="notice-text">You are all caught up.</p>}
                </div>
              )}
            </div>
          </div>
        </header>

        {!apiEnabled() && <div className="notice-panel" role="status" style={{ margin: "16px 24px 0", borderLeft: "4px solid #ec784e" }}>
          <h2 className="notice-title">Public preview · local demo</h2>
          <p className="notice-text">Sign-in is simulated and changes stay in this browser; nothing is shared with other users. Do not enter personal, financial, or real customer data. Live multi-user features require the separate API backend.</p>
        </div>}

        <div className="content">
          {section === "Overview" && <>
            <div className="heading-row"><div><p className="eyebrow">Friday · 11 December 2026</p><h1 className="page-heading serif">{signedIn ? "Good morning, Lakshita." : "Welcome to Kirana Connect."}</h1><p className="subheading">{signedIn ? "A clear view of today's shop, stock and neighbourhood." : "Explore local business tools and neighbourhood resources. Sign in to manage your shop."}</p></div><button className="primary-button" onClick={() => setModal(signedIn ? "listing" : "login")}><span aria-hidden="true">＋</span> {signedIn ? "List surplus" : "Sign in"}</button></div>
            <section className="hero-band" aria-label="Waste-to-Value marketplace">
              <div className="hero-copy"><span className="hero-kicker">↗ Waste-to-Value · 97</span><h2 className="hero-title serif">Good stuff deserves<br />another life.</h2><p className="hero-text">Find a nearby buyer for your surplus, or turn someone else&apos;s by-products into something useful.</p><div className="hero-actions"><button className="dark-button" onClick={() => setSection("Waste marketplace")}>Explore nearby surplus <span aria-hidden="true">→</span></button><button className="outline-button" onClick={() => setModal("listing")}>Create a listing</button></div></div>
              <div className="hero-art" aria-hidden="true"><div className="hero-stamp">LOCAL<br />REUSE<br />CLUB</div><div className="art-crate" /></div>
            </section>
            <div className="metric-grid"><div className="metric"><div className="metric-value">{products.reduce((sum, product) => sum + product.quantity, 0)}</div><div className="metric-label">Units in stock</div></div><div className="metric"><div className="metric-value">{products.filter((product) => product.quantity <= 4).length}</div><div className="metric-label">Need a restock</div></div><div className="metric"><div className="metric-value">{listings.length + 12}<span style={{ fontSize: 17 }}> kg</span></div><div className="metric-label">Kept in use this month</div></div><div className="metric"><div className="metric-value">₹8,420</div><div className="metric-label">Sales today</div></div></div>
            <div className="content-columns"><section><div className="section-head"><h2 className="section-title">Nearby reuse opportunities</h2><button className="text-action" onClick={() => setSection("Waste marketplace")}>See all →</button></div><div className="listing-grid">{listings.slice(0, 2).map((listing) => <ListingCard key={listing.id} listing={listing} onAction={() => requestPickup(listing)} />)}</div></section><aside><div className="section-head"><h2 className="section-title">Needs a look</h2><button className="text-action" onClick={() => setSection("Stock & expiry")}>Stock →</button></div><div className="notice-panel"><h3 className="notice-title">Paneer · use within 2 days</h3><p className="notice-text">4 packs remain. Rotate to the front, discount, or create a surplus listing.</p><button className="text-action" style={{ padding: "10px 0 0" }} onClick={() => setModal("listing")}>List this batch →</button></div><div className="notice-panel"><h3 className="notice-title">Your shop is visible nearby</h3><p className="notice-text">Add current prices so neighbours can compare fairly.</p><button className="text-action" style={{ padding: "10px 0 0" }} onClick={() => setSection("Discover")}>Review profile →</button></div></aside></div>
          </>}

          {section === "Waste marketplace" && <MarketplaceWorkspace signedIn={signedIn} role={role} onSignIn={() => setModal("login")} />}

          {section === "Stock & expiry" && <>
            <div className="heading-row"><div><p className="eyebrow">Inventory · 91 + expiry monitor · 104</p><h1 className="page-heading serif">Stock & expiry</h1><p className="subheading">Keep products moving with FEFO rotation and timely alerts.</p></div><button className="primary-button" onClick={() => { setEditingProduct(null); setModal("product"); }}><span aria-hidden="true">＋</span> Add item</button></div>
            <div className="metric-grid"><div className="metric"><div className="metric-value">{products.length}</div><div className="metric-label">Products tracked</div></div><div className="metric"><div className="metric-value">{products.reduce((sum, product) => sum + product.quantity, 0)}</div><div className="metric-label">Units available</div></div><div className="metric"><div className="metric-value">{products.filter((product) => product.quantity <= (product.reorderLevel ?? 4)).length}</div><div className="metric-label">Low stock</div></div><div className="metric"><div className="metric-value">{visibleExpiryRows.filter((row) => row.priority === "red").length}</div><div className="metric-label">Expiry action needed</div></div></div>
            {wasteReport && <div className="notice-panel" style={{ margin: "20px 0" }}><h2 className="notice-title">Waste report · {wasteReport.month}</h2><p className="notice-text">{wasteReport.log_count} wastage logs · ₹{wasteReport.value_lost.toLocaleString("en-IN")} estimated value lost</p><p className="notice-text">{Object.entries(wasteReport.quantity_by_unit).map(([unit, quantity]) => `${quantity} ${unit}`).join(" · ") || "No quantity logged this month"}</p></div>}
            {inventoryReport && <section><div className="section-head"><h2 className="section-title">Inventory report</h2><span className="location-line">Last 30 days</span></div><div className="metric-grid"><div className="metric"><div className="metric-value">₹{inventoryReport.stock_value.toLocaleString("en-IN")}</div><div className="metric-label">Stock value at cost</div></div><div className="metric"><div className="metric-value">₹{inventoryReport.potential_sales_value.toLocaleString("en-IN")}</div><div className="metric-label">Potential sales value</div></div><div className="metric"><div className="metric-value">₹{inventoryReport.estimated_profit_30_days.toLocaleString("en-IN")}</div><div className="metric-label">Estimated profit</div></div><div className="metric"><div className="metric-value">{inventoryReport.fast_movers.length}</div><div className="metric-label">Fast movers</div></div></div>{inventoryReport.fast_movers.length > 0 && <p className="notice-text">Fast movers: {inventoryReport.fast_movers.map((item) => `${item.product} (${item.sold_30_days})`).join(", ")}</p>}{inventoryReport.slow_movers.length > 0 && <p className="notice-text">No sale in 30 days: {inventoryReport.slow_movers.map((item) => item.product).join(", ")}</p>}</section>}
            {visibleExpiryRows.length > 0 && <section><div className="section-head"><h2 className="section-title">Expiry priority</h2><span className="location-line">FEFO rotation</span></div><div className="plain-list">{visibleExpiryRows.map((row) => <div className="plain-row" key={row.batch_id}><div className="plain-row-main"><span className="badge">{row.priority.toUpperCase()}</span><div><div className="item-name">{row.product}</div><div className="item-detail">{row.quantity} {row.unit} · {row.suggestion}{row.storage_type ? ` · ${row.storage_type}` : ""}{row.opened_on ? ` · opened ${toDateInput(row.opened_on)}` : ""}</div></div></div><button className="tiny-action" onClick={() => { const product = products.find((item) => item.id === row.product_id); if (product) openBatchListing(product, row.batch_id); }}>List batch</button></div>)}</div></section>}
            <div className="section-head"><h2 className="section-title">All products</h2><div className="inline-row"><button className="quiet-button" type="button" onClick={() => document.getElementById("inventory-csv-input")?.click()}>Import CSV ↑</button><input id="inventory-csv-input" type="file" accept=".csv,text/csv" hidden onChange={importInventoryCsv} /><button className="quiet-button" type="button" disabled={billScanning} onClick={() => document.getElementById("inventory-bill-input")?.click()}>{billScanning ? "Scanning…" : "Scan bill"}</button><input id="inventory-bill-input" type="file" accept="image/*" hidden onChange={scanBill} /><button className="quiet-button" onClick={exportInventoryCsv}>Export CSV ↓</button></div></div>
            <div className="plain-list">{products.map((product) => <div className="plain-row" key={product.id}><div className="plain-row-main"><div className="item-mark">{product.symbol}</div><div><div className="item-name">{product.name}</div><div className="item-detail">{product.detail} · {product.expiry}</div></div></div><div className="stock-count"><strong>{product.quantity} {product.unit}</strong>{product.quantity <= (product.reorderLevel ?? 4) ? <span style={{ color: "#bb603f" }}>Restock soon</span> : <span>In stock</span>}</div><button className="tiny-action" onClick={() => sellProduct(product)}>Record sale</button><button className="tiny-action" onClick={() => { setBatchProduct(product); setModal("batch"); }}>Stock in</button><button className="tiny-action" onClick={() => openBatchListing(product)}>List surplus</button><button className="tiny-action" onClick={() => { setWastageProduct(product); setModal("wastage"); }}>Log wastage</button><button className="tiny-action" onClick={() => { setEditingProduct(product); setModal("product"); }}>Edit</button><button className="tiny-action" onClick={() => void deleteProduct(product)}>Delete</button></div>)}</div>
          </>}

          {section === "Safety" && <ScamShield signedIn={signedIn} role={role} onSignIn={() => setModal("login")} />}

          {section === "Money" && <CashflowWorkspace signedIn={signedIn} onSignIn={() => setModal("login")} />}
          {section === "Invoices" && <InvoiceManager signedIn={signedIn} onSignIn={() => setModal("login")} />}
          {section === "Discover" && <VendorWorkspace signedIn={signedIn} role={role} onSignIn={() => setModal("login")} />}
          {section === "Fair prices" && <PriceWorkspace signedIn={signedIn} onSignIn={() => setModal("login")} />}
          {section === "Group buying" && <GroupBuyingWorkspace signedIn={signedIn} role={role} onSignIn={() => setModal("login")} />}
          {section === "Jobs & skills" && <JobWorkspace signedIn={signedIn} role={role} onSignIn={() => setModal("login")} />}
          {section === "Banking guide" && <BankingGuide signedIn={signedIn} />}
          {section === "Local trips" && <TourismWorkspace signedIn={signedIn} role={role} onSignIn={() => setModal("login")} />}
        </div>
      </div>

      <nav className="mobile-more-menu" id="mobile-more-menu" aria-label="More features" hidden={!mobileMoreOpen}>{mobileMoreItems.map((item) => navButton(item.name, item.symbol, true))}</nav>
      <nav className="mobile-nav" aria-label="Primary navigation">{mobilePrimaryNames.map((name) => {
        const item = navGroups.flatMap((group) => group.items).find((navItem) => navItem.name === name);
        return item ? navButton(item.name, item.symbol, true) : null;
      })}<button className={`mobile-nav-item ${mobileMoreItems.some((item) => item.name === section) ? "active" : ""}`} aria-expanded={mobileMoreOpen} aria-controls="mobile-more-menu" onClick={() => setMobileMoreOpen((open) => !open)}><span className="mobile-nav-glyph" aria-hidden="true">•••</span><span>More</span></button></nav>

      {modal === "listing" && <Modal title={listingSource ? "List this stock batch" : "Create a surplus listing"} note="Confirm the available quantity and pickup window before publishing." onClose={() => { setModal(null); setListingSource(null); }}><form onSubmit={createListing}><div className="field-group"><label className="field-label" htmlFor="listing-title">What are you offering?</label><input id="listing-title" className="field-input" name="title" defaultValue={listingSource?.title ?? ""} placeholder="e.g. Fresh bread from today's bake" required minLength={3} /></div><div className="field-group"><label className="field-label" htmlFor="listing-category">Material category</label><select id="listing-category" className="field-select" name="category" defaultValue={listingSource?.category ?? "Food surplus"}><option>Food surplus</option><option>Food scraps</option><option>Packaging</option><option>Textile</option><option>Paper</option><option>Other</option></select></div><div className="inline-row"><div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="listing-quantity">Quantity</label><input id="listing-quantity" className="field-input" name="quantity" type="number" min="0.1" step="0.1" defaultValue={listingSource?.quantity ?? ""} placeholder="12" required /></div><div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="listing-unit">Unit</label><select id="listing-unit" className="field-select" name="unit" defaultValue={listingSource?.unit ?? "kg"}><option value="kg">kg</option><option value="pieces">pieces</option><option value="litres">litres</option><option value="boxes">boxes</option>{listingSource && !["kg", "pieces", "litres", "boxes"].includes(listingSource.unit) && <option value={listingSource.unit}>{listingSource.unit}</option>}</select></div></div><div className="inline-row"><div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="listing-price">Price per unit (₹)</label><input id="listing-price" className="field-input" name="price" type="number" min="0" step="0.5" defaultValue="0" /></div><div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="listing-until">Available until</label><input id="listing-until" className="field-input" name="until" type="datetime-local" defaultValue={toLocalDateTime(listingSource?.expiryDate ?? null)} required /></div></div><div className="modal-actions"><button type="button" className="quiet-button" onClick={() => { setModal(null); setListingSource(null); }}>Cancel</button><button type="submit" className="dark-button">Publish listing</button></div></form></Modal>}
      {modal === "wastage" && wastageProduct && <Modal title="Log stock wastage" note={`Record spoiled or expired quantity for ${wastageProduct.name}.`} onClose={() => { setModal(null); setWastageProduct(null); }}><form onSubmit={logWastage}><div className="field-group"><label className="field-label" htmlFor="wastage-quantity">Quantity ({wastageProduct.unit})</label><input id="wastage-quantity" className="field-input" name="quantity" type="number" min="0.1" max={wastageProduct.quantity} step="0.1" required /></div><div className="field-group"><label className="field-label" htmlFor="wastage-reason">Reason</label><select id="wastage-reason" className="field-select" name="reason"><option value="expired">Expired</option><option value="spoiled">Spoiled</option><option value="over_prepared">Over-prepared</option><option value="damaged">Damaged</option><option value="other">Other</option></select></div><div className="field-group"><label className="field-label" htmlFor="wastage-value">Estimated value lost (₹)</label><input id="wastage-value" className="field-input" name="value_lost" type="number" min="0" step="0.01" defaultValue="0" required /></div><div className="modal-actions"><button type="button" className="quiet-button" onClick={() => { setModal(null); setWastageProduct(null); }}>Cancel</button><button type="submit" className="dark-button">Save wastage</button></div></form></Modal>}
      {modal === "batch" && (
        <Modal title="Stock in a new batch" note={batchProduct ? `Add quantity, expiry and storage for ${batchProduct.name}.` : "Add quantity, expiry and storage for the selected product."} onClose={() => { setModal(null); setBatchProduct(null); }}>
          <form onSubmit={addBatch}>
            <div className="field-group"><label className="field-label" htmlFor="batch-quantity">Quantity</label><input id="batch-quantity" className="field-input" name="quantity" type="number" min="0.1" step="0.1" required /></div>
            <div className="field-group"><label className="field-label" htmlFor="batch-expiry">Expiry date</label><input id="batch-expiry" className="field-input" name="expiry" type="date" /></div>
            <div className="field-group"><label className="field-label" htmlFor="batch-storage">Storage</label><select id="batch-storage" className="field-select" name="storage_type" defaultValue="ambient"><option value="ambient">Ambient</option><option value="chilled">Chilled</option><option value="frozen">Frozen</option></select></div>
            <div className="inline-row">
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="batch-opened">Opened on</label><input id="batch-opened" className="field-input" name="opened_on" type="date" /></div>
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="batch-opened-life">Days after opening</label><input id="batch-opened-life" className="field-input" name="opened_shelf_life_days" type="number" min="1" max="3650" /></div>
            </div>
            <div className="modal-actions"><button type="button" className="quiet-button" onClick={() => { setModal(null); setBatchProduct(null); }}>Cancel</button><button type="submit" className="dark-button">Add batch</button></div>
          </form>
        </Modal>
      )}
      {modal === "bill" && (
        <Modal title="Review scanned bill" note="Check every item, quantity and cost before adding it to stock." onClose={() => { setModal(null); setBillScanItems([]); setBillScanJobId(""); }}>
          {billScanItems.length ? (
            <div className="plain-list">
              {billScanItems.map((item, index) => (
                <div className="plain-row" key={`${item.name}-${index}`}>
                  <div className="field-group" style={{ flex: 2 }}><label className="field-label" htmlFor={`bill-name-${index}`}>Item</label><input id={`bill-name-${index}`} className="field-input" value={item.name} onChange={(event) => setBillScanItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, name: event.target.value } : row))} /></div>
                  <div className="field-group"><label className="field-label" htmlFor={`bill-quantity-${index}`}>Quantity</label><input id={`bill-quantity-${index}`} className="field-input" type="number" min="0.1" step="any" value={item.quantity} onChange={(event) => setBillScanItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, quantity: Number(event.target.value) } : row))} /></div>
                  <div className="field-group"><label className="field-label" htmlFor={`bill-unit-${index}`}>Unit</label><input id={`bill-unit-${index}`} className="field-input" value={item.unit} onChange={(event) => setBillScanItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, unit: event.target.value } : row))} /></div>
                  <div className="field-group"><label className="field-label" htmlFor={`bill-cost-${index}`}>Cost / unit</label><input id={`bill-cost-${index}`} className="field-input" type="number" min="0" step="0.01" value={item.cost_price} onChange={(event) => setBillScanItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, cost_price: Number(event.target.value) } : row))} /></div>
                </div>
              ))}
            </div>
          ) : <div className="empty-state"><strong>No line items found.</strong>Try a clearer photo or import a CSV instead.</div>}
          <div className="modal-actions"><button type="button" className="quiet-button" onClick={() => { setModal(null); setBillScanItems([]); setBillScanJobId(""); }}>Cancel</button><button type="button" className="dark-button" disabled={!billScanItems.length} onClick={() => void confirmBillScan()}>Add reviewed items</button></div>
        </Modal>
      )}
      {modal === "location" && (
        <Modal title="Set your location" note="Use a neighbourhood or area so nearby tools stay relevant." onClose={() => setModal(null)}>
          <form onSubmit={saveLocation}>
            <div className="field-group"><label className="field-label" htmlFor="location-name">Location name</label><input id="location-name" className="field-input" value={locationDraftName} onChange={(event) => setLocationDraftName(event.target.value)} placeholder="Pune, Maharashtra" required /></div>
            <div className="field-group"><label className="field-label" htmlFor="location-address">Area or address</label><input id="location-address" className="field-input" value={locationDraftAddress} onChange={(event) => { setLocationDraftAddress(event.target.value); setLocationDraftCoordinates(null); }} placeholder="Near Deccan Gymkhana" /></div>
            <button className="quiet-button" type="button" onClick={useCurrentLocation}>Use current coordinates</button>
            <div className="modal-actions"><button type="button" className="quiet-button" onClick={() => setModal(null)}>Cancel</button><button type="submit" className="dark-button">Save location</button></div>
          </form>
        </Modal>
      )}
      {modal === "product" && (
        <Modal title={editingProduct ? "Edit stock item" : "Add a stock item"} note={editingProduct ? "Update catalogue details and reorder settings." : "Add the product, stock and reorder threshold you have on hand."} onClose={() => { setModal(null); setEditingProduct(null); }}>
          <form onSubmit={createProduct}>
            <div className="field-group"><label className="field-label" htmlFor="product-name">Product name</label><input id="product-name" className="field-input" name="name" defaultValue={editingProduct?.name ?? ""} placeholder="e.g. Toor dal" required /></div>
            <div className="field-group"><label className="field-label" htmlFor="product-category">Category</label><input id="product-category" className="field-input" name="category" defaultValue={editingProduct?.detail ?? ""} placeholder="Staples · 1 kg packs" required /></div>
            <div className="inline-row">
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-quantity">Quantity</label><input id="product-quantity" className="field-input" name="quantity" type="number" min="0" defaultValue={editingProduct?.quantity ?? ""} disabled={Boolean(editingProduct)} required /></div>
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-unit">Unit</label><input id="product-unit" className="field-input" name="unit" defaultValue={editingProduct?.unit ?? ""} placeholder="packs" required /></div>
            </div>
            <div className="inline-row">
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-reorder-level">Alert when stock reaches</label><input id="product-reorder-level" className="field-input" name="reorder_level" type="number" min="0" step="any" defaultValue={editingProduct?.reorderLevel ?? 0} required /></div>
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-expiry">Expiry date</label><input id="product-expiry" className="field-input" name="expiry" type="date" defaultValue={toDateInput(editingProduct?.batches?.find((batch) => batch.expiry_date)?.expiry_date ?? null)} disabled={Boolean(editingProduct)} /></div>
            </div>
            <div className="inline-row">
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-storage">Storage</label><select id="product-storage" className="field-select" name="storage_type" defaultValue={editingProduct?.batches?.[0]?.storage_type ?? "ambient"} disabled={Boolean(editingProduct)}><option value="ambient">Ambient</option><option value="chilled">Chilled</option><option value="frozen">Frozen</option></select></div>
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-opened">Opened on</label><input id="product-opened" className="field-input" name="opened_on" type="date" defaultValue={toDateInput(editingProduct?.batches?.find((batch) => batch.opened_on)?.opened_on ?? null)} disabled={Boolean(editingProduct)} /></div>
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-opened-life">Days after opening</label><input id="product-opened-life" className="field-input" name="opened_shelf_life_days" type="number" min="1" max="3650" defaultValue={editingProduct?.batches?.find((batch) => batch.opened_shelf_life_days)?.opened_shelf_life_days ?? ""} disabled={Boolean(editingProduct)} /></div>
            </div>
            <div className="inline-row">
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-barcode">Barcode (optional)</label><input id="product-barcode" className="field-input" name="barcode" defaultValue={editingProduct?.barcode ?? ""} /></div>
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-mrp">MRP (₹)</label><input id="product-mrp" className="field-input" name="mrp" type="number" min="0" step="0.01" defaultValue={editingProduct?.mrp ?? ""} /></div>
            </div>
            <div className="inline-row">
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-cost">Cost price (₹)</label><input id="product-cost" className="field-input" name="cost_price" type="number" min="0" step="0.01" defaultValue={editingProduct?.costPrice ?? ""} /></div>
              <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="product-selling">Selling price (₹)</label><input id="product-selling" className="field-input" name="selling_price" type="number" min="0" step="0.01" defaultValue={editingProduct?.sellingPrice ?? ""} /></div>
            </div>
            <label className="inline-row" style={{ justifyContent: "start", marginBottom: 15 }}><input name="is_food" type="checkbox" defaultChecked={editingProduct?.isFood ?? false} /> Food product</label>
            <div className="modal-actions"><button type="button" className="quiet-button" onClick={() => { setModal(null); setEditingProduct(null); }}>Cancel</button><button type="submit" className="dark-button">{editingProduct ? "Save changes" : "Add to stock"}</button></div>
          </form>
        </Modal>
      )}
      {modal === "login" && <Modal title={otpSent ? "Enter your code" : "Welcome back"} note={otpSent ? "Use the OTP sent to your mobile. In local demo mode, the code is 123456." : "Choose your role and use your mobile number to continue."} onClose={() => { setModal(null); setOtpSent(false); }}><form onSubmit={signIn}>{!otpSent ? <><div className="field-group"><label className="field-label" htmlFor="role">I am using Kirana Connect as</label><select id="role" className="field-select" value={role} onChange={(event) => setRole(event.target.value)}><option value="shop_owner">Shop owner</option><option value="customer">Customer</option><option value="org_buyer">Reuse organisation</option><option value="vendor">Local vendor</option><option value="job_seeker">Job seeker</option></select></div><div className="field-group"><label className="field-label" htmlFor="phone">Mobile number</label><input id="phone" className="field-input" type="tel" value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="+91 98765 43210" pattern="[+0-9 ]{8,18}" required /></div></> : <div className="field-group"><label className="field-label" htmlFor="otp">6-digit code</label><input id="otp" className="field-input" inputMode="numeric" value={otp} onChange={(event) => setOtp(event.target.value)} placeholder="123456" maxLength={6} required /></div>}<div className="modal-actions"><button type="button" className="quiet-button" onClick={() => { setModal(null); setOtpSent(false); }}>Cancel</button><button type="submit" className="dark-button">{otpSent ? "Verify and sign in" : "Send OTP"}</button></div></form></Modal>}
      {toast && <div className="toast" role="status">{toast}</div>}
    </main>
  );
}

function ListingCard({ listing, onAction }: { listing: Listing; onAction: () => void }) {
  return <article className="listing-card"><div className={`listing-visual ${listing.tint}`}><span className="badge">{listing.status}</span><span className="listing-emoji" aria-hidden="true">{listing.symbol}</span></div><div className="listing-body"><span className="eyebrow">{listing.category}</span><h3 className="listing-title">{listing.title}</h3><div className="listing-meta"><span>{listing.quantity}</span><span>{listing.distance}</span><span>{listing.supplier}</span></div><div className="listing-footer"><span className="price">{listing.price}</span><button className="tiny-action" onClick={onAction}>Request pickup</button></div></div></article>;
}

function Modal({ title, note, onClose, children }: { title: string; note: string; onClose: () => void; children: React.ReactNode }) {
  const modalRef = useRef<HTMLElement>(null);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const focusableSelector = "button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href], [tabindex]:not([tabindex='-1'])";
    const getFocusable = () => Array.from(modalRef.current?.querySelectorAll<HTMLElement>(focusableSelector) ?? []);
    getFocusable()[0]?.focus();

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = getFocusable();
      if (focusable.length === 0) {
        event.preventDefault();
        modalRef.current?.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      if (previousFocus?.isConnected) previousFocus.focus();
    };
  }, []);

  return <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}><section ref={modalRef} className="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title" tabIndex={-1}><div className="modal-head"><div><h2 id="modal-title" className="modal-title">{title}</h2><p className="modal-note">{note}</p></div><button className="icon-button" onClick={onClose} aria-label="Close dialog">×</button></div>{children}</section></div>;
}
