import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Hyperion",
  description: "Playstyle-first game recommendations from your Steam library.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-background text-foreground antialiased">{children}</body>
    </html>
  );
}
