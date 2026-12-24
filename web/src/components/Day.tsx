"use client";

import { useRef, useState, type KeyboardEvent } from "react";
import { useRecords } from "@/lib/records";
import type { Item, Part } from "@/lib/types";
import { Photos } from "./Photos";
import { Picture } from "./Picture";

const PARTS: Part[] = ["인도장", "업체"];
const PART_TITLE: Record<Part, string> = { 인도장: "인도장에서", 업체: "틴팅 업체에서" };
const PART_NOTE: Record<Part, string> = {
  인도장: "작은 흠은 업체가 찾습니다. 이것만 보고 출발하세요",
  업체: "검수가 끝난 뒤에 시공을 시작하게 하세요",
};
const PART_ALERT: Record<Part, string> = {
  인도장: "앱에서 수락하기 전에 현장 직원에게 말하세요",
  업체: "시공을 멈추고 인도 다음 날 밤 11시 59분까지 테슬라 앱에 접수하세요",
};

type Row = { item: Item; part: Part; order: number; look: string };

/** 인도 당일 점검. 인도장에서 볼 것과 틴팅 업체에 맡길 것을 나눠 보인다. */
export function Day({ items }: { items: Item[] }) {
  const { records, mark } = useRecords();
  const [part, setPart] = useState<Part>("인도장");
  const [openId, setOpenId] = useState<string | null>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const rows: Row[] = items.flatMap((item) =>
    item.inspect ? [{ item, part: item.inspect.part, order: item.inspect.order, look: item.inspect.look }] : [],
  );
  const current = rows.filter((r) => r.part === part).sort((a, b) => a.order - b.order);
  const done = current.filter((r) => records.marks[r.item.id]).length;
  const abnormal = current.filter((r) => records.marks[r.item.id] === "이상").length;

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
      <div role="tablist" aria-label="확인하는 곳" className="flex gap-2">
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
              {PART_TITLE[p]}
            </button>
          );
        })}
      </div>

      <div
        role="tabpanel"
        id="day-panel"
        aria-labelledby={`day-tab-${PARTS.indexOf(part)}`}
        className="mt-6 md:mt-8"
      >
        <div>
          <h1 className="text-[34px] font-semibold leading-tight tracking-tight md:text-[54px]">{PART_TITLE[part]}</h1>
          <p className="mt-2 text-sub">
            {PART_NOTE[part]}
          </p>
          <p className="mt-1 text-sm text-sub">{`${done} / ${current.length} 완료`}</p>

          <ol className="mt-6 divide-y divide-line border-y border-line">
            {current.map((r) => {
              const m = records.marks[r.item.id];
              const open = openId === r.item.id;
              return (
                <li key={r.item.id} className="py-3">
                  <div className="flex items-center justify-between gap-4">
                    {r.item.image && !open && (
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
                        {r.look} <span className="ml-1 underline underline-offset-4">{open ? "접기" : r.item.photos ? `방법과 사진 ${r.item.photos.length}장` : "방법"}</span>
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
                    <div id={`how-${r.item.id}`} className={`mt-2 grid gap-4 ${r.item.photos ? "" : "sm:grid-cols-[240px_minmax(0,1fr)]"}`}>
                      {r.item.image && !r.item.photos && <Picture name={r.item.image} eager className="aspect-[3/2] w-full rounded" />}
                      <ul className="list-disc space-y-1 pl-5 text-sm">
                        {r.item.how.map((h) => (
                          <li key={h}>{h}</li>
                        ))}
                      </ul>
                      {r.item.photos && <Photos photos={r.item.photos} />}
                    </div>
                  )}
                </li>
              );
            })}
          </ol>

          {abnormal > 0 && (
            <p role="status" className="mt-6 font-semibold text-bad">
              {`이상 ${abnormal}곳. ${PART_ALERT[part]}`}
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
