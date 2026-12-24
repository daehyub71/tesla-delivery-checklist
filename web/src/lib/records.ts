"use client";

import { useSyncExternalStore } from "react";
import { CLEARED, NOTE_MAX, fromRecords, isEntry, merge, toRecords, type Entries, type Entry } from "./entries";
import { isDone, isPickTask, todayKst } from "./plan";
import { EMPTY_RECORDS, type DateKey, type Item, type Mark, type Records } from "./types";

/** 저장 키. 줄 모음과 아직 서버가 받지 않은 이름을 함께 둔다. */
const KEY = "tdc-entries-v2";
/** 이전 형식. 지우지 않고 옮기기만 한다. */
const OLD_KEY = "tdc-records-v1";
const APP = "tesla-delivery-checklist";
const NOT_RECORD_FILE = "기록 파일이 아닙니다";
const DATE_KEYS: DateKey[] = ["contract", "expected", "delivered"];
const MARKS: Mark[] = ["이상", "정상"];
const ANSWERS = ["그대로", "바꾸기"] as const;

type Store = { entries: Entries; unsent: string[] };
const EMPTY_STORE: Store = { entries: {}, unsent: [] };

type Listener = () => void;
/** 모든 변화(서버 반영·다른 탭 포함)를 듣는다. */
const listeners = new Set<Listener>();
/** 이 기기에서 누른 변화만 듣는다. 동기화 예약에 쓴다. */
const localListeners = new Set<Listener>();

/** 마지막으로 읽은 원문과 그 해석. 원문이 같으면 같은 참조를 돌려준다. */
let lastKey: string | null = null;
let lastStore: Store = EMPTY_STORE;
let lastRecords: Records = EMPTY_RECORDS;
/** 저장이 막혔을 때 화면에 남기는 기록. 저장에 성공하면 비운다. */
let pending: Store | null = null;
let pendingRecords: Records = EMPTY_RECORDS;

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function has(entries: Entries, key: string): boolean {
  return Object.prototype.hasOwnProperty.call(entries, key);
}

function readItem(name: string): string | null {
  try {
    return window.localStorage.getItem(name);
  } catch {
    return null;
  }
}

/** 이름 목록을 정리한다. 줄이 없는 이름과 중복은 뺀다. */
function cleanUnsent(entries: Entries, names: unknown[]): string[] {
  const out: string[] = [];
  for (const n of names) {
    if (typeof n === "string" && has(entries, n) && !out.includes(n)) out.push(n);
  }
  return out;
}

/** v2 원문을 읽는다. 깨졌거나 맞지 않는 줄은 버린다. */
function parseStore(raw: string): Store {
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return EMPTY_STORE;
  }
  if (!isObject(data)) return EMPTY_STORE;
  const rows: Entry[] = [];
  if (isObject(data.entries)) {
    for (const v of Object.values(data.entries)) if (isEntry(v)) rows.push(v);
  }
  const entries = merge({}, rows);
  return { entries, unsent: cleanUnsent(entries, Array.isArray(data.unsent) ? data.unsent : []) };
}

/** 이전 형식(tdc-records-v1)을 옮긴다. 옮긴 줄은 모두 아직 안 보낸 것이다. */
function fromOld(raw: string | null): Store {
  const entries = fromRecords(parseRecords(raw));
  return { entries, unsent: Object.keys(entries) };
}

/** 디스크에서 바로 읽는다(캐시 없음). 바꾸기 직전에 쓴다. */
function diskStore(): Store {
  const v2 = readItem(KEY);
  return v2 !== null ? parseStore(v2) : fromOld(readItem(OLD_KEY));
}

/** 화면이 읽는 기록. 원문이 같으면 캐시를 쓴다. 저장이 막혔으면 pending 을 쓴다. */
function loadStore(): Store {
  if (pending) return pending;
  const v2 = readItem(KEY);
  const v1 = v2 === null ? readItem(OLD_KEY) : null;
  const key = v2 !== null ? `v2:${v2}` : `v1:${v1 ?? ""}`;
  if (key !== lastKey) {
    lastKey = key;
    lastStore = v2 !== null ? parseStore(v2) : fromOld(v1);
    lastRecords = toRecords(lastStore.entries);
  }
  return lastStore;
}

function emit(local: boolean): void {
  for (const l of listeners) l();
  if (local) for (const l of localListeners) l();
}

/** 저장한다. 저장이 막혀도 화면에는 바뀐 기록을 보인다. */
function commit(next: Store, local: boolean): void {
  pending = next;
  pendingRecords = toRecords(next.entries);
  try {
    window.localStorage.setItem(KEY, JSON.stringify(next));
    pending = null;
  } catch {
    // 저장이 막힌 경우: pending 으로 화면만 유지한다.
  }
  emit(local);
}

/** 바꾸기 직전에 다시 읽고 바꾼다. local=false 는 서버 반영이라 동기화 예약을 부르지 않는다. */
function update(fn: (cur: Store) => Store, local = true): void {
  commit(fn(pending ?? diskStore()), local);
}

/** 서버 시계와의 차이(밀리초). 기기 시계가 틀려도 나중에 누른 것이 이기게 한다. */
let clockGap = 0;
/** 이보다 작은 차이는 통신 시간으로 보고 무시한다. */
const CLOCK_SLACK_MS = 2_000;

/** 서버가 알려 준 시각으로 기기 시계를 보정한다. */
export function setServerTime(serverNow: number): void {
  const gap = serverNow - Date.now();
  clockGap = Math.abs(gap) > CLOCK_SLACK_MS ? gap : 0;
}

/** 새 줄의 시각. 나중에 누른 것이 이기도록 이전 시각보다 크게 한다. */
function stamp(cur: Store, key: string): number {
  const now = Date.now() + clockGap;
  if (key === CLEARED) {
    const top = Math.max(0, ...Object.values(cur.entries).map((e) => e.at));
    return Math.max(now, top + 1);
  }
  const prev = cur.entries[key]?.at ?? 0;
  const cleared = cur.entries[CLEARED]?.at ?? 0;
  return Math.max(now, prev + 1, cleared + 1);
}

/** 줄 하나를 넣는다. 지울 때는 value 를 null 로 둔다. 맞지 않는 줄은 무시한다. */
function put(cur: Store, key: string, value: string | null): Store {
  const next: Entry = { key, value, at: stamp(cur, key) };
  if (!isEntry(next)) return cur;
  const entries = merge(cur.entries, [next]);
  return { entries, unsent: cleanUnsent(entries, [...cur.unsent.filter((n) => n !== key), key]) };
}

function getSnapshot(): Records {
  loadStore();
  return pending ? pendingRecords : lastRecords;
}

function getServerSnapshot(): Records {
  return EMPTY_RECORDS;
}

function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** 기록이 바뀔 때마다 부른다(서버 반영 포함). 해제 함수를 돌려준다. */
export function onChange(listener: Listener): () => void {
  return subscribe(listener);
}

/** 이 기기에서 누른 변화만 부른다. 해제 함수를 돌려준다. */
export function onLocalChange(listener: Listener): () => void {
  localListeners.add(listener);
  return () => {
    localListeners.delete(listener);
  };
}

/** 다른 탭에서 저장하면 다시 읽는다. */
if (typeof window !== "undefined") {
  window.addEventListener("storage", (e) => {
    if (e.key === KEY || e.key === null) {
      pending = null;
      emit(false);
    }
  });
}

/** 완료를 바꾼다. */
function toggle(item: Item): void {
  update((cur) => {
    const done = isDone(item, toRecords(cur.entries));
    // 예약·구매는 추천 화면과 같은 기록 하나만 쓴다. 어느 상품인지 모르면 빈 글로 둔다
    if (isPickTask(item) && item.link) {
      if (item.link === "tint") return put(cur, "tint", done ? null : "1");
      return put(cur, `bought:${item.link}`, done ? null : "");
    }
    return put(cur, `check:${item.id}`, done ? null : new Date().toISOString());
  });
}

/** 같은 표시를 다시 누르면 지운다. */
function mark(id: string, m: Mark): void {
  update((cur) => {
    const same = toRecords(cur.entries).marks[id] === m;
    return put(cur, `mark:${id}`, same ? null : m);
  });
}

function setDate(key: DateKey, value: string | null): void {
  update((cur) => put(cur, `date:${key}`, value));
}

function setBought(itemId: string, optionId: string | null): void {
  update((cur) => put(cur, `bought:${itemId}`, optionId));
}

function setTintBooked(b: boolean): void {
  update((cur) => put(cur, "tint", b ? "1" : null));
}

/** 「바꾸기」로 고른 업체 id. null 이면 자료의 추천으로 되돌린다. */
function setTintPick(id: string | null): void {
  update((cur) => put(cur, "tintPick", id));
}

function answer(changeId: string, a: "그대로" | "바꾸기"): void {
  update((cur) => put(cur, `answer:${changeId}`, a));
}

/** 메모를 바꾼다. 다듬어서 빈 글이면 지우고, 200자까지만 받는다. 지금 값과 같으면 아무것도 하지 않는다. */
function setNote(id: string, text: string | null): void {
  const trimmed = (text ?? "").trim().slice(0, NOTE_MAX);
  const value = trimmed === "" ? null : trimmed;
  if ((getSnapshot().notes[id] ?? null) === value) return;
  update((cur) => put(cur, `note:${id}`, value));
}

/** 이 기기가 아직 서버에 보내지 않은 줄. */
export function unsentEntries(): Entry[] {
  const s = loadStore();
  return s.unsent.map((k) => s.entries[k]).filter((e): e is Entry => e !== undefined);
}

/**
 * 서버 응답을 합친다. sent 는 보낼 때의 줄이다.
 * 보낸 뒤 안 바뀐 줄은 서버 것을 따른다(시각이 낮아도). 보내는 사이 새로 누른 줄은 지키고 아직 안 보낸 것으로 남긴다.
 * 서버에 없고 아직 안 보낸 것도 아닌 줄은 버린다(다른 기기에서 지운 것).
 */
export function applyServer(server: Entry[], sent: Entry[]): void {
  update((cur) => {
    const sentAt = new Map<string, number>();
    for (const e of sent) sentAt.set(e.key, e.at);
    const base = merge({}, server.filter(isEntry));
    const keep: Entry[] = [];
    for (const e of Object.values(cur.entries)) {
      const s = sentAt.get(e.key);
      const serverDecides = s !== undefined ? s === e.at : !cur.unsent.includes(e.key);
      if (!serverDecides) keep.push(e);
    }
    const entries = merge(base, keep);
    const names = keep.filter((e) => entries[e.key]?.at === e.at).map((e) => e.key);
    return { entries, unsent: cleanUnsent(entries, names) };
  }, false);
}

/** 내보내기 글(JSON). 전부 지운 줄은 넣지 않는다. */
export function exportRecords(): string {
  const entries = Object.values(loadStore().entries).filter((e) => e.key !== CLEARED);
  return JSON.stringify({ app: APP, version: 1, entries });
}

/** 파일 글을 넣는다. 맞지 않으면 Error. 넣은 줄 수를 돌려준다. 모두 지금 시각으로 다시 찍는다. */
export function importRecords(text: string): number {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error(NOT_RECORD_FILE);
  }
  if (!isObject(data) || data.app !== APP || data.version !== 1 || !Array.isArray(data.entries)) {
    throw new Error(NOT_RECORD_FILE);
  }
  const rows = data.entries.filter(isEntry).filter((e) => e.key !== CLEARED);
  update((cur) => rows.reduce((acc, e) => put(acc, e.key, e.value), cur));
  return rows.length;
}

/** 전부 지운다. 지운 시각을 넣어 그 전 기록을 모두 무효로 한다. */
export function clearAll(): void {
  update((cur) => put(cur, CLEARED, "1"));
}

/** 이전 형식(v1) 원문을 기록으로 바꾼다. 깨졌거나 모양이 다르면 빈 기록. 맞는 칸만 살린다. */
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
    notes: pickNotes(data.notes),
  };
}

/** 메모 칸. 옛 형식에는 없으니 빈 것으로 두고, 맞지 않는 글은 버린다. */
function pickNotes(v: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, x] of Object.entries(pickStrings(v))) {
    const t = x.trim();
    if (t !== "" && t.length <= NOTE_MAX) out[k] = t;
  }
  return out;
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
  setTintPick: (id: string | null) => void;
  answer: (changeId: string, a: "그대로" | "바꾸기") => void;
  setNote: (id: string, text: string | null) => void;
} {
  const records = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  const ready = useSyncExternalStore(subscribe, alwaysReady, notReady);
  return { records, ready, toggle, mark, setDate, setBought, setTintBooked, setTintPick, answer, setNote };
}

/** 화면을 연 뒤의 한국 날짜. 서버와 첫 그림에서는 "". */
export function useToday(): string {
  return useSyncExternalStore(noSubscribe, () => todayKst(), () => "");
}
