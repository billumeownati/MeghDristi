"use client";

import { useEffect, useRef, useState } from "react";
import { useMapStore } from "@/lib/store";
import { CARD } from "./parts";

const round2 = (v: number) => Math.round(v * 100) / 100;

/** "My location": asks the browser for the device position, then selects it like a place picked from search. */
export function LocateButton({ className = "" }: { className?: string }) {
  const set = useMapStore((s) => s.set);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  function say(text: string) {
    setMessage(text);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setMessage(null), 6000);
  }

  function locate() {
    if (!("geolocation" in navigator)) return say("This browser cannot share your location.");
    setBusy(true);
    setMessage(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setBusy(false);
        // About 1 km is plenty (the forecast grid is 25 km) and keeps an exact position out of a shared link.
        const lat = round2(pos.coords.latitude);
        const lon = round2(pos.coords.longitude);
        if (lat < 5 || lat > 38 || lon < 66 || lon > 100) {
          return say("Your location is outside India. The forecast covers India only.");
        }
        set({ point: { lat, lon, name: "My location", fly: true }, playing: false });
      },
      (err) => {
        setBusy(false);
        say(
          err.code === err.PERMISSION_DENIED
            ? "Location is blocked. Allow it for this site in your browser settings."
            : err.code === err.TIMEOUT
              ? "Could not get your location in time. Try again."
              : "Your location is not available right now.",
        );
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    );
  }

  return (
    <div className={className}>
      <button
        type="button"
        onClick={locate}
        disabled={busy}
        aria-label="Show my location"
        title="My location"
        className={`grid h-11 w-11 place-items-center rounded-full text-ink transition hover:text-accent active:scale-95 sm:h-[29px] sm:w-[29px] sm:rounded-lg ${CARD} ${busy ? "animate-pulse text-accent" : ""}`}
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5 sm:h-4 sm:w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="7" />
          <circle cx="12" cy="12" r="2.6" fill="currentColor" stroke="none" />
          <path d="M12 1.8v3M12 19.2v3M1.8 12h3M19.2 12h3" />
        </svg>
      </button>
      {message && (
        <div role="status" className="absolute right-full top-1/2 mr-2 w-56 -translate-y-1/2 rounded-lg bg-ink px-3 py-2 text-xs leading-snug text-paper shadow-lg">
          {message}
        </div>
      )}
    </div>
  );
}
