import type { Buy } from "@/lib/types";

/** 버튼 모양. 추천 화면과 같은 것을 쓴다. */
export const SOFT_BUTTON =
  "inline-flex min-h-11 items-center justify-center rounded bg-soft px-4 text-sm font-semibold";

const LEVELS: Buy["level"][] = ["꼭", "확인 후", "있으면 좋음"];

/**
 * 추천 화면 맨 위의 「살 것」 구역. 단계별로 묶고, 빈 묶음은 그리지 않는다.
 * link 가 있으면 고르기 링크로 가고, 없으면 샀어요 기록을 남긴다.
 */
export function BuyList({
  buys,
  bought,
  tintBooked,
  setBought,
}: {
  buys: Buy[];
  bought: Record<string, string>;
  tintBooked: boolean;
  setBought: (itemId: string, optionId: string | null) => void;
}) {
  if (buys.length === 0) return null;
  return (
    <section className="mb-12 pt-12">
      <h2 className="text-2xl font-semibold">살 것</h2>
      {LEVELS.map((level) => {
        const rows = buys.filter((b) => b.level === level);
        if (rows.length === 0) return null;
        return (
          <div key={level} className="mt-6">
            <h3 className="font-semibold">{level}</h3>
            <ul className="mt-3 divide-y divide-line rounded bg-card px-5">
              {rows.map((buy) => (
                <BuyRow key={buy.id} buy={buy} bought={bought} tintBooked={tintBooked} setBought={setBought} />
              ))}
            </ul>
          </div>
        );
      })}
    </section>
  );
}

function BuyRow({
  buy,
  bought,
  tintBooked,
  setBought,
}: {
  buy: Buy;
  bought: Record<string, string>;
  tintBooked: boolean;
  setBought: (itemId: string, optionId: string | null) => void;
}) {
  const { link } = buy;
  // 고르기 링크가 있는 물건은 추천 화면의 기록(틴팅 예약, 물건 구매)을 본다
  const done =
    link === undefined ? bought[buy.id] !== undefined : link === "tint" ? tintBooked : bought[link] !== undefined;
  return (
    <li className="flex flex-col gap-3 py-4 md:flex-row md:items-center md:justify-between">
      <div>
        <p className="font-semibold">{buy.title}</p>
        <p className="text-sm">
          <span>{buy.when}</span>
          {buy.priceText && (
            <>
              {" · "}
              <span>{buy.priceText}</span>
            </>
          )}
        </p>
        <p className="text-sm text-sub">{buy.note}</p>
      </div>
      <div className="flex flex-wrap items-center gap-3 md:shrink-0 md:justify-end">
        {link !== undefined ? (
          done ? (
            <span className="font-semibold">{link === "tint" ? "예약함" : "샀음"}</span>
          ) : (
            <a href={`#${link}`} aria-label={`${buy.title} 고르기`} className={SOFT_BUTTON}>
              고르기
            </a>
          )
        ) : done ? (
          <>
            <span className="font-semibold">샀음</span>
            <button
              type="button"
              aria-label={`${buy.title} 취소`}
              className={SOFT_BUTTON}
              onClick={() => setBought(buy.id, null)}
            >
              취소
            </button>
          </>
        ) : (
          <button
            type="button"
            aria-label={`${buy.title} 샀어요`}
            className={SOFT_BUTTON}
            onClick={() => setBought(buy.id, buy.id)}
          >
            샀어요
          </button>
        )}
      </div>
    </li>
  );
}
