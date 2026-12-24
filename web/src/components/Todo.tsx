"use client";

import Link from "next/link";
import { Hero } from "@/components/Hero";
import { baseDates, dueLabel, isDone, stageProgress, visibleItems } from "@/lib/plan";
import { useRecords, useToday } from "@/lib/records";
import type { Item, Profile } from "@/lib/types";
import { Picture } from "./Picture";

/** 할 일 목록. 조건에 맞는 항목만 단계별로 보이고, 체크 버튼으로 완료를 바꾼다. */
export function Todo({ items, profile }: { items: Item[]; profile: Profile }) {
  const { records, toggle } = useRecords();
  const today = useToday();
  const visible = visibleItems(items, profile);
  const dates = baseDates(profile, records);
  const progress = stageProgress(visible, records);
  const total = visible.length;
  const doneTotal = visible.filter((i) => isDone(i, records)).length;
  const isStageDone = (p: { items: Item[]; done: number }) => p.items.length > 0 && p.done === p.items.length;
  const doneStages = progress.filter(isStageDone).length;

  return (
    <>
      <Hero
        image="list"
        title="할 일"
        lead={`${total}개 중 ${doneTotal}개를 마쳤습니다`}
      >
        <div
          role="progressbar"
          aria-label={`8단계 중 ${doneStages}단계 완료`}
          aria-valuemin={0}
          aria-valuemax={progress.length}
          aria-valuenow={doneStages}
          className="mt-6 flex max-w-[300px] gap-1"
        >
          {progress.map((p) => (
            <span key={p.stage} className={`h-1 flex-1 rounded-full ${isStageDone(p) ? "bg-ink" : "bg-line"}`} />
          ))}
        </div>
      </Hero>

      <div className="grid gap-x-12 px-6 pb-8 md:grid-cols-2 md:px-14">
        {progress
          .filter((p) => p.items.length > 0)
          .map((p) => {
            const rows = p.items.filter((i) => !i.inspect);
            const inspects = p.items.filter((i) => i.inspect);
            return (
              <section key={p.stage} className="mt-6" aria-labelledby={`stage-${p.stage}`}>
                <div className="flex items-baseline justify-between">
                  <h2 id={`stage-${p.stage}`} className="text-lg font-semibold">
                    {p.stage}
                  </h2>
                  <span className="text-sm text-sub">
                    {p.items.length}개 중 {p.done}개 완료
                  </span>
                </div>
                <ul className="mt-2">
                  {rows.map((item) => {
                    const done = isDone(item, records);
                    const label = today ? dueLabel(item, dates, today) : null;
                    const overdue = !done && Boolean(label?.includes("지남"));
                    const meta = label && !done ? `${item.importance} · ${label}` : item.importance;
                    return (
                      <li key={item.id} className="flex items-center gap-1 border-b border-line py-1">
                        <button
                          type="button"
                          aria-pressed={done}
                          aria-label={`${item.title} 완료`}
                          onClick={() => toggle(item)}
                          className="-ml-2 flex min-h-11 min-w-11 shrink-0 items-center justify-center"
                        >
                          <span
                            aria-hidden
                            className={`grid size-6 place-items-center rounded-full border-2 ${
                              done ? "border-action bg-action" : "border-sub"
                            }`}
                          >
                            {done && (
                              <svg viewBox="0 0 24 24" className="size-4 fill-none stroke-white stroke-[3]">
                                <path d="M5 12.5l4.5 4.5L19 7.5" strokeLinecap="round" strokeLinejoin="round" />
                              </svg>
                            )}
                          </span>
                        </button>
                        <Link href={`/todo/${item.id}/`} className="flex min-w-0 flex-1 items-center gap-4 py-1.5">
                          <span className="min-w-0 flex-1">
                            <span className={`block font-semibold ${done ? "text-sub" : ""}`}>{item.title}</span>
                            <span className={`block text-sm ${overdue ? "text-bad" : "text-sub"}`}>{meta}</span>
                          </span>
                          {item.image && (
                            <Picture name={item.image} className={`h-16 w-24 shrink-0 rounded ${done ? "opacity-50" : ""}`} />
                          )}
                        </Link>
                      </li>
                    );
                  })}
                  {inspects.length > 0 && (
                    <li className="border-b border-line">
                      <Link href="/day/" className="flex min-h-11 items-center justify-between py-2.5 font-semibold">
                        인도 당일 확인 {inspects.length}개
                        <span aria-hidden className="text-sub">›</span>
                      </Link>
                      {inspects.some((i) => i.image) && (
                        <ul className="grid grid-cols-3 gap-x-3 gap-y-4 pb-5 pt-1 sm:grid-cols-4">
                          {inspects.map((i) => (
                            <li key={i.id}>
                              <Link href={`/todo/${i.id}/`} className="block">
                                {i.image && (
                                  <Picture
                                    name={i.image}
                                    className={`aspect-[3/2] w-full rounded ${isDone(i, records) ? "opacity-50" : ""}`}
                                  />
                                )}
                                <span className="mt-1.5 block text-xs text-sub">{i.title}</span>
                              </Link>
                            </li>
                          ))}
                        </ul>
                      )}
                    </li>
                  )}
                </ul>
              </section>
            );
          })}
      </div>
    </>
  );
}
