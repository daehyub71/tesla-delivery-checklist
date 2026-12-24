"use client";

import { useSyncExternalStore } from "react";
import { isDone, isPickTask, todayKst } from "./plan";
import { EMPTY_RECORDS, type DateKey, type Item, type Mark, type Records } from "./types";

const KEY = "tdc-records-v1";
const DATE_KEYS: DateKey[] = ["contract", "expected", "delivered"];
const MARKS: Mark[] = ["이상", "정상"];
const ANSWERS = ["그대로", "바꾸기"] as const;

type Listener = () => void;
const listeners = new Set<Listener>();

/** 마지막으로 읽은 원문과 그 해석. 원문이 같으면 같은 참조를 돌려준다. */
let lastRaw: string | null | undefined = undefined;
let lastValue: Records = EMPTY_RECORDS;
/** 저장이 막혔을 때 화면에 남기는 기록. 저장에 성공하면 비운다. */
let pending: Records | null = null;

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function pickStrings(v: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!isObject(v)) return out;
  for (const [k, x] of Object.entries(v)) {
    if (typeof x === "string") out[k] = x;
  }
  return out;
}

function pickOneOf<T extends string>(v: unknown, allowed: readonly T[]): Record<string, T> {
  const out: Record<string, T> = {};
  if (!isObject(v)) return out;
  for (const [k, x] of Object.entries(v)) {
    if (typeof x === "string" && (allowed as readonly string[]).includes(x)) out[k] = x as T;
  }
  return out;
}

/** 저장된 원문을 기록으로 바꾼다. 깨졌거나 모양이 다르면 빈 기록. 맞는 칸만 살린다. */
function parseRecords(raw: string | null): Records {
  if (raw === null) return EMPTY_RECORDS;
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return EMPTY_RECORDS;
  }
  if (!isObject(data)) return EMPTY_RECORDS;

  const rawDates = pickStrings(data.dates);
  const dates: Partial<Record<DateKey, string>> = {};
  for (const k of DATE_KEYS) {
    const v = rawDates[k];
    if (v) dates[k] = v;
  }
  return {
    dates,
    checks: pickStrings(data.checks),
    marks: pickOneOf(data.marks, MARKS),
    bought: pickStrings(data.bought),
    tintBooked: data.tintBooked === true,
    answers: pickOneOf(data.answers, ANSWERS),
  };
}

function readRaw(): string | null {
  try {
    return window.localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

function getSnapshot(): Records {
  if (pending) return pending;
  const raw = readRaw();
  if (raw !== lastRaw) {
    lastRaw = raw;
    lastValue = parseRecords(raw);
  }
  return lastValue;
}

function getServerSnapshot(): Records {
  return EMPTY_RECORDS;
}

function emit(): void {
  for (const listener of listeners) listener();
}

function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** 기록을 바꾼다. 저장이 막혀도 화면에는 바뀐 기록을 보인다. */
function commit(next: Records): void {
  pending = next;
  try {
    window.localStorage.setItem(KEY, JSON.stringify(next));
    pending = null;
  } catch {
    // 저장이 막힌 경우: pending 으로 화면만 유지한다.
  }
  emit();
}

function update(fn: (cur: Records) => Records): void {
  commit(fn(getSnapshot()));
}

/** 다른 탭에서 저장하면 다시 읽는다. */
if (typeof window !== "undefined") {
  window.addEventListener("storage", (e) => {
    if (e.key === KEY || e.key === null) {
      pending = null;
      emit();
    }
  });
}

/** 완료를 바꾼다. */
function toggle(item: Item): void {
  update((cur) => {
    const checks = { ...cur.checks };
    const done = isDone(item, cur);
    // 예약·구매는 추천 화면과 같은 기록 하나만 쓴다. 어느 상품인지 모르면 빈 글로 둔다
    if (isPickTask(item) && item.link) {
      if (item.link === "tint") return { ...cur, tintBooked: !done };
      const bought = { ...cur.bought };
      if (done) delete bought[item.link];
      else bought[item.link] = "";
      return { ...cur, bought };
    }
    if (done) delete checks[item.id];
    else checks[item.id] = new Date().toISOString();
    return { ...cur, checks };
  });
}

/** 같은 표시를 다시 누르면 지운다. */
function mark(id: string, m: Mark): void {
  update((cur) => {
    const marks = { ...cur.marks };
    if (marks[id] === m) delete marks[id];
    else marks[id] = m;
    return { ...cur, marks };
  });
}

function setDate(key: DateKey, value: string | null): void {
  update((cur) => {
    const dates = { ...cur.dates };
    if (value) dates[key] = value;
    else delete dates[key];
    return { ...cur, dates };
  });
}

function setBought(itemId: string, optionId: string | null): void {
  update((cur) => {
    const bought = { ...cur.bought };
    if (optionId) bought[itemId] = optionId;
    else delete bought[itemId];
    return { ...cur, bought };
  });
}

function setTintBooked(b: boolean): void {
  update((cur) => ({ ...cur, tintBooked: b }));
}

function answer(changeId: string, a: "그대로" | "바꾸기"): void {
  update((cur) => ({ ...cur, answers: { ...cur.answers, [changeId]: a } }));
}

const noSubscribe = (): (() => void) => () => {};
const alwaysReady = (): boolean => true;
const notReady = (): boolean => false;

/** 내 기록 훅. 서버와 첫 그림에서는 빈 기록과 ready=false. */
export function useRecords(): {
  records: Records;
  ready: boolean;
  toggle: (item: Item) => void;
  mark: (id: string, m: Mark) => void;
  setDate: (key: DateKey, value: string | null) => void;
  setBought: (itemId: string, optionId: string | null) => void;
  setTintBooked: (b: boolean) => void;
  answer: (changeId: string, a: "그대로" | "바꾸기") => void;
} {
  const records = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  const ready = useSyncExternalStore(subscribe, alwaysReady, notReady);
  return { records, ready, toggle, mark, setDate, setBought, setTintBooked, answer };
}

/** 화면을 연 뒤의 한국 날짜. 서버와 첫 그림에서는 "". */
export function useToday(): string {
  return useSyncExternalStore(noSubscribe, () => todayKst(), () => "");
}
