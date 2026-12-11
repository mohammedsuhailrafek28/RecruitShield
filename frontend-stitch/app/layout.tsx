import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "RECRUITSHIELD — The Architecture of Uncertainty",
  description: "Evidence-grounded recruitment fraud investigation: independent verification of company, vacancy, recruiter identity and authorization.",
};

export const viewport: Viewport = { themeColor: "#F6F4EF" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-light-surface font-body text-light-on-surface antialiased">{children}</body>
    </html>
  );
}
