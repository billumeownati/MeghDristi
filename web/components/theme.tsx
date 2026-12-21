"use client";

import { useSyncExternalStore } from "react";

export type Theme = "light" | "dark";

/**
 * Runs before first paint (inline in <head>): use the saved choice, else the device setting, and keep following the
 * device setting until the person picks one. The choice lives in localStorage under "theme".
 */
export const THEME_SCRIPT = `(function(){try{var d=document.documentElement,m=matchMedia("(prefers-color-scheme: dark)");function a(){var t=localStorage.getItem("theme");d.dataset.theme=t==="dark"||t==="light"?t:m.matches?"dark":"light"}a();m.addEventListener("change",a)}catch(e){}})();`;

function subscribe(onChange: () => void) {
  const obs = new MutationObserver(onChange);
  obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => obs.disconnect();
}

/** The theme currently applied to the page (for the few things CSS cannot reach, such as map layer colours). */
export function useTheme(): Theme {
  return useSyncExternalStore(
    subscribe,
    () => (document.documentElement.dataset.theme === "dark" ? "dark" : "light"),
    () => "light",
  );
}

export function ThemeToggle({ className = "" }: { className?: string }) {
  function toggle() {
    const next: Theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("theme", next);
    } catch {
      /* private mode: the choice just lasts for this visit */
    }
  }
  // Both icons are in the markup; CSS shows the one for the current theme, so there is no flash on load.
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label="Switch between light and dark mode"
      title="Light / dark"
      className={`grid h-8 w-8 place-items-center rounded-full text-muted transition hover:bg-paper hover:text-ink ${className}`}
    >
      <svg viewBox="0 0 20 20" className="h-[18px] w-[18px] dark:hidden" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M16.5 12.2A6.8 6.8 0 0 1 7.8 3.5a6.8 6.8 0 1 0 8.7 8.7Z" />
      </svg>
      <svg viewBox="0 0 20 20" className="hidden h-[18px] w-[18px] dark:block" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden="true">
        <circle cx="10" cy="10" r="3.6" />
        <path d="M10 2.5v1.8M10 15.7v1.8M2.5 10h1.8M15.7 10h1.8M4.7 4.7l1.3 1.3M14 14l1.3 1.3M4.7 15.3 6 14M14 6l1.3-1.3" />
      </svg>
    </button>
  );
}
