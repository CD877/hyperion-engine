import type { Metadata } from "next";
import { AccountShell } from "@/components/account-shell";
import "./globals.css";
export const metadata: Metadata = {
  title: "Hyperion",
  description: "Choose from your connected gaming history and preferences.",
};
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-background text-foreground antialiased">
        <AccountShell>{children}</AccountShell>
      </body>
    </html>
  );
}
