import { STAGES, type DateKey, type Item, type Profile, type Records, type Stage } from "./types";

const DAY_MS = 24 * 60 * 60 * 1000;
const KST_OFFSET_MS = 9 * 60 * 60 * 1000;

/** "YYYY-MM-DD" 를 UTC 자정 밀리초로 바꾼다. 시간대 영향이 없다. */
function toUtcDay(date: string): number {
  const [y, m, d] = date.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
}

/** UTC 자정 밀리초를 "YYYY-MM-DD" 로 바꾼다. */
function fromUtcDay(ms: number): string {
  return new Date(ms).toISOString().slice(0, 10);
}

/** 한국 날짜(UTC+9)를 "YYYY-MM-DD" 로 돌려준다. 인자를 생략하면 지금이다. */
export function todayKst(now: Date = new Date()): string {
  return fromUtcDay(now.getTime() + KST_OFFSET_MS);
}

/** 날짜에 일수를 더한다. 월말·윤년도 UTC 계산으로 맞춘다. */
export function addDays(date: string, days: number): string {
  return fromUtcDay(toUtcDay(date) + days * DAY_MS);
}

/** from 에서 to 까지 며칠인지 (to 가 뒤면 양수). */
export function daysBetween(from: string, to: string): number {
  return Math.round((toUtcDay(to) - toUtcDay(from)) / DAY_MS);
}

/** 프로필 조건에 맞는 항목만 남긴다. 조건 배열의 값 중 하나라도 맞으면 그 조건은 맞다. 빈 배열은 조건 없음. */
export function visibleItems(items: Item[], profile: Profile): Item[] {
  return items.filter((item) => {
    const c = item.conditions;
    if (!c) return true;
    if (c.trim?.length && !c.trim.includes(profile.trim)) return false;
    if (c.tradeIn?.length && !c.tradeIn.includes(profile.tradeIn)) return false;
    if (c.charging?.length && !c.charging.some((x) => profile.charging.includes(x as Profile["charging"][number]))) {
      return false;
    }
    if (c.subsidy?.length && !c.subsidy.includes(profile.subsidy)) return false;
    return true;
  });
}

/** 기준일. 계약일은 기록이 없으면 프로필 값. 인도일은 기록에 있을 때만 (예상일로 대신하지 않는다). */
export function baseDates(profile: Profile, records: Records): Partial<Record<DateKey, string>> {
  const dates: Partial<Record<DateKey, string>> = {};
  const contract = records.dates.contract ?? profile.contract;
  if (contract) dates.contract = contract;
  if (records.dates.expected) dates.expected = records.dates.expected;
  if (records.dates.delivered) dates.delivered = records.dates.delivered;
  return dates;
}

/** 항목의 기한 날짜. 기준일이 없으면 null. */
export function dueDate(item: Item, dates: Partial<Record<DateKey, string>>): string | null {
  if (!item.due) return null;
  const base = dates[item.due.base];
  if (!base) return null;
  return addDays(base, item.due.days);
}

/** 기한 표시 문구. 기준일이 없으면 null. */
export function dueLabel(
  item: Item,
  dates: Partial<Record<DateKey, string>>,
  today: string,
): string | null {
  const due = dueDate(item, dates);
  if (due === null) return null;
  const diff = daysBetween(today, due);
  if (diff === 0) return "오늘까지";
  if (diff > 0) return `${diff}일 남음`;
  return `${-diff}일 지남`;
}

/** 완료 여부. 인도 당일 점검 항목은 marks, 나머지는 checks 로 본다. */
export function isDone(item: Item, records: Records): boolean {
  if (item.inspect) return records.marks[item.id] !== undefined;
  return isPickTask(item) ? doneByPick(item, records) : records.checks[item.id] !== undefined;
}

/** 추천 화면에서 예약하거나 산 것도 인도 전 할 일의 완료로 본다. 인도 뒤 「맡기기」는 따로 누른다. */
export function isPickTask(item: Item): boolean {
  return item.link !== undefined && STAGES.indexOf(item.stage) < STAGES.indexOf("인도 당일");
}

function doneByPick(item: Item, records: Records): boolean {
  return item.link === "tint" ? records.tintBooked : records.bought[item.link!] !== undefined;
}

/** 현재 단계. items 는 호출하는 쪽이 visibleItems 로 먼저 거른 목록이다. */
export function currentStage(
  records: Records,
  dates: Partial<Record<DateKey, string>>,
  items: Item[],
  today: string,
): Stage {
  if (dates.delivered) {
    const d = daysBetween(dates.delivered, today);
    if (d === 0) return "인도 당일";
    if (d > 30) return "1년";
    if (d > 7) return "첫 달";
    if (d > 0) return "첫 주";
  }
  if (dates.expected && dates.expected === today) return "인도 당일";
  if (items.every((i) => isDone(i, records))) return "인도 당일";

  // 예상 인도일이 없으면 차량 배정보다 뒤로 가지 않는다.
  const candidates = dates.expected ? STAGES.slice(0, 4) : STAGES.slice(0, 2);
  for (const stage of candidates) {
    if (items.some((i) => i.stage === stage && i.importance === "필수" && !isDone(i, records))) {
      return stage;
    }
  }
  return candidates[candidates.length - 1];
}

const DAY = STAGES.indexOf("인도 당일");
const rank = (item: Item): number => (item.importance === "필수" ? 0 : 1);

/** 다음에 할 항목. 기한 지남·7일 안 → 현재 단계 필수 → 현재 단계 권장 → 다음 단계 필수 순. */
export function nextItem(
  items: Item[],
  records: Records,
  dates: Partial<Record<DateKey, string>>,
  today: string,
): Item | null {
  const stage = currentStage(records, dates, items, today);
  const stageIdx = STAGES.indexOf(stage);
  // 인도 점검 항목은 인도 당일일 때만 다음 할 일이 된다.
  const pool = items.filter((i) => !isDone(i, records) && (!i.inspect || stage === "인도 당일"));

  const urgent = pool
    .map((item) => ({ item, due: dueDate(item, dates) }))
    .filter((x): x is { item: Item; due: string } => x.due !== null && daysBetween(today, x.due) <= 7)
    // 인도를 받은 뒤에는 인도 전에 못 한 일이 앞을 막지 않게 한다
    .filter((x) => stageIdx < DAY || STAGES.indexOf(x.item.stage) >= DAY)
    .sort((a, b) => a.due.localeCompare(b.due) || rank(a.item) - rank(b.item));
  if (urgent.length > 0) return urgent[0].item;

  const here = pool.filter((i) => i.stage === stage);
  const hereRequired = here.find((i) => i.importance === "필수");
  if (hereRequired) return hereRequired;
  const hereRecommended = here.find((i) => i.importance === "권장");
  if (hereRecommended) return hereRecommended;

  for (let k = stageIdx + 1; k < STAGES.length; k++) {
    const hit = pool.find((i) => i.stage === STAGES[k] && i.importance === "필수");
    if (hit) return hit;
  }
  // 위 규칙에 없는 나머지도 단계 순서대로 보여 준다(빈 화면 방지).
  return pool.sort((a, b) => STAGES.indexOf(a.stage) - STAGES.indexOf(b.stage))[0] ?? null;
}

/** 단계별 진행. items 는 이미 거른 목록. 항목이 없는 단계도 순서대로 모두 준다. */
export function stageProgress(
  items: Item[],
  records: Records,
): { stage: Stage; items: Item[]; done: number }[] {
  return STAGES.map((stage) => {
    const list = items.filter((i) => i.stage === stage);
    return { stage, items: list, done: list.filter((i) => isDone(i, records)).length };
  });
}
