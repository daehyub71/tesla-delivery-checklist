"use client";

import { useRef, useState, type ChangeEvent } from "react";
import { baseDates, todayKst } from "@/lib/plan";
import { clearAll, exportRecords, importRecords, useRecords, useToday } from "@/lib/records";
import { useSync } from "@/lib/sync";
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
      <RecordsPanel />
    </section>
  );
}

const NOT_FILE = "기록 파일이 아닙니다";

/** 기록 관리: 동기화 상태, 내보내기, 불러오기, 전부 지우기. */
function RecordsPanel() {
  const { state, unsent } = useSync();
  const [message, setMessage] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const status =
    state === "local"
      ? "이 브라우저에만 저장합니다"
      : state === "synced" && unsent === 0
        ? "모든 기기에 저장했습니다"
        : state === "waiting" || state === "synced"
          ? "올리는 중입니다"
          : `아직 올리지 못한 기록 ${unsent}개`;

  const download = () => {
    const url = URL.createObjectURL(new Blob([exportRecords()], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `tesla-checklist-${todayKst()}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const onFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      const n = importRecords(await file.text());
      setMessage(`기록 ${n}개를 불러왔습니다`);
    } catch (err) {
      setMessage(err instanceof Error && err.message === NOT_FILE ? NOT_FILE : "파일을 읽지 못했습니다");
    }
  };

  const button = "min-h-11 rounded bg-soft px-4 text-sm font-semibold";

  return (
    <div className="mt-16 max-w-xl">
      <h2 className="text-xl font-semibold">기록 관리</h2>
      <p className="mt-2 text-sm text-sub" role="status">
        {status}
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" className={button} onClick={download}>
          내보내기
        </button>
        <button type="button" className={button} onClick={() => fileRef.current?.click()}>
          불러오기
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="application/json,.json"
          aria-label="기록 파일"
          className="hidden"
          onChange={onFile}
        />
        {confirming ? (
          <div role="alert" className="flex w-full flex-wrap items-center gap-2 rounded bg-card p-3">
            <p className="text-sm">모든 기기의 기록을 지웁니다. 되돌릴 수 없습니다</p>
            <button
              type="button"
              className="min-h-11 rounded bg-action px-4 text-sm font-semibold text-white"
              onClick={() => {
                clearAll();
                setConfirming(false);
                setMessage(null);
              }}
            >
              지우기
            </button>
            <button type="button" className={button} onClick={() => setConfirming(false)}>
              취소
            </button>
          </div>
        ) : (
          <button type="button" className={button} onClick={() => setConfirming(true)}>
            전부 지우기
          </button>
        )}
      </div>
      <p className="mt-3 text-xs text-sub">불러오면 파일에 든 기록이 지금 기록을 덮어씁니다</p>
      {message && (
        <p role="status" className="mt-3 text-sm text-sub">
          {message}
        </p>
      )}
    </div>
  );
}
