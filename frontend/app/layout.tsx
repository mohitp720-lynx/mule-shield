import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains-mono",
  weight: ["400", "600"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "Mule Shield — Real-Time AML Detection",
  description:
    "Real-time mule account and money-laundering ring detection using Graph Neural Networks. " +
    "Built for Smart India Hackathon.",
  keywords: ["AML", "money laundering", "GNN", "graph neural network", "fraud detection", "fintech"],
  openGraph: {
    title: "Mule Shield — Real-Time AML Detection",
    description: "GNN-powered mule account detection in a live bank transaction network.",
    type: "website",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${jetbrainsMono.variable}`}>
      <body className="font-sans bg-bg-primary text-text-primary antialiased min-h-screen">
        {children}
      </body>
    </html>
  );
}
