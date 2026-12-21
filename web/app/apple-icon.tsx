import { ImageResponse } from "next/og";
import { LogoMark } from "@/components/Logo";

export const size = { width: 180, height: 180 };
export const contentType = "image/png";

export default function AppleIcon() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          background: "linear-gradient(135deg, #1d2a9c 0%, #070d3a 100%)",
        }}
      >
        <LogoMark size={170} tile={false} idPrefix="ai" />
      </div>
    ),
    { ...size },
  );
}
