"use client";

import { useOffline } from "@/lib/offline";

/** 오프라인 준비 상태를 한 줄로 보인다. 준비 전이나 워커가 없으면 아무것도 그리지 않는다. */
export function OfflineReady({ className }: { className?: string }) {
  const state = useOffline();
  if (state === "none") return null;

  if (state === "updated") {
    return (
      <div className={`flex flex-wrap items-center gap-3 text-xs text-sub ${className ?? ""}`}>
        <p role="status">새 내용이 있습니다</p>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="min-h-11 font-semibold underline underline-offset-4"
        >
          새로 보기
        </button>
      </div>
    );
  }

  const text =
    state === "ready" ? "오프라인 준비됨. 인터넷이 끊겨도 열립니다" : "오프라인 준비 중";
  return (
    <div className={`text-xs text-sub ${className ?? ""}`}>
      <p role="status">{text}</p>
    </div>
  );
}
