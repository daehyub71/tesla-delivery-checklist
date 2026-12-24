"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const MENU = [
  { href: "/", label: "홈", icon: "M4 11 12 4l8 7v9h-5v-6H9v6H4z" },
  { href: "/todo/", label: "할 일", icon: "M9 6h11M9 12h11M9 18h11M4 6h1M4 12h1M4 18h1" },
  { href: "/picks/", label: "추천", icon: "M5 8h14l-1 12H6zM9 8V6a3 3 0 0 1 6 0v2" },
  { href: "/day/", label: "인도 당일", icon: "M4 13l2-6h12l2 6v5H4zM4 13h16M7 18v2M17 18v2" },
  { href: "/rules/", label: "제도", icon: "M6 3h8l4 4v14H6zM9 11h6M9 15h6" },
];

const isHere = (path: string, href: string) => (href === "/" ? path === "/" : path.startsWith(href.slice(0, -1)));

/** 맥은 위쪽 메뉴, 휴대폰은 아래쪽 메뉴. */
export function Nav() {
  const path = usePathname() ?? "/";
  return (
    <>
      <header className="absolute inset-x-0 top-0 z-20 hidden h-[74px] items-center justify-between px-10 md:flex">
        <Link href="/" className="flex min-h-11 items-center font-semibold">
          인도 체크리스트
        </Link>
        <nav aria-label="주 메뉴" className="flex text-sm font-medium">
          {MENU.slice(1).map((m) => (
            <Link
              key={m.href}
              href={m.href}
              aria-current={isHere(path, m.href) ? "page" : undefined}
              className="flex min-h-11 items-center border-b-2 border-transparent px-3.5 aria-[current]:border-ink"
            >
              {m.label}
            </Link>
          ))}
        </nav>
      </header>
      <nav
        aria-label="아래 메뉴"
        className="fixed inset-x-0 bottom-0 z-30 flex border-t border-line bg-ground pb-[env(safe-area-inset-bottom)] md:hidden"
      >
        {MENU.map((m) => (
          <Link
            key={m.href}
            href={m.href}
            aria-current={isHere(path, m.href) ? "page" : undefined}
            className="flex min-h-14 flex-1 flex-col items-center justify-center gap-1 text-xs text-sub aria-[current]:font-semibold aria-[current]:text-ink"
          >
            <svg aria-hidden viewBox="0 0 24 24" className="size-5 fill-none stroke-current stroke-[1.7]">
              <path d={m.icon} strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            {m.label}
          </Link>
        ))}
      </nav>
    </>
  );
}
