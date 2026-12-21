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

export function SearchBox() {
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
    <div className="relative mb-4">
      <label className="mb-1.5 block text-[10px] font-medium uppercase tracking-[0.14em] text-slate-400" htmlFor="place-search">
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
        placeholder="Town, district or state"
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          setActive(-1);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
        className="w-full rounded-xl border border-white/5 bg-white/5 px-3 py-2 text-sm outline-none transition placeholder:text-slate-500 focus:border-sky-300/50 focus:bg-white/10"
      />
      {showList && (
        <ul
          id={listId}
          role="listbox"
          aria-label="Matching places"
          className="absolute inset-x-0 top-full z-30 mt-1 max-h-72 overflow-auto rounded-xl bg-slate-900 py-1 text-sm shadow-2xl ring-1 ring-white/15"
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
              className={`cursor-pointer px-3 py-1.5 ${i === active ? "bg-white/15" : ""}`}
            >
              <div className="font-medium">{p.name}</div>
              <div className="text-xs text-white/55">{subtitle(p)}</div>
            </li>
          ))}
          {results.length === 0 && (
            <li role="presentation" className="px-3 py-2 text-xs text-white/55">
              {isError ? "Search is unavailable right now." : isFetching ? "Searching…" : "No place found."}
            </li>
          )}
          <li role="presentation" className="border-t border-white/10 px-3 pt-1.5 pb-1 text-[10px] text-white/40">
            Place names: GeoNames (geonames.org), CC BY 4.0
          </li>
        </ul>
      )}
    </div>
  );
}
