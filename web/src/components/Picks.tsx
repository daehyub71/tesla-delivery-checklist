"use client";

import { useState } from "react";
import { Hero } from "@/components/Hero";
import { man, morningStatus, openChanges, pricedOptions, won } from "@/lib/picks";
import { useRecords, useToday } from "@/lib/records";
import { useMorning } from "@/lib/sync";
import type { Morning, Picks as PicksData } from "@/lib/types";
import { BuyList, SOFT_BUTTON } from "./BuyList";
import { Picture } from "./Picture";

/** 추천 화면. 틴팅 업체 한 곳과 물건별 상품 목록을 보여 준다. */
export function Picks({
  picks,
  morning: builtMorning,
  today: todayProp,
}: {
  picks: PicksData;
  morning: Morning;
  today?: string;
}) {
  const morning = useMorning(builtMorning);
  const hookToday = useToday();
  const today = todayProp ?? hookToday;
  const { records, setTintBooked, setTintPick, setBought, answer } = useRecords();
  const [notice, setNotice] = useState<string | null>(null);

  const open = openChanges(morning, records);
  const status = morningStatus(morning, today, open.length);
  const changes = open.filter((c) => c.kind !== "새 후보");
  const found = open.filter((c) => c.kind === "새 후보");
  const { tint } = picks;
  // 「바꾸기」로 백업 업체를 고른 상태면 백업의 자료만 보인다
  const backupShown = records.tintPick !== undefined && records.tintPick === tint.backup.id;
  const shown = backupShown
    ? { name: tint.backup.name, priceWon: tint.backup.priceWon, desc: tint.backup.note }
    : { name: tint.name, priceWon: tint.priceWon, desc: tint.reasons[0] };

  return (
    <>
      {(changes.length > 0 || notice) && (
        <div className="px-6 pt-8 md:px-14 md:pt-[96px]">
          {changes.map((c) => (
            <div key={c.id} className="mb-3 rounded bg-card p-4">
              <p className="text-sm text-sub">{`${c.kind} · ${c.day}`}</p>
              <p className="mt-1 font-medium">{c.text}</p>
              <div className="mt-3 flex gap-2">
                {c.kind === "추천 바꾸기" ? (
                  <>
                    <button type="button" className={SOFT_BUTTON} onClick={() => answer(c.id, "그대로")}>
                      그대로 두기
                    </button>
                    <button
                      type="button"
                      className={SOFT_BUTTON}
                      onClick={() => {
                        answer(c.id, "바꾸기");
                        setTintPick(backupShown ? tint.id : tint.backup.id);
                        setNotice("추천을 바꿨습니다");
                      }}
                    >
                      바꾸기
                    </button>
                  </>
                ) : (
                  <>
                    <button type="button" className={SOFT_BUTTON} onClick={() => answer(c.id, "그대로")}>
                      확인했어요
                    </button>
                    {(c.kind === "새 업체" || c.kind === "제도") && c.url.startsWith("https://") && (
                      <a href={c.url} target="_blank" rel="noreferrer" className={SOFT_BUTTON}>
                        자세히 보기
                      </a>
                    )}
                  </>
                )}
              </div>
            </div>
          ))}
          {notice && <p role="status" className="text-sm text-sub">{notice}</p>}
        </div>
      )}

      <Hero
        image="tint"
        wide="md:w-[64%]"
        title={
          <>
            여기에
            <br />
            맡기세요
          </>
        }
        lead={today ? status.text : undefined}
      >
        <div id="tint" className="mt-7">
          <h2 className="text-2xl font-semibold md:text-[28px]">{shown.name}</h2>
          <p className="mt-1 text-sub">{shown.desc}</p>

          <dl className="mt-6 flex flex-wrap gap-x-10 gap-y-4">
            <Figure label="틴팅 후기 가격" value={man(shown.priceWon)} />
            {!backupShown && (
              <>
                <Figure label="걸리는 시간" value={tint.time} />
                <Figure label={tint.area} value={tint.distance} />
              </>
            )}
          </dl>

          <div className="mt-6 flex flex-wrap items-center gap-3">
            {records.tintBooked ? (
              <>
                <span className="font-semibold">예약함</span>
                <button type="button" className={SOFT_BUTTON} onClick={() => setTintBooked(false)}>
                  취소
                </button>
              </>
            ) : (
              <button
                type="button"
                className="inline-flex min-h-12 min-w-48 items-center justify-center rounded bg-action px-6 font-semibold text-white"
                onClick={() => setTintBooked(true)}
              >
                예약했어요
              </button>
            )}
          </div>
          <p className="mt-4 text-sm">{`예약이 찼으면 ${backupShown ? tint.name : tint.backup.name}`}</p>
          {backupShown && (
            <button type="button" className={`${SOFT_BUTTON} mt-3`} onClick={() => setTintPick(null)}>
              원래 추천으로 되돌리기
            </button>
          )}

          {!backupShown && (
            <details className="mt-4 max-w-md rounded bg-card px-5 py-1 open:pb-5">
              <summary className="flex min-h-11 cursor-pointer items-center font-semibold">
                고른 이유와 물어볼 말
              </summary>
              <h3 className="mt-4 font-semibold">고른 이유</h3>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
                {tint.reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
              <h3 className="mt-4 font-semibold">주의점</h3>
              <p className="mt-2 text-sm">{tint.caution}</p>
              <h3 className="mt-4 font-semibold">전화할 때 말</h3>
              <p className="mt-2 text-sm">{tint.ask}</p>
              <CopyButton text={tint.ask} />
              <h3 className="mt-4 font-semibold">대안</h3>
              <p className="mt-2 text-sm">{`${tint.backup.name} · ${man(tint.backup.priceWon)}`}</p>
              <p className="mt-1 text-sm text-sub">{tint.backup.note}</p>
              <h3 className="mt-4 font-semibold">근거</h3>
              <ul className="mt-2 space-y-1 text-sm">
                {tint.sources.map((s) => (
                  <li key={s.url}>
                    <a
                      href={s.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex min-h-11 items-center underline underline-offset-4"
                    >
                      {s.name}
                    </a>
                    <span className="ml-2 text-xs text-sub">{`${s.checkedAt} 확인`}</span>
                  </li>
                ))}
              </ul>
            </details>
            )}
        </div>
      </Hero>

      <section className="px-6 pb-12 md:px-14 md:pb-16">
        <BuyList
          buys={picks.buys ?? []}
          bought={records.bought}
          tintBooked={records.tintBooked}
          setBought={setBought}
        />
        {picks.items.map((item, index) => (
          <ItemBlock
            key={item.id}
            item={item}
            morning={morning}
            okToday={morning.lastOk.가격 === today}
            bought={records.bought[item.id]}
            onBuy={(optionId) => setBought(item.id, optionId)}
            found={index === 0 ? found : []}
            onSeen={(id) => answer(id, "그대로")}
            extra={index === 0 ? picks.extra : undefined}
          />
        ))}
      </section>
    </>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col">
      <dt className="order-2 text-sm text-sub">{label}</dt>
      <dd className="text-2xl font-semibold">{value}</dd>
    </div>
  );
}

/** 전화 말을 복사한다. 복사가 막히면 아무 일도 없다. */
function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className={`${SOFT_BUTTON} mt-3`}
      onClick={() => {
        navigator.clipboard
          ?.writeText(text)
          .then(() => setCopied(true))
          .catch(() => setCopied(false));
      }}
    >
      {copied ? "복사했습니다" : "복사"}
    </button>
  );
}

function ItemBlock({
  item,
  morning,
  okToday,
  bought,
  onBuy,
  found,
  onSeen,
  extra,
}: {
  item: PicksData["items"][number];
  morning: Morning;
  okToday: boolean;
  bought: string | undefined;
  onBuy: (optionId: string | null) => void;
  found: Morning["changes"];
  onSeen: (id: string) => void;
  extra?: PicksData["extra"];
}) {
  const options = pricedOptions(item, morning);

  return (
    <article id={item.id} className="mt-12 grid gap-8 md:grid-cols-[minmax(0,1fr)_200px] md:gap-10">
      <div>
        <h2 className="text-2xl font-semibold">{`${item.title} 고르기`}</h2>
        <p className="mt-1 text-sm text-sub">{`${item.must} · 배송비 포함 · ${okToday ? "오늘 확인" : "이전 가격"}`}</p>

        {bought !== undefined ? (
          <div className="mt-5 flex flex-wrap items-center gap-3">
            <p className="font-semibold">{`${item.title} 샀습니다`}</p>
            <button type="button" className={SOFT_BUTTON} onClick={() => onBuy(null)}>
              취소
            </button>
          </div>
        ) : options.length === 0 ? (
          <p className="mt-5 text-sm">조건에 맞는 상품을 찾지 못했습니다</p>
        ) : (
          <ul className="mt-4 divide-y divide-line">
            {options.map((o) => {
              const recommended = o.verdict.includes("추천");
              return (
                <li key={o.id} className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-start gap-4">
                    {o.image && <Picture name={o.image} className="size-24 shrink-0 md:size-32 rounded" />}
                    <div>
                      <p className="flex flex-wrap items-center gap-2 font-semibold">
                        {o.name}
                        {o.lowest && (
                          <span className="rounded bg-ink px-1.5 py-0.5 text-xs font-semibold text-white">최저가</span>
                        )}
                        {recommended && (
                          <span className="rounded border border-sub px-1.5 py-0.5 text-xs font-semibold">추천</span>
                        )}
                      </p>
                      <p className="text-sm text-sub">{`구매평 ${o.reviews.toLocaleString("ko-KR")}개${o.reviews < 10 ? "(구매평 적음)" : ""} · 평점 ${o.rating}${recommended ? "" : ` · ${o.verdict}`}`}</p>
                      <p className="text-sm text-sub">{o.note}</p>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-3 sm:shrink-0 sm:justify-end">
                    <div className="text-right">
                      <p className="text-lg font-semibold">{won(o.nowWon)}</p>
                      {o.stale && <p className="text-xs text-sub">{`${o.source.checkedAt} 가격`}</p>}
                    </div>
                    <a href={o.source.url} target="_blank" rel="noreferrer" className={SOFT_BUTTON}>
                      사러 가기
                    </a>
                    <button type="button" className={SOFT_BUTTON} onClick={() => onBuy(o.id)}>
                      샀어요
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {bought === undefined && found.length > 0 && (
          <div className="mt-4 rounded bg-card p-4">
            <h3 className="font-semibold">더 싼 새 후보</h3>
            <p className="text-sm text-sub">구성은 아직 확인하지 않았습니다</p>
            {found.map((c) => (
              <div key={c.id} className="mt-3">
                <p className="text-sm">{c.text}</p>
                <div className="mt-2 flex gap-2">
                  {c.url && (
                    <a href={c.url} target="_blank" rel="noreferrer" className={SOFT_BUTTON}>
                      상품 보기
                    </a>
                  )}
                  <button type="button" className={SOFT_BUTTON} onClick={() => onSeen(c.id)}>
                    그만 보기
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {extra && (
        <aside>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/img/toll.webp" alt="" className="aspect-square w-40 rounded object-cover md:w-full" />
          <p className="mt-3 font-semibold">{`${extra.title}, ${man(extra.priceWon)}`}</p>
          <p className="text-sm text-sub">{extra.note}</p>
        </aside>
      )}
    </article>
  );
}
