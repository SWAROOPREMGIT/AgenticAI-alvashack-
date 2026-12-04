import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "School Ops Copilot",
  description:
    "Human-in-the-loop school operations assistant for attendance, timetables, resources, and parent communication.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
