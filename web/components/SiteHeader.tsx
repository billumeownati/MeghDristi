"use client";

import Link from "next/link";
import { useState } from "react";
import { useMapStore } from "@/lib/store";
import { LogoMark } from "./Logo";
import { ThemeToggle } from "./theme";

const PAGES = [
  { id: "map", label: "Map", href: "/" },
  { id: "districts", label: "Districts", href: "/district" },
  { id: "climate", label: "Climate", href: "/climate" },
  { id: "accuracy", label: "Accuracy", href: "/accuracy" },
  { id: "research", label: "Research", href: "/research" },
] as const;

export type Section = (typeof PAGES)[number]["id"];

/** The bar on every page. The logo is the home button: it opens the map as a first visit sees it. */
export function SiteHeader({ active }: { active?: Section }) {
  const goHome = useMapStore((s) => s.goHome);
  const [menu, setMenu] = useState(false);
  return (
    <header className="relative z-30 flex h-14 shrink-0 items-center gap-6 border-b border-line bg-surface px-3 text-ink sm:px-4">
      <Link
        href="/"
        aria-label="MeghDristi home"
        title="Home"
        onClick={() => {
          goHome();
          setMenu(false);
        }}
        className="flex shrink-0 items-center gap-2.5 rounded-lg"
      >
        <LogoMark size={32} idPrefix={`nav-${active ?? "none"}`} />
        <span className="block">
          <span className="block font-serif text-[19px] font-semibold leading-[1.15] tracking-tight">MeghDristi</span>
          <span lang="hi" className="mt-0.5 block font-deva text-[12px] font-medium leading-[1.5] text-muted">
            मेघदृष्टि
          </span>
        </span>
      </Link>

      <nav aria-label="Pages" className="flex h-full items-stretch gap-1 max-sm:hidden">
        {PAGES.map((p) => (
          <Link
            key={p.id}
            href={p.href}
            prefetch={p.id === "research" || p.id === "map" ? null : false}
            aria-current={p.id === active ? "page" : undefined}
            className={`relative flex items-center px-3 text-sm transition ${
              p.id === active ? "font-semibold text-ink" : "text-muted hover:text-ink"
            }`}
          >
            {p.label}
            {p.id === active && <span className="absolute inset-x-3 -bottom-px h-0.5 bg-accent" aria-hidden="true" />}
          </Link>
        ))}
      </nav>

      <div className="ml-auto flex items-center gap-2">
        <p className="hidden items-center gap-2 whitespace-nowrap text-xs text-muted lg:flex">
          <span className="h-1.5 w-1.5 rounded-full bg-warn-ink" aria-hidden="true" />
          <span className="max-lg:hidden">Research forecast,</span> not an official warning
        </p>
        <ThemeToggle />
        <button
          type="button"
          aria-expanded={menu}
          aria-label="Pages"
          onClick={() => setMenu((m) => !m)}
          className="grid h-9 w-9 place-items-center rounded-lg text-ink transition hover:bg-paper sm:hidden"
        >
          <svg viewBox="0 0 20 20" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
            {menu ? <path d="M5 5l10 10M15 5 5 15" /> : <path d="M3 6h14M3 10h14M3 14h14" />}
          </svg>
        </button>
      </div>

      {menu && (
        <nav aria-label="Pages" className="absolute inset-x-0 top-full border-b border-line bg-surface px-3 py-2 shadow-(--shadow) sm:hidden">
          {PAGES.map((p) => (
            <Link
              key={p.id}
              href={p.href}
              prefetch={false}
              aria-current={p.id === active ? "page" : undefined}
              onClick={() => setMenu(false)}
              className={`block rounded-lg px-3 py-2.5 text-[15px] ${p.id === active ? "bg-accent-soft font-semibold" : "text-muted"}`}
            >
              {p.label}
            </Link>
          ))}
        </nav>
      )}
    </header>
  );
}
