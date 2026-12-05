import type { Metadata } from "next";
import { IBM_Plex_Mono, Outfit, Plus_Jakarta_Sans } from "next/font/google";

import "./globals.css";

const outfit = Outfit({
  subsets: ["latin"],
  weight: ["300", "400", "500", "600", "700"],
  variable: "--font-outfit",
  display: "swap",
});

const plusJakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-jakarta",
  display: "swap",
});

const ibmPlexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-ibm-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "School Ops Copilot",
  description:
    "Human-in-the-loop school operations assistant for attendance, timetables, resources, and parent communication.",
  openGraph: {
    title: "School Ops Copilot",
    description:
      "Human-in-the-loop school operations assistant for attendance, timetables, resources, and parent communication.",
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
      suppressHydrationWarning
      className={`dark ${outfit.variable} ${plusJakarta.variable} ${ibmPlexMono.variable}`}
    >
      <body className="bg-[#F6F8FA] text-[#1C252C] antialiased selection:bg-[#FBB03B]/25 dark:bg-[#182026] dark:text-[#EEF2F6] dark:selection:bg-[#FBB03B]/30">
        {children}
      </body>
    </html>
  );
}
