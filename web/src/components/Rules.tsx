import { Hero } from "@/components/Hero";
import type { Rule } from "@/lib/types";

// 항목 수에 맞는 열 수(맥). 휴대폰은 한 줄씩이다.
const COLS = ["md:grid-cols-1", "md:grid-cols-2", "md:grid-cols-3", "md:grid-cols-4"];

/** 제도 화면. 확정된 것과 예고된 것을 칸으로 보여 준다. */
export function Rules({ rules }: { rules: Rule[] }) {
  const pending = rules.filter((r) => r.status === "예고").length;
  const cols = COLS[Math.min(Math.max(rules.length, 1), COLS.length) - 1];

  return (
    <>
      <Hero
        image="rules"
        title={
          <>
            내년에
            <br />
            바뀌는 것
          </>
        }
        lead={pending > 0 ? `예고 ${pending}개는 아직 바뀔 수 있습니다` : "모두 확정됐습니다"}
      />
      <section className={`grid gap-x-8 gap-y-10 px-6 pb-12 md:px-14 ${cols}`}>
        {rules.map((r) => {
          // 확인 날짜는 근거 중 가장 최근 것
          const checked = r.sources.map((s) => s.checkedAt).sort().at(-1);
          return (
            <article key={r.id} className="border-t border-sub pt-5">
              <h2 className="text-[15px] font-semibold">{r.title}</h2>
              <p className="mt-2 text-sm text-sub md:hidden">
                {r.now} <span aria-hidden>→</span><span className="sr-only">에서</span>{" "}
                <span className="ml-1 text-[28px] font-semibold text-ink">{r.next}</span>
              </p>
              <div className="hidden md:block">
                <p className="mt-4 text-sm text-sub">{`${r.now}에서`}</p>
                <p className="mt-1 text-[36px] font-semibold leading-tight">{r.next}</p>
              </div>
              <span
                className={`mt-3 inline-block rounded px-2 py-0.5 text-xs font-semibold ${
                  r.status === "확정" ? "bg-ink text-white" : "border border-sub text-sub"
                }`}
              >
                {r.status}
              </span>
              <p className="mt-3 text-sm">{r.note}</p>
              <p className="mt-2 text-sm">{`언제부터 ${r.effective}`}</p>
              <p className="mt-1 text-sm text-sub">{r.basisDate}</p>
              <ul className="mt-2 text-sm">
                {r.sources.map((s) => (
                  <li key={s.url}>
                    <a
                      href={s.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex min-h-11 items-center underline underline-offset-4"
                    >
                      {s.name}
                    </a>
                  </li>
                ))}
              </ul>
              {checked && <p className="text-xs text-sub">{`${checked} 확인`}</p>}
            </article>
          );
        })}
      </section>
    </>
  );
}
