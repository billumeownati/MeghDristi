import { useSyncExternalStore } from "react";

const QUERY = "(max-width: 639px)";

/** True on a phone-sized screen. The map only renders in the browser, so there is no server value to match. */
export function useIsMobile(): boolean {
  return useSyncExternalStore(
    (notify) => {
      const mq = window.matchMedia(QUERY);
      mq.addEventListener("change", notify);
      return () => mq.removeEventListener("change", notify);
    },
    () => window.matchMedia(QUERY).matches,
    () => false,
  );
}
