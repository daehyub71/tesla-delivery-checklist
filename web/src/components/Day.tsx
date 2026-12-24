"use client";

import { useRef, useState, type KeyboardEvent } from "react";
import { useRecords } from "@/lib/records";
import type { Item, Part } from "@/lib/types";
import { Picture } from "./Picture";

const PARTS: Part[] = ["외관", "실내", "서류"];

// 차 그림(public/img/inspect.webp, 900x1350) 위 번호 자리. 그림 상자 기준 % (위, 왼쪽). 순서는 외관 번호 1~5.
const SPOTS: { top: string; left: string }[] = [
  { top: "20%", left: "50%" }, // 1 앞 범퍼·보닛
  { top: "31%", left: "50%" }, // 2 앞유리
  { top: "48%", left: "30%" }, // 3 운전석 쪽 문
  { top: "48%", left: "70%" }, // 4 조수석 쪽 문
  { top: "78%", left: "50%" }, // 5 트렁크
];

const PART_TITLE: Record<Part, string> = { 외관: "외관 확인", 실내: "실내 확인", 서류: "서류 확인" };

type Row = { item: Item; part: Part; order: number; look: string };

/** 인도 당일 점검. 외관은 차 그림 위 번호를 따라 확인한다. */
export function Day({ items }: { items: Item[] }) {
  const { records, mark } = useRecords();
  const [part, setPart] = useState<Part>("외관");
  const [openId, setOpenId] = useState<string | null>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const rows: Row[] = items.flatMap((item) =>
    item.inspect ? [{ item, part: item.inspect.part, order: item.inspect.order, look: item.inspect.look }] : [],
  );
  const current = rows.filter((r) => r.part === part).sort((a, b) => a.order - b.order);
  const done = current.filter((r) => records.marks[r.item.id]).length;
  const abnormal = rows.filter((r) => records.marks[r.item.id] === "이상").length;

  function onTabKey(e: KeyboardEvent<HTMLButtonElement>, index: number) {
    const n = PARTS.length;
    let next: number | null = null;
    if (e.key === "ArrowRight") next = (index + 1) % n;
    else if (e.key === "ArrowLeft") next = (index - 1 + n) % n;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = n - 1;
    if (next === null) return;
    e.preventDefault();
    setPart(PARTS[next]);
    tabRefs.current[next]?.focus();
  }

  return (
    <section className="px-6 pt-8 md:px-14 md:pt-[120px]">
      <div role="tablist" aria-label="점검 종류" className="flex gap-2">
        {PARTS.map((p, i) => {
          const selected = p === part;
          return (
            <button
              key={p}
              ref={(el) => {
                tabRefs.current[i] = el;
              }}
              type="button"
              role="tab"
              id={`day-tab-${i}`}
              aria-selected={selected}
              aria-controls="day-panel"
              tabIndex={selected ? 0 : -1}
              onClick={() => setPart(p)}
              onKeyDown={(e) => onTabKey(e, i)}
              className={`min-h-11 rounded px-4 text-sm font-semibold ${
                selected ? "bg-ink text-white" : "bg-soft text-ink"
              }`}
            >
              {p}
            </button>
          );
        })}
      </div>

      <div
        role="tabpanel"
        id="day-panel"
        aria-labelledby={`day-tab-${PARTS.indexOf(part)}`}
        className={`mt-6 flex flex-col md:mt-8 md:grid md:items-start md:gap-12 ${part === "외관" ? "md:grid-cols-2" : ""}`}
      >
        <div>
          <h1 className="text-[34px] font-semibold leading-tight tracking-tight md:text-[54px]">{PART_TITLE[part]}</h1>
          <p className="mt-2 text-sub">
            {part === "외관" ? `번호를 따라 한 바퀴, ${done} / ${current.length} 완료` : `${done} / ${current.length} 완료`}
          </p>

          <ol className="mt-6 divide-y divide-line border-y border-line">
            {current.map((r) => {
              const m = records.marks[r.item.id];
              const open = openId === r.item.id;
              return (
                <li key={r.item.id} className="py-3">
                  <div className="flex items-center justify-between gap-4">
                    {part !== "외관" && r.item.image && !open && (
                      <Picture name={r.item.image} className="h-16 w-24 shrink-0 rounded max-sm:hidden" />
                    )}
                    <button
                      type="button"
                      aria-expanded={open}
                      aria-controls={`how-${r.item.id}`}
                      onClick={() => setOpenId(open ? null : r.item.id)}
                      className="min-h-11 flex-1 text-left"
                    >
                      <span className="block font-semibold">{`${r.order}. ${r.item.title}`}</span>
                      <span className="block text-sm text-sub">
                        {r.look} <span className="ml-1 underline underline-offset-4">{open ? "접기" : "방법"}</span>
                      </span>
                    </button>
                    <div className="flex shrink-0 gap-2">
                      <button
                        type="button"
                        aria-pressed={m === "이상"}
                        onClick={() => mark(r.item.id, "이상")}
                        className={`min-h-11 min-w-14 rounded border px-3 text-sm font-semibold ${
                          m === "이상" ? "border-bad bg-bad text-white" : "border-sub bg-card"
                        }`}
                      >
                        이상
                      </button>
                      <button
                        type="button"
                        aria-pressed={m === "정상"}
                        onClick={() => mark(r.item.id, "정상")}
                        className={`min-h-11 min-w-14 rounded border px-3 text-sm font-semibold ${
                          m === "정상" ? "border-action bg-action text-white" : "border-sub bg-card"
                        }`}
                      >
                        정상
                      </button>
                    </div>
                  </div>
                  {open && (
                    <div id={`how-${r.item.id}`} className="mt-2 grid gap-4 sm:grid-cols-[240px_minmax(0,1fr)]">
                      {r.item.image && <Picture name={r.item.image} eager className="aspect-[3/2] w-full rounded" />}
                      <ul className="list-disc space-y-1 pl-5 text-sm">
                        {r.item.how.map((h) => (
                          <li key={h}>{h}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </li>
              );
            })}
          </ol>

          {abnormal > 0 && (
            <p role="status" className="mt-6 font-semibold text-bad">
              {`이상 ${abnormal}곳. 수락하기 전에 사진과 함께 앱에 접수하세요`}
            </p>
          )}
        </div>

        {part === "외관" && (
          <div className="relative mx-auto -my-6 aspect-[2/3] w-full max-w-[300px] max-md:order-first md:-mt-24 md:max-w-[440px]">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/img/inspect.webp" alt="" className="absolute inset-0 size-full object-contain [mask-image:radial-gradient(closest-side,black_72%,transparent)]" />
            {current.map((r) => {
              const spot = SPOTS[r.order - 1];
              if (!spot) return null;
              const m = records.marks[r.item.id];
              const color = m === "이상" ? "bg-bad" : m === "정상" ? "bg-action" : "bg-sub";
              return (
                <span
                  key={r.item.id}
                  aria-hidden="true"
                  className={`absolute grid size-8 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border-2 border-white text-sm font-semibold text-white ${color}`}
                  style={{ top: spot.top, left: spot.left }}
                >
                  {r.order}
                </span>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
