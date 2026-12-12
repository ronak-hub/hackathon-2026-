export type Coordinates = { lat: number; lng: number };

export function getSavedCoordinates(): Coordinates | null {
  if (typeof window === "undefined") return null;
  try {
    const stored = window.localStorage.getItem("kc-location-coordinates");
    if (!stored) return null;
    const value = JSON.parse(stored) as { lat?: unknown; lng?: unknown };
    if (
      typeof value.lat !== "number" ||
      typeof value.lng !== "number" ||
      !Number.isFinite(value.lat) ||
      !Number.isFinite(value.lng) ||
      value.lat < -90 ||
      value.lat > 90 ||
      value.lng < -180 ||
      value.lng > 180
    ) return null;
    return { lat: value.lat, lng: value.lng };
  } catch {
    return null;
  }
}
