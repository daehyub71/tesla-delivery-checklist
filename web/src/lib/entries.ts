/** 기록 한 줄과 합치는 규칙. 화면과 Worker 가 같이 쓴다. */
import { EMPTY_RECORDS, type DateKey, type Mark, type Records } from "./types";

/** value 가 null 이면 지운 것이다. at 은 누른 시각(밀리초). */
export type Entry = { key: string; value: string | null; at: number };
export type Entries = Record<string, Entry>;

/** 전부 지운 시각을 담는 줄. 이 시각까지의 다른 기록은 모두 무효다. */
export const CLEARED = "cleared";
export const MAX_ENTRIES = 500;
/** 메모 글의 최대 길이(글자 수, 다듬은 뒤 기준) */
export const NOTE_MAX = 200;

const DATE = /^\d{4}-\d{2}-\d{2}$/;
/** 2월 30일처럼 달력에 없는 날은 받지 않는다. */
const isRealDate = (v: string): boolean => {
  const ms = DATE.test(v) ? Date.parse(v) : NaN;
  return !Number.isNaN(ms) && new Date(ms).toISOString().slice(0, 10) === v;
};
const ID = "[A-Za-z0-9_-]{1,60}";
/** 이름마다 받는 값. 여기에 없는 이름과 값은 저장하지 않는다. */
const RULES: [RegExp, (v: string) => boolean][] = [
  [/^date:(contract|expected|delivered)$/, isRealDate],
  [new RegExp(`^check:${ID}$`), (v) => v.length <= 40 && !Number.isNaN(Date.parse(v))],
  [new RegExp(`^mark:${ID}$`), (v) => v === "이상" || v === "정상"],
  [new RegExp(`^bought:${ID}$`), (v) => v.length <= 100],
  [new RegExp(`^note:${ID}$`), (v) => v.trim() !== "" && v.trim().length <= NOTE_MAX],
  [/^answer:.{1,300}$/, (v) => v === "그대로" || v === "바꾸기"],
  [/^tint$/, (v) => v === "1"],
  [/^tintPick$/, (v) => new RegExp(`^${ID}$`).test(v)],
  [/^cleared$/, (v) => v === "1"],
];

export function isEntry(x: unknown): x is Entry {
  if (typeof x !== "object" || x === null) return false;
  const { key, value, at } = x as Record<string, unknown>;
  if (typeof key !== "string" || !Number.isSafeInteger(at) || (at as number) < 0) return false;
  const rule = RULES.find(([name]) => name.test(key));
  if (!rule) return false;
  return value === null ? key !== CLEARED : typeof value === "string" && rule[1](value);
}

/** 나중에 누른 것을 따른다. 시각이 같으면 있던 것을 둔다. 지운 시각까지의 기록은 버린다. */
export function merge(current: Entries, incoming: Iterable<Entry>): Entries {
  const out: Entries = { ...current };
  for (const e of incoming) {
    if (!out[e.key] || e.at > out[e.key].at) out[e.key] = { key: e.key, value: e.value, at: e.at };
  }
  const cleared = out[CLEARED]?.at;
  if (cleared === undefined) return out;
  return Object.fromEntries(Object.entries(out).filter(([key, e]) => key === CLEARED || e.at > cleared));
}

/** 화면이 쓰는 모양으로 바꾼다. */
export function toRecords(entries: Entries): Records {
  const r: Records = { ...EMPTY_RECORDS, dates: {}, checks: {}, marks: {}, bought: {}, answers: {}, notes: {} };
  for (const { key, value } of Object.values(entries)) {
    if (value === null) continue;
    const cut = key.indexOf(":");
    const kind = cut < 0 ? key : key.slice(0, cut);
    const id = key.slice(cut + 1);
    if (kind === "date") r.dates[id as DateKey] = value;
    else if (kind === "check") r.checks[id] = value;
    else if (kind === "mark") r.marks[id] = value as Mark;
    else if (kind === "bought") r.bought[id] = value;
    else if (kind === "answer") r.answers[id] = value as "그대로" | "바꾸기";
    else if (kind === "note") r.notes[id] = value;
    else if (kind === "tint") r.tintBooked = true;
    else if (kind === "tintPick") r.tintPick = value;
  }
  return r;
}

/** 이전 형식(tdc-records-v1)을 옮긴다. 시각을 1 로 두어 새로 누른 것이 늘 이긴다. */
export function fromRecords(r: Records): Entries {
  const rows: Entry[] = [];
  const add = (kind: string, values: Record<string, string | undefined>) => {
    for (const [id, value] of Object.entries(values)) if (value !== undefined) rows.push({ key: `${kind}:${id}`, value, at: 1 });
  };
  add("date", r.dates);
  add("check", r.checks);
  add("mark", r.marks);
  add("bought", r.bought);
  add("answer", r.answers);
  add("note", r.notes);
  if (r.tintBooked) rows.push({ key: "tint", value: "1", at: 1 });
  return merge({}, rows.filter(isEntry));
}
