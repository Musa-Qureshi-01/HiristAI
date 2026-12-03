import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";

const geistSans = localFont({
  src: "./fonts/GeistVF.woff",
  variable: "--font-geist-sans",
});
const geistMono = localFont({
  src: "./fonts/GeistMonoVF.woff",
  variable: "--font-geist-mono",
});
const calSans = localFont({
  src: "./fonts/CalSans.woff2",
  variable: "--font-cal-sans",
  display: "swap",
});

export const metadata: Metadata = {
  title: "HiristAI — A clearer path through your job search",
  description:
    "We’re building one workspace to discover relevant jobs, prepare tailored applications, and keep your job search organized.",
  openGraph: {
    title: "HiristAI — Find the right roles. Apply with confidence.",
    description:
      "A clearer path through your job search. Discover what we’re building.",
    type: "website",
    locale: "en_IN",
  },
  twitter: {
    card: "summary_large_image",
    title: "HiristAI",
    description: "Find the right roles. Apply with confidence.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  // Browser extensions add attributes before hydration; tolerate them only at the document roots.
  return (
    <html lang="en" suppressHydrationWarning>
      <body
        className={`${geistSans.variable} ${geistMono.variable} ${calSans.variable}`}
        suppressHydrationWarning
      >
        {children}
      </body>
    </html>
  );
}
