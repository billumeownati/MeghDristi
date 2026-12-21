import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const SITE = "https://meghdristi.debz.in";
const DESCRIPTION =
  "Experimental research product: ML-corrected 7-day weather forecasts, extreme-weather risk and climate trends for India.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: { default: "MeghDristi · India weather & extreme-risk map", template: "%s · MeghDristi" },
  description: DESCRIPTION,
  applicationName: "MeghDristi",
  // Link previews (WhatsApp, Telegram, Slack, X, LinkedIn, iMessage ...) use the generated opengraph-image of
  // each route. Search engines stay away until real forecasts are live (remove `robots` at launch).
  openGraph: {
    type: "website",
    siteName: "MeghDristi",
    title: "MeghDristi · India weather & extreme-risk map",
    description: DESCRIPTION,
    url: "/",
    locale: "en_IN",
  },
  twitter: {
    card: "summary_large_image",
    title: "MeghDristi · India weather & extreme-risk map",
    description: DESCRIPTION,
  },
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  themeColor: "#070d3a",
  colorScheme: "dark",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
