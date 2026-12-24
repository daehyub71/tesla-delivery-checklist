"use client";

import { baseDates } from "@/lib/plan";
import { useRecords, useToday } from "@/lib/records";
import type { DateKey, Profile } from "@/lib/types";

const FIELDS: { key: DateKey; label: string }[] = [
  { key: "contract", label: "계약일" },
  { key: "expected", label: "예상 인도일" },
  { key: "delivered", label: "실제 인도일" },
];

/** 날짜 세 개를 넣고 지우는 화면. 계약일은 기록이 없으면 프로필 값을 보여 준다. */
export function Dates({ profile }: { profile: Profile }) {
  const { records, setDate } = useRecords();
  const today = useToday();
  const dates = baseDates(profile, records);
  const early = Boolean(dates.expected && dates.contract && dates.expected < dates.contract);

  return (
    <section className="px-6 pb-10 pt-8 md:px-14 md:pt-[120px]">
      <h1 className="text-3xl font-semibold md:text-[40px]">내 날짜</h1>
      <div className="mt-8 max-w-xl divide-y divide-line border-y border-line">
        {FIELDS.map((f) => (
          <div key={f.key} className="flex flex-wrap items-end gap-3 py-4">
            <label htmlFor={`date-${f.key}`} className="w-full text-sm text-sub">
              {f.label}
            </label>
            <input
              id={`date-${f.key}`}
              type="date"
              value={dates[f.key] ?? ""}
              onChange={(e) => setDate(f.key, e.target.value || null)}
              className="min-h-11 min-w-0 flex-1 rounded border border-sub bg-card px-3"
            />
            <button
              type="button"
              aria-label={`${f.label} 지우기`}
              onClick={() => setDate(f.key, null)}
              className="min-h-11 px-3 text-sm text-sub underline underline-offset-4"
            >
              지우기
            </button>
            {f.key === "contract" && !records.dates.contract && (
              <p className="w-full text-xs text-sub">기록이 없어 처음 정한 계약일을 보여 줍니다.</p>
            )}
          </div>
        ))}
      </div>
      {today && dates.delivered && dates.delivered > today && (
        <p role="alert" className="mt-4 text-sm text-bad">
          실제 인도일이 아직 오지 않은 날입니다. 예정이면 예상 인도일에 넣어 주세요.
        </p>
      )}
      {early && (
        <p role="alert" className="mt-4 text-sm text-bad">
          예상 인도일이 계약일보다 빠릅니다. 날짜를 다시 확인해 주세요.
        </p>
      )}
    </section>
  );
}
