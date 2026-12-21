import type { Metadata, Viewport } from "next";
import { Inter, Source_Serif_4 } from "next/font/google";
import { THEME_SCRIPT } from "@/components/theme";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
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
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#121416" },
  ],
  colorScheme: "light dark",
  viewportFit: "cover",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${inter.variable} ${sourceSerif.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
