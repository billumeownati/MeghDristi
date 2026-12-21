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
          background: "linear-gradient(135deg, #0b1560 0%, #070d3a 45%, #040719 100%)",
          color: "#ffffff",
        }}
      >
        {/* soft glows */}
        <div
          style={{
            position: "absolute",
            right: -120,
            top: -160,
            width: 760,
            height: 760,
            borderRadius: 760,
            background: "radial-gradient(circle, rgba(56,189,248,0.34) 0%, rgba(56,189,248,0) 68%)",
            display: "flex",
          }}
        />
        <div
          style={{
            position: "absolute",
            left: -200,
            bottom: -300,
            width: 700,
            height: 700,
            borderRadius: 700,
            background: "radial-gradient(circle, rgba(99,102,241,0.30) 0%, rgba(99,102,241,0) 70%)",
            display: "flex",
          }}
        />
        {/* India, coloured like the temperature map: cool north to warm south */}
        <svg
          width={mapW}
          height={mapH}
          viewBox={`0 0 ${w} ${h}`}
          style={{ position: "absolute", right: 24, top: 35 }}
        >
          <defs>
            <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#3f8fc9" />
              <stop offset=".3" stopColor="#8fd1d6" />
              <stop offset=".55" stopColor="#f3f0b0" />
              <stop offset=".8" stopColor="#f6b95b" />
              <stop offset="1" stopColor="#e8693a" />
            </linearGradient>
          </defs>
          <path d={d} fill="url(#fill)" fillOpacity=".92" stroke="#ffffff" strokeOpacity=".7" strokeWidth="9" strokeLinejoin="round" />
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
                Megh<span style={{ color: "#7dd3fc" }}>Dristi</span>
              </div>
              <div style={{ display: "flex", fontSize: 20, color: "#9fb0d8", letterSpacing: 4, marginTop: 4 }}>
                {kicker.toUpperCase()}
              </div>
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column" }}>
            <div style={{ display: "flex", fontSize: 58, lineHeight: 1.08, letterSpacing: -1.5 }}>{title}</div>
            <div style={{ display: "flex", fontSize: 25, color: "#b7c4e6", marginTop: 20, lineHeight: 1.3 }}>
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
                  color: "#dbe6ff",
                  padding: "9px 20px",
                  marginRight: 14,
                  borderRadius: 999,
                  border: "1.5px solid rgba(165,190,255,0.38)",
                  background: "rgba(255,255,255,0.07)",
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
