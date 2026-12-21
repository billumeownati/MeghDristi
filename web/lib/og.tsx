import { ImageResponse } from "next/og";
import { LogoMark } from "@/components/Logo";
import { INDIA_OUTLINE } from "@/lib/india-outline";

export const OG_SIZE = { width: 1200, height: 630 } as const;

type Opts = {
  /** Small label above the title. */
  kicker: string;
  title: string;
  subtitle: string;
  chips: string[];
};

/** The card shown when a MeghDristi link is shared (WhatsApp, Telegram, Slack, X, LinkedIn, iMessage, ...). */
export function ogImage({ kicker, title, subtitle, chips }: Opts) {
  const { width: w, height: h, d } = INDIA_OUTLINE;
  const mapH = 560;
  const mapW = Math.round((mapH * w) / h);
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          position: "relative",
          background: "#f6f5f2",
          color: "#1c1b19",
        }}
      >
        {/* India, coloured like the temperature map: cool north to warm south */}
        <svg
          width={mapW}
          height={mapH}
          viewBox={`0 0 ${w} ${h}`}
          style={{ position: "absolute", right: 24, top: 35 }}
        >
          <defs>
            <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#4575b4" />
              <stop offset=".25" stopColor="#abd9e9" />
              <stop offset=".5" stopColor="#fee090" />
              <stop offset=".75" stopColor="#f46d43" />
              <stop offset="1" stopColor="#d73027" />
            </linearGradient>
          </defs>
          <path d={d} fill="url(#fill)" stroke="#1c1b19" strokeOpacity=".85" strokeWidth="8" strokeLinejoin="round" />
        </svg>
        {/* text column */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            padding: "58px 56px",
            width: 700,
          }}
        >
          <div style={{ display: "flex", alignItems: "center" }}>
            <LogoMark size={84} idPrefix="og" />
            <div style={{ display: "flex", flexDirection: "column", marginLeft: 22 }}>
              <div style={{ display: "flex", fontSize: 44, letterSpacing: -1 }}>
                MeghDristi
              </div>
              <div style={{ display: "flex", fontSize: 20, color: "#6b6860", letterSpacing: 3, marginTop: 4 }}>
                {kicker.toUpperCase()}
              </div>
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column" }}>
            <div style={{ display: "flex", fontSize: 58, lineHeight: 1.08, letterSpacing: -1.5 }}>{title}</div>
            <div style={{ display: "flex", fontSize: 25, color: "#6b6860", marginTop: 20, lineHeight: 1.3 }}>
              {subtitle}
            </div>
          </div>
          <div style={{ display: "flex" }}>
            {chips.map((c) => (
              <div
                key={c}
                style={{
                  display: "flex",
                  fontSize: 22,
                  color: "#1c1b19",
                  padding: "9px 18px",
                  marginRight: 12,
                  borderRadius: 8,
                  border: "1.5px solid #d8d5cc",
                  background: "#ffffff",
                }}
              >
                {c}
              </div>
            ))}
          </div>
        </div>
      </div>
    ),
    { ...OG_SIZE },
  );
}
