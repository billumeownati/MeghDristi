import type { CSSProperties } from "react";

/**
 * The MeghDristi mark: an eye (drishti) whose upper lid is a cloud (megh), with a raindrop for a pupil.
 * Used by the app, the favicon files (app/icon.svg is a static copy of this geometry), the apple icon
 * and the link-preview images. Gradient ids carry a prefix so several marks can share one page.
 */
export const LOGO_COLORS = {
  ink: "#070d3a",
  deep: "#1d2a9c",
  indigo: "#3a3fd0",
  sky: "#38bdf8",
  mint: "#7ef0d4",
} as const;

// Cloud-lidded eye outline, 64 x 64 box, optically centred.
export const EYE_PATH =
  "M7 37A6 6 0 0 1 13 27A9 9 0 0 1 27 17A10 10 0 0 1 43 20A7 7 0 0 1 51 29A6.5 6.5 0 0 1 57 37Q32 60 7 37Z";
// Teardrop pupil, tip up.
export const DROP_PATH = "M32 24.5C35.2 28.6 37.4 31.1 37.4 34.2a5.4 5.4 0 0 1-10.8 0c0-3.1 2.2-5.6 5.4-9.7Z";

export function LogoMark({
  size = 36,
  idPrefix = "mdl",
  tile = true,
  className,
  style,
}: {
  size?: number;
  idPrefix?: string;
  /** Draw the rounded gradient tile behind the eye (off for use on an existing dark surface). */
  tile?: boolean;
  className?: string;
  style?: CSSProperties;
}) {
  const id = (n: string) => `${idPrefix}-${n}`;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      role="img"
      aria-label="MeghDristi"
      className={className}
      style={style}
    >
      <defs>
        <linearGradient id={id("tile")} x1="8" y1="0" x2="56" y2="64" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor={LOGO_COLORS.deep} />
          <stop offset="1" stopColor={LOGO_COLORS.ink} />
        </linearGradient>
        <radialGradient id={id("glow")} cx="32" cy="36" r="30" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor={LOGO_COLORS.indigo} stopOpacity=".7" />
          <stop offset="1" stopColor={LOGO_COLORS.indigo} stopOpacity="0" />
        </radialGradient>
        <linearGradient id={id("lid")} x1="7" y1="14" x2="57" y2="50" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset=".55" stopColor="#bdeaff" />
          <stop offset="1" stopColor={LOGO_COLORS.sky} />
        </linearGradient>
        <radialGradient id={id("iris")} cx="32" cy="32" r="14" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor={LOGO_COLORS.mint} />
          <stop offset=".5" stopColor={LOGO_COLORS.sky} />
          <stop offset="1" stopColor="#4f46e5" />
        </radialGradient>
        <clipPath id={id("clip")}>
          <path d={EYE_PATH} />
        </clipPath>
        <linearGradient id={id("drop")} x1="32" y1="24" x2="32" y2="40" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="1" stopColor="#d8f1ff" />
        </linearGradient>
      </defs>
      {tile && (
        <>
          <rect width="64" height="64" rx="16" fill={`url(#${id("tile")})`} />
          <rect width="64" height="64" rx="16" fill={`url(#${id("glow")})`} />
        </>
      )}
      <g transform="translate(0 2.5)">
        <path d={EYE_PATH} fill="#0a1233" fillOpacity=".55" />
        <g clipPath={`url(#${id("clip")})`}>
          <circle cx="32" cy="33" r="14" fill={`url(#${id("iris")})`} />
          <circle cx="32" cy="33" r="14" fill="none" stroke="#ffffff" strokeOpacity=".3" strokeWidth=".9" />
          <circle cx="32" cy="33" r="9.6" fill="none" stroke="#ffffff" strokeOpacity=".14" strokeWidth=".8" />
        </g>
        <path d={DROP_PATH} fill={`url(#${id("drop")})`} />
        <circle cx="29.8" cy="33.6" r="1.1" fill={LOGO_COLORS.sky} fillOpacity=".65" />
        <path d={EYE_PATH} fill="none" stroke={`url(#${id("lid")})`} strokeWidth="3.6" strokeLinejoin="round" />
      </g>
    </svg>
  );
}

/** Mark + wordmark, for headers. */
export function Wordmark({ size = 36 }: { size?: number }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark size={size} />
      <span className="leading-none">
        <span className="block text-[17px] font-semibold tracking-tight text-white">
          Megh<span className="text-sky-300">Dristi</span>
        </span>
        <span className="mt-1 block text-[11px] text-slate-400">मेघदृष्टि · India weather &amp; risk map</span>
      </span>
    </span>
  );
}
