"use client";

import Link from "next/link";
import { baseDates, dueDate, dueLabel, isDone } from "@/lib/plan";
import { useRecords, useToday } from "@/lib/records";
import type { Item, Profile } from "@/lib/types";
import { Photos } from "./Photos";
import { Picture } from "./Picture";

/** 항목 하나의 자세한 화면. 왜, 하는 방법, 준비물, 기한, 근거, 완료 버튼. */
export function ItemDetail({ item, profile }: { item: Item; profile: Profile }) {
  const { records, toggle } = useRecords();
  const today = useToday();
  const dates = baseDates(profile, records);
  const done = isDone(item, records);
  const due = item.due ? dueDate(item, dates) : null;
  const label = today && item.due && due ? dueLabel(item, dates, today) : null;
  const overdue = Boolean(label?.includes("지남"));
  const btn = "flex min-h-11 items-center justify-center bg-action px-6 text-[15px] font-medium text-white";

  return (
    <article className="px-6 pb-10 pt-8 md:px-14 md:pt-[120px]">
      <Link href="/todo/" className="inline-flex min-h-11 items-center text-sm text-sub underline underline-offset-4">
        할 일 목록
      </Link>
      <div className={item.image ? "md:grid md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] md:gap-14" : ""}>
        {item.image && (
          <figure className="mt-3 md:order-last md:mt-4">
            <Picture name={item.image} eager className="aspect-[3/2] w-full rounded" />
            <figcaption className="mt-2 text-xs text-sub">이해를 돕는 그림입니다. 실제 차와 다를 수 있습니다</figcaption>
          </figure>
        )}
        <div>
          <p className="mt-4 text-sm text-sub">{item.stage}</p>
          <h1 className="mt-1 text-3xl font-semibold leading-tight md:text-[40px]">{item.title}</h1>
          <p className="mt-4 max-w-2xl text-sub">{item.why}</p>

          <section className="mt-8 max-w-2xl">
            <h2 className="text-lg font-semibold">하는 방법</h2>
            <ol aria-label="하는 방법" className="mt-2 list-decimal space-y-1.5 pl-5">
              {item.how.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>
          </section>

          {item.photos && (
            <section className="mt-8">
              <h2 className="mb-3 text-lg font-semibold">실제 사진</h2>
              <Photos photos={item.photos} />
            </section>
          )}

          {item.prepare && item.prepare.length > 0 && (
            <section className="mt-8 max-w-2xl">
              <h2 className="text-lg font-semibold">준비물</h2>
              <ul className="mt-2 list-disc space-y-1.5 pl-5">
                {item.prepare.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </section>
          )}

          {item.due && (
            <section className="mt-8 max-w-2xl">
              <h2 className="text-lg font-semibold">기한</h2>
              {due ? (
                <p className="mt-2">{due}</p>
              ) : (
                <p className="mt-2 text-sub">
                  기준 날짜를 넣으면 정해집니다. <Link href="/dates/" className="inline-flex min-h-11 items-center underline">내 날짜</Link>
                </p>
              )}
              {label && <p className={`mt-1 text-sm ${overdue ? "text-bad" : "text-sub"}`}>{label}</p>}
            </section>
          )}

          <section className="mt-8 max-w-2xl">
            <h2 className="text-lg font-semibold">근거 · {item.basis}</h2>
            <ul className="mt-1">
              {item.sources.map((s) => (
                <li key={`${s.url}-${s.checkedAt}`}>
                  <a href={s.url} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center underline underline-offset-4">
                    {s.name}
                  </a>
                  <span className="text-sm text-sub"> · 확인 {s.checkedAt}</span>
                </li>
              ))}
            </ul>
          </section>

          <div className="mt-10 flex flex-wrap gap-3">
            {item.link && (
              <Link href={`/picks/#${item.link}`} className="flex min-h-11 items-center justify-center bg-soft px-6 text-[15px] font-medium">
                추천 보기
              </Link>
            )}
            {item.inspect ? (
              <Link href="/day/" className={btn}>
                인도 당일 확인하러 가기
              </Link>
            ) : (
              <button type="button" onClick={() => toggle(item)} className={btn}>
                {done ? "완료 취소" : "완료로 표시"}
              </button>
            )}
          </div>
        </div>
      </div>
    </article>
  );
}
