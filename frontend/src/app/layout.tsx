import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DataPilot AI — Relational Database Analyst",
  description: "Dynamic schema-aware multi-agent SQL analyst for Supabase, PostgreSQL, and SQL Server",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#f5f9ff] text-slate-900 antialiased">{children}</body>
    </html>
  );
}
