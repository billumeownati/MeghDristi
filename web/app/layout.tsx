import type { Metadata, Viewport } from "next";
import { IBM_Plex_Sans_Devanagari, Public_Sans, Source_Serif_4 } from "next/font/google";
import { THEME_SCRIPT } from "@/components/theme";
import "./globals.css";

const publicSans = Public_Sans({
  variable: "--font-public",
  subsets: ["latin"],
});

// The Hindi name under the logo, drawn in the matching Devanagari face.
const plexDevanagari = IBM_Plex_Sans_Devanagari({
  variable: "--font-plex-deva",
  subsets: ["devanagari"],
  weight: ["500"],
});

// Headings and long-form text on the research page.
const sourceSerif = Source_Serif_4({
  variable: "--font-source-serif",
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
  // The site is also served from the Vercel domain: point search engines at this one.
  alternates: { canonical: "./" },
  // Link previews (WhatsApp, Telegram, Slack, X, LinkedIn, iMessage ...) use the generated opengraph-image of
  // each route.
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
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#fffdf8" },
    { media: "(prefers-color-scheme: dark)", color: "#17181b" },
  ],
  colorScheme: "light dark",
  viewportFit: "cover",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${publicSans.variable} ${plexDevanagari.variable} ${sourceSerif.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
