"use client";

import { useCallback, useEffect, useRef, useState, type ChangeEvent, type KeyboardEvent } from "react";
import { NOTE_MAX } from "@/lib/entries";
import { useRecords } from "@/lib/records";
import type { Item, Part } from "@/lib/types";
import { OfflineReady } from "./OfflineReady";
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

/** 메모를 입력을 멈춘 뒤 이 시간(밀리초) 지나면 저장한다 */
const NOTE_WAIT_MS = 600;

/** 저장과 같은 규칙으로 메모를 다듬는다 */
const tidy = (text: string): string => text.trim().slice(0, NOTE_MAX);

/** 「이상」 줄 아래의 메모 칸. 입력을 멈추거나, 떠나거나, 숨길 때 저장한다. */
function Note({ id, saved, onSave }: { id: string; saved: string; onSave: (id: string, text: string) => void }) {
  const [text, setText] = useState(saved);
  // 마지막으로 저장했거나 받은 값. 저장한 뒤 돌아온 같은 값으로 쓰던 글을 바꾸지 않게 한다.
  const known = useRef(saved);
  // 저장하지 않은 글이 있는지, 그리고 그 글
  const dirty = useRef(false);
  const latest = useRef(saved);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // 바깥(다른 탭·서버)에서 값이 바뀌면 편집 중이 아닐 때만 따른다
  useEffect(() => {
    if (saved === known.current) return;
    known.current = saved;
    if (!dirty.current) {
      latest.current = saved;
      setText(saved);
    }
  }, [saved]);

  const flush = useCallback(() => {
    if (timer.current !== null) {
      clearTimeout(timer.current);
      timer.current = null;
    }
    if (!dirty.current) return;
    dirty.current = false;
    const next = tidy(latest.current);
    known.current = next;
    onSave(id, next);
  }, [id, onSave]);

  // 숨겨지거나 떠날 때 남은 글을 저장한다
  useEffect(() => {
    const onHidden = () => {
      if (document.visibilityState === "hidden") flush();
    };
    window.addEventListener("pagehide", flush);
    document.addEventListener("visibilitychange", onHidden);
    return () => {
      window.removeEventListener("pagehide", flush);
      document.removeEventListener("visibilitychange", onHidden);
      flush();
    };
  }, [flush]);

  function onInput(e: ChangeEvent<HTMLTextAreaElement>) {
    // 조합 중인 글을 그대로 둔다. 다듬은 값으로 되돌리지 않는다.
    setText(e.target.value);
    latest.current = e.target.value;
    dirty.current = true;
    if (timer.current !== null) clearTimeout(timer.current);
    timer.current = setTimeout(flush, NOTE_WAIT_MS);
  }

  return (
    <div className="mt-2">
      <label htmlFor={`note-${id}`} className="block text-sm text-sub">
        메모
      </label>
      <textarea
        id={`note-${id}`}
        rows={2}
        maxLength={NOTE_MAX}
        value={text}
        placeholder="어디에 어떤 흠이 있는지"
        onChange={onInput}
        onBlur={flush}
        className="mt-1 w-full rounded border border-sub bg-card px-3 py-2 text-base"
      />
    </div>
  );
}

/** 인도 당일 점검. 인도장에서 볼 것과 틴팅 업체에 맡길 것을 나눠 보인다. */
export function Day({ items }: { items: Item[] }) {
  const { records, mark, setNote } = useRecords();
  const [part, setPart] = useState<Part>("인도장");
  const [openId, setOpenId] = useState<string | null>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const rows: Row[] = items.flatMap((item) =>
    item.inspect ? [{ item, part: item.inspect.part, order: item.inspect.order, look: item.inspect.look }] : [],
  );
  const current = rows.filter((r) => r.part === part).sort((a, b) => a.order - b.order);
  const done = current.filter((r) => records.marks[r.item.id]).length;
  const abnormalRows = current.filter((r) => records.marks[r.item.id] === "이상");
  const abnormal = abnormalRows.length;
  const allDone = current.length > 0 && done === current.length;
  // 복사할 글: 「[인도장에서] 이상 2곳」 아래에 번호, 제목, 메모
  const clip = [
    `[${PART_TITLE[part]}] 이상 ${abnormal}곳`,
    ...abnormalRows.map((r) => {
      const note = records.notes[r.item.id];
      return `${r.order}. ${r.item.title}${note ? `: ${note}` : ""}`;
    }),
  ].join("\n");
  const [copied, setCopied] = useState<{ text: string; ok: boolean } | null>(null);

  async function copyClip() {
    try {
      await navigator.clipboard.writeText(clip);
      setCopied({ text: clip, ok: true });
    } catch {
      setCopied({ text: clip, ok: false });
    }
  }
  // 표시나 메모가 바뀌면 복사 결과 글을 치운다
  const copyLabel = copied && copied.text === clip ? (copied.ok ? "복사했습니다" : "복사하지 못했습니다") : "내용 복사";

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
          <OfflineReady className="mt-1" />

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
                  {m === "이상" && <Note id={r.item.id} saved={records.notes[r.item.id] ?? ""} onSave={setNote} />}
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

          {abnormal > 0 && !allDone && (
            <p role="status" className="mt-6 font-semibold text-bad">
              {`이상 ${abnormal}곳. ${PART_ALERT[part]}`}
            </p>
          )}

          {allDone && (
            <section className="mt-8 border-t border-line pt-6">
              <h2 className="text-xl font-semibold">확인을 마쳤습니다</h2>
              {abnormal === 0 ? (
                <p className="mt-2 text-sub">{`${current.length}곳 모두 정상입니다`}</p>
              ) : (
                <>
                  <p className="mt-2 font-semibold text-bad">{`이상 ${abnormal}곳`}</p>
                  <ol aria-label="이상 목록" className="mt-2 space-y-2">
                    {abnormalRows.map((r) => (
                      <li key={r.item.id}>
                        <span className="block font-semibold">{`${r.order}. ${r.item.title}`}</span>
                        {records.notes[r.item.id] && (
                          <span className="block text-sm text-sub">{records.notes[r.item.id]}</span>
                        )}
                      </li>
                    ))}
                  </ol>
                  <p className="mt-3 text-sub">{PART_ALERT[part]}</p>
                  <button
                    type="button"
                    onClick={copyClip}
                    className="mt-3 min-h-11 rounded border border-sub bg-card px-4 text-sm font-semibold"
                  >
                    {copyLabel}
                  </button>
                </>
              )}
            </section>
          )}
        </div>
      </div>
    </section>
  );
}
