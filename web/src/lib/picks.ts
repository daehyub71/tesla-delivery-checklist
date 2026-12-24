import type { Morning, Option, Picks } from "./types";

export type Change = Morning["changes"][number];
export type PricedOption = Option & { nowWon: number; lowest: boolean; stale: boolean };

/** 77000 -> "77,000원" */
export function won(n: number): string {
  return `${n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",")}원`;
}

/** 만 단위로 나뉘면 "87만 원", 아니면 won 과 같다. */
export function man(n: number): string {
  if (n >= 10000 && n % 10000 === 0) return `${n / 10000}만 원`;
  return won(n);
}

/**
 * 상품별 오늘 가격. 오늘 값이 없으면 자료 값을 쓰고 stale=true.
 * 싼 순으로 정렬. 최저가는 하나만, 오늘 값이 있거나 손으로 확인하는(manual) 상품 중에서 고른다
 * (오늘 값이 하나도 없으면 전체에서 고른다).
 */
export function pricedOptions(item: Picks["items"][number], morning: Morning): PricedOption[] {
  const today = morning.prices[item.id] ?? {};
  const priced = item.options.map((opt) => {
    const fresh = today[opt.id];
    return {
      ...opt,
      nowWon: fresh ?? opt.priceWon,
      stale: fresh === undefined,
      lowest: false,
    };
  });
  const sorted = [...priced].sort((a, b) => a.nowWon - b.nowWon);
  const freshExists = sorted.some((o) => !o.stale);
  const candidates = sorted.filter((o) => !freshExists || !o.stale || o.manual);
  if (candidates.length > 0) {
    const min = candidates[0].nowWon;
    const first = candidates.find((o) => o.nowWon === min);
    if (first) first.lowest = true;
  }
  return sorted;
}

/** "M월 D일" (앞자리 0 없이) */
function shortDate(day: string): string {
  const [, m, d] = day.split("-").map(Number);
  return `${m}월 ${d}일`;
}

/** 한국 시각 HH:MM */
function kstTime(iso: string): string {
  return new Date(Date.parse(iso) + 9 * 60 * 60 * 1000).toISOString().slice(11, 16);
}

/** 아침 확인 상태 문구. 아직 지켜보는 갈래가 모두 오늘 성공해야 ok 다. open 은 답하지 않은 변화 수. */
export function morningStatus(morning: Morning, today: string, open: number): { ok: boolean; text: string } {
  if (morning.active.length === 0) return { ok: true, text: "예약과 구매를 마쳐 더 확인하지 않습니다" };
  const days = morning.active.map((source) => morning.lastOk[source]);
  if (days.every((d) => d === today)) {
    const change = open > 0 ? `달라진 점 ${open}개` : "달라진 점 없음";
    return { ok: true, text: `오늘 ${kstTime(morning.ranAt)} 확인, ${change}` };
  }
  const known = days.filter((d): d is string => d !== undefined);
  if (known.length === 0) return { ok: false, text: "아직 확인하지 못했습니다." };
  const last = known.reduce((a, b) => (a < b ? a : b));
  return { ok: false, text: `오늘은 확인하지 못했습니다. 마지막 확인 ${shortDate(last)}` };
}

/** 아직 답하지 않은 변화 목록 */
export function openChanges(morning: Morning, records: { answers: Record<string, "그대로" | "바꾸기"> }): Change[] {
  return morning.changes.filter((c) => records.answers[c.id] === undefined);
}
