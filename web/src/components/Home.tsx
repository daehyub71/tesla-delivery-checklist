"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { Hero } from "@/components/Hero";
import { OfflineReady } from "@/components/OfflineReady";
import { morningStatus, openChanges } from "@/lib/picks";
import { baseDates, currentStage, daysBetween, nextItem, visibleItems } from "@/lib/plan";
import { useRecords, useToday } from "@/lib/records";
import { useMorning } from "@/lib/sync";
import { STAGES, type DateKey, type Item, type Morning, type Profile } from "@/lib/types";

const WORDS = ["", "하나", "둘", "셋", "넷", "다섯", "여섯", "일곱", "여덟", "아홉", "열"];
const CHARGER: Record<"home" | "work" | "public", string> = { home: "집", work: "회사", public: "공용" };

/** 충전기 이름을 붙인다: "집과 회사", "집, 회사, 공용". */
function joinNames(names: string[]): string {
  if (names.length !== 2) return names.join(", ");
  const closed = (names[0].charCodeAt(names[0].length - 1) - 0xac00) % 28 > 0;
  return `${names[0]}${closed ? "과" : "와"} ${names[1]}`;
}

/** 인도까지 또는 인도 뒤 남은 날. 날짜가 없으면 null. */
function countdown(dates: Partial<Record<DateKey, string>>, today: string): string | null {
  if (dates.delivered) {
    const since = daysBetween(dates.delivered, today);
    if (since === 0) return "오늘 인도받습니다";
    if (since > 0) return `인도한 지 ${since}일`;
  }
  if (dates.expected) {
    const left = daysBetween(today, dates.expected);
    if (left > 0) return `인도까지 ${left}일`;
    if (left === 0) return "오늘 인도받습니다";
    return `예상일이 ${-left}일 지났습니다`;
  }
  return null;
}

type Card = { href: string; image: string; title: string; sub: string };

/** 맥 화면 위쪽 글과 그림, 휴대폰 화면 맨 위. 다음 할 일과 단계를 보인다. */
export function Home({ items, profile, morning: builtMorning }: { items: Item[]; profile: Profile; morning: Morning }) {
  const morning = useMorning(builtMorning);
  const { records } = useRecords();
  const today = useToday();
  const visible = visibleItems(items, profile);
  const dates = baseDates(profile, records);
  const next = today ? nextItem(visible, records, dates, today) : null;
  const stageIndex = today ? STAGES.indexOf(currentStage(records, dates, visible, today)) : 0;

  let title: ReactNode;
  if (!today) title = <>인도를 <br />기다리는 중</>;
  else if (!next) title = "지금 할 일을 모두 마쳤습니다";
  else title = countdown(dates, today) ?? <>인도를 <br />기다리는 중</>;

  const siteCount = visible.filter((i) => i.inspect?.part === "인도장").length;
  const chargeItem = visible.find((i) => i.conditions?.charging);
  const chargeNames = profile.charging.map((c) => CHARGER[c]);
  const cards: Card[] = [
    {
      href: "/picks/",
      image: "tint",
      title: "틴팅 추천 한 곳",
      sub: today ? morningStatus(morning, today, openChanges(morning, records).length).text : "",
    },
    {
      href: "/day/",
      image: "arrival",
      title: "인도 당일",
      sub: siteCount > 0 ? `인도장에서 ${WORDS[siteCount] ?? siteCount} 가지 확인` : "인도 당일 확인",
    },
    {
      href: chargeItem ? `/todo/${chargeItem.id}/` : "/todo/",
      image: "charge",
      title: "충전 준비",
      sub: chargeNames.length > 0 ? `${joinNames(chargeNames)} 충전기 확인` : "충전기 확인",
    },
  ];

  const btn = "flex min-h-12 min-w-40 items-center justify-center rounded px-6 text-[15px] font-medium";
  const hasExpected = Boolean(dates.expected);

  return (
    <>
      <Hero
        image="desktop"
        phoneImage="home"
        wide="md:w-[94%]"
        tall
        title={title}
        lead={next ? `다음 할 일은 ${next.title}입니다` : undefined}
      >
        <div className="mt-7 flex gap-2.5 [&>a]:flex-1 md:[&>a]:flex-none">
          {next && (
            <Link href={`/todo/${next.id}/`} className={`${btn} bg-action text-white`}>
              지금 하기
            </Link>
          )}
          <Link href="/todo/" className={`${btn} bg-soft`}>
            전체 보기
          </Link>
        </div>

        {today && (
          <div className="mt-6 md:hidden">
            <div
              role="progressbar"
              aria-label={`8단계 중 ${stageIndex + 1}단계`}
              aria-valuemin={1}
              aria-valuemax={STAGES.length}
              aria-valuenow={stageIndex + 1}
              className="flex gap-1"
            >
              {STAGES.map((s, i) => (
                <span key={s} className={`h-1 flex-1 rounded-full ${i <= stageIndex ? "bg-ink" : "bg-line"}`} />
              ))}
            </div>
            <div className="mt-2 flex justify-between text-xs text-sub">
              <span>{STAGES[stageIndex]}</span>
              <span>8단계 중 {stageIndex + 1}단계</span>
            </div>
          </div>
        )}

        <Link
          href="/dates/"
          className="mt-6 flex min-h-14 items-center justify-between border-t border-line pt-2 md:hidden"
        >
          <span>
            <span className="block text-[15px] font-semibold">{hasExpected ? "내 날짜" : "예상 인도일 입력"}</span>
            <span className="block text-xs text-sub">{hasExpected ? "날짜가 바뀌면 여기서 고칩니다" : "날짜를 넣으면 일정이 계산됩니다"}</span>
          </span>
          <span aria-hidden className="text-sub">›</span>
        </Link>

        <Link
          href="/dates/"
          className="mt-3 hidden min-h-11 items-center text-sm text-sub underline underline-offset-4 md:inline-flex"
        >
          {hasExpected ? "내 날짜" : "예상 인도일 입력"}
        </Link>
        <OfflineReady className="mt-3" />
      </Hero>

      <section className="grid gap-4 px-6 pb-12 pt-4 md:pt-0 md:grid-cols-3 md:px-10">
        {cards.map((c) => (
          <Link key={c.title} href={c.href} className="group relative block h-[240px] overflow-hidden rounded md:h-[320px]">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/img/${c.image}.webp`} alt="" className="absolute inset-0 size-full object-cover" />
            <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-ground via-ground/85 to-transparent px-5 pb-5 pt-20">
              <p className="text-xl font-semibold">{c.title}</p>
              <p className="mt-1 text-sm text-sub">{c.sub}</p>
            </div>
          </Link>
        ))}
      </section>
    </>
  );
}
