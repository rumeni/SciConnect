import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useT } from "./i18n";
import { popupNode } from "./mapLayer";

/**
 * A small slippy map pinning one institution.
 *
 * Tiles come from OpenStreetMap, so the map needs internet access; without it
 * the marker and the controls still work over an empty background.
 *
 * The marker is a circle rather than Leaflet's default pin because the default
 * icon is loaded from image files whose bundled paths break under Vite.
 */
export function LocationMap({
  latitude,
  longitude,
  label,
}: {
  latitude: number;
  longitude: number;
  label: string;
}) {
  const t = useT();
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);

  useEffect(() => {
    if (!container.current || map.current) return;

    const instance = L.map(container.current, {
      center: [latitude, longitude],
      zoom: 13,
      scrollWheelZoom: true,
    });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(instance);
    L.circleMarker([latitude, longitude], {
      radius: 9,
      color: "#08775b",
      weight: 3,
      fillColor: "#08775b",
      fillOpacity: 0.35,
    })
      .addTo(instance)
      .bindPopup(popupNode(label));

    map.current = instance;
    return () => {
      instance.remove();
      map.current = null;
    };
  }, []);

  // The panel animates in, so the map can be measured before it has its final
  // size. Re-checking once the position changes keeps the tiles aligned.
  useEffect(() => {
    const instance = map.current;
    if (!instance) return;
    instance.invalidateSize();
    instance.setView([latitude, longitude], instance.getZoom());
  }, [latitude, longitude]);

  return (
    <div className="map-wrap">
      <div className="map" ref={container} role="application" aria-label={t("nearby.mapOf", { place: label })} />
      <div className="map-hint">
        <span>
          {latitude.toFixed(4)}, {longitude.toFixed(4)}
        </span>
        <button
          type="button"
          className="link-button"
          onClick={() => map.current?.setView([latitude, longitude], 13)}
        >
          {t("common.recenter")}
        </button>
      </div>
    </div>
  );
}

/** Where an institution with no position yet is first shown: Serbia. */
const UNPLACED_CENTER: [number, number] = [44.2, 20.9];

/**
 * A map an editor clicks to put the pin where the institution really is.
 *
 * The address lookup often misses campuses and buildings without a street
 * number, so the pin can be placed by hand. The click also fires an `input`
 * event, so the surrounding form knows something was changed.
 */
export function PinMap({
  latitude,
  longitude,
  onPick,
}: {
  latitude: number | null;
  longitude: number | null;
  onPick: (latitude: number, longitude: number) => void;
}) {
  const t = useT();
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const marker = useRef<L.CircleMarker | null>(null);
  const pick = useRef(onPick);
  pick.current = onPick;

  useEffect(() => {
    if (!container.current || map.current) return;
    const placed = latitude !== null && longitude !== null;
    const instance = L.map(container.current, {
      center: placed ? [latitude, longitude] : UNPLACED_CENTER,
      zoom: placed ? 15 : 7,
      // Inside a scrolling form the wheel scrolls the form; it zooms the map
      // only once the map was clicked, until the pointer leaves it.
      scrollWheelZoom: false,
    });
    instance.on("focus click", () => instance.scrollWheelZoom.enable());
    instance.on("blur mouseout", () => instance.scrollWheelZoom.disable());
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(instance);
    instance.on("click", (event: L.LeafletMouseEvent) => {
      const round = (value: number) => Math.round(value * 1e6) / 1e6;
      pick.current(round(event.latlng.lat), round(event.latlng.lng));
      container.current?.dispatchEvent(new Event("input", { bubbles: true }));
    });
    map.current = instance;
    return () => {
      instance.remove();
      map.current = null;
      marker.current = null;
    };
  }, []);

  useEffect(() => {
    const instance = map.current;
    if (!instance) return;
    instance.invalidateSize();
    if (latitude === null || longitude === null) {
      marker.current?.remove();
      marker.current = null;
      return;
    }
    if (marker.current) {
      marker.current.setLatLng([latitude, longitude]);
    } else {
      marker.current = L.circleMarker([latitude, longitude], {
        radius: 9,
        color: "#08775b",
        weight: 3,
        fillColor: "#08775b",
        fillOpacity: 0.35,
      }).addTo(instance);
    }
    if (!instance.getBounds().contains([latitude, longitude])) {
      instance.setView([latitude, longitude], Math.max(instance.getZoom(), 13));
    }
  }, [latitude, longitude]);

  return (
    <div className="map-wrap">
      <div
        className="map pin-map"
        ref={container}
        role="application"
        aria-label={t("panel.pin.mapLabel")}
      />
    </div>
  );
}
