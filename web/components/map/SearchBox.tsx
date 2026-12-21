"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";
import { SearchSchema, type Place } from "@/lib/schema";
import { useMapStore } from "@/lib/store";

const KIND_LABEL: Record<Place["kind"], string> = {
  state: "State",
  district: "District",
  city: "City",
  town: "Town",
  village: "Village",
};

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return v;
}

function subtitle(p: Place): string {
  return [KIND_LABEL[p.kind], p.kind === "district" ? null : p.district, p.kind === "state" ? null : p.state]
    .filter(Boolean)
    .join(" · ");
}

export function SearchBox({ variant = "field" }: { variant?: "field" | "pill" }) {
  const pill = variant === "pill";
  const set = useMapStore((s) => s.set);
  const pointName = useMapStore((s) => s.point?.name ?? null);
  const listId = useId();
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const q = useDebounced(text.trim(), 200);

  // Keep the box in step with the selected place: a shared link fills it in, a map click or closing the panel clears
  // it. Adjusting state while rendering (not in an effect) is React's pattern for state that follows a prop.
  const [shownName, setShownName] = useState(pointName);
  if (pointName !== shownName) {
    setShownName(pointName);
    setText(pointName ?? "");
  }

  const { data, isFetching, isError } = useQuery({
    queryKey: ["search", q],
    enabled: q.length >= 2,
    queryFn: async ({ signal }) => {
      const res = await fetch(`/api/search?q=${encodeURIComponent(q)}&limit=8`, { signal });
      if (!res.ok) throw new Error(`search failed: ${res.status}`);
      return SearchSchema.parse(await res.json());
    },
    placeholderData: (prev) => prev,
  });
  const results = q.length >= 2 ? (data?.results ?? []) : [];
  const showList = open && text.trim().length >= 2;

  function choose(p: Place) {
    set({ point: { lat: p.lat, lon: p.lon, name: p.name, fly: true }, playing: false });
    setText(p.name);
    setOpen(false);
    setActive(-1);
    (document.activeElement as HTMLElement | null)?.blur(); // closes the phone keyboard
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Escape") {
      setOpen(false);
      setActive(-1);
    } else if (e.key === "ArrowDown" && results.length) {
      e.preventDefault();
      setOpen(true);
      setActive((i) => (i + 1) % results.length);
    } else if (e.key === "ArrowUp" && results.length) {
      e.preventDefault();
      setActive((i) => (i <= 0 ? results.length - 1 : i - 1));
    } else if (e.key === "Enter" && results.length) {
      e.preventDefault();
      choose(results[active >= 0 ? active : 0]);
    }
  }

  return (
    <div className={pill ? "relative min-w-0 flex-1" : "relative mb-5"}>
      <label className={pill ? "sr-only" : "mb-2 block text-xs font-medium text-muted"} htmlFor="place-search">
        Search a place
      </label>
      <input
        id="place-search"
        type="search"
        role="combobox"
        aria-expanded={showList}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        autoComplete="off"
        spellCheck={false}
        maxLength={60}
        placeholder={pill ? "Search a place in India" : "Town, district or state"}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          setActive(-1);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
        className={
          pill
            ? "w-full bg-transparent py-2 text-base text-ink outline-none placeholder:text-muted" // 16 px: iOS zooms smaller inputs
            : "w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none transition placeholder:text-muted/70 focus:border-accent focus:ring-2 focus:ring-accent/20"
        }
      />
      {showList && (
        <ul
          id={listId}
          role="listbox"
          aria-label="Matching places"
          className={`absolute top-full z-30 max-h-[50dvh] overflow-auto rounded-lg bg-surface py-1 text-sm text-ink shadow-lg ring-1 ring-line ${
            pill ? "-left-11 -right-3 mt-3" : "inset-x-0 mt-1"
          }`}
        >
          {results.map((p, i) => (
            <li
              key={p.id}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              // onMouseDown, not onClick: the input's blur would close the list before a click lands.
              onMouseDown={(e) => {
                e.preventDefault();
                choose(p);
              }}
              onMouseEnter={() => setActive(i)}
              className={`cursor-pointer px-3 py-1.5 ${i === active ? "bg-accent-soft" : ""}`}
            >
              <div className="font-medium">{p.name}</div>
              <div className="text-xs text-muted">{subtitle(p)}</div>
            </li>
          ))}
          {results.length === 0 && (
            <li role="presentation" className="px-3 py-2 text-xs text-muted">
              {isError ? "Search is unavailable right now." : isFetching ? "Searching…" : "No place found."}
            </li>
          )}
          <li role="presentation" className="border-t border-line px-3 pt-1.5 pb-1 text-[11px] text-muted">
            Place names: GeoNames (geonames.org), CC BY 4.0
          </li>
        </ul>
      )}
    </div>
  );
}
