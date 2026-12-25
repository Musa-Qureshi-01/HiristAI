import type { Metadata } from "next";
import localFont from "next/font/local";
import { Newsreader, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

const editorialSerif = Newsreader({
  subsets: ["latin"],
  style: ["normal", "italic"],
  variable: "--font-editorial-serif",
  display: "swap",
});

const bodySans = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-body-sans",
  display: "swap",
});

const geistMono = localFont({
  src: "./fonts/GeistMonoVF.woff",
  variable: "--font-geist-mono",
});

export const metadata: Metadata = {
  title: "HiristAI",
  description:
    "Discover verified openings globally, understand why a role fits, and prepare evidence-grounded applications under your control.",
  icons: {
    icon: [{ url: "/icon.svg", type: "image/svg+xml" }],
  },
  openGraph: {
    title: "HiristAI — Clarity in every application",
    description:
      "One warm, controlled workspace for job discovery, intelligence, and application preparation.",
    type: "website",
    locale: "en_IN",
  },
  twitter: {
    card: "summary_large_image",
    title: "HiristAI",
    description: "Clarity in every application.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${editorialSerif.variable} ${bodySans.variable} ${geistMono.variable}`}
      suppressHydrationWarning
    >
      <body suppressHydrationWarning>{children}</body>
    </html>
  );
}
