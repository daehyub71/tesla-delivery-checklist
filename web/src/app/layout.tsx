import type { Metadata } from "next";
import { Noto_Sans_KR } from "next/font/google";
import type { ReactNode } from "react";
import { Nav } from "@/components/Nav";
import { SyncBar } from "@/components/SyncBar";
import "./globals.css";

const noto = Noto_Sans_KR({ weight: ["400", "500", "600"], subsets: ["latin"], variable: "--font-noto" });

export const metadata: Metadata = {
  title: "인도 체크리스트",
  description: "계약부터 인도 뒤 1년까지 챙기는 개인용 체크리스트",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ko" className={noto.variable}>
      <body className="font-sans antialiased">
        <Nav />
        <SyncBar />
        <main className="mx-auto max-w-[1280px] pb-24 md:pb-16">{children}</main>
      </body>
    </html>
  );
}
