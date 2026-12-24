"use client";

import { useSync, type SyncState } from "@/lib/sync";

const TEXT: Partial<Record<SyncState, string>> = {
  offline: "인터넷이 끊겼습니다. 누른 것은 이 기기에 저장됩니다",
  login: "로그인이 끝났습니다. 누른 것은 이 기기에 남아 있습니다",
  error: "기록을 올리지 못했습니다. 잠시 뒤 다시 올립니다",
};

/** 기록을 올리지 못했을 때만 알린다. 휴대폰은 아래 메뉴 위, 맥은 오른쪽 아래. */
export function SyncBar() {
  const { state } = useSync();
  const text = TEXT[state];
  if (text === undefined) return null;
  return (
    <div
      role="status"
      className="fixed inset-x-4 bottom-[calc(56px+env(safe-area-inset-bottom)+12px)] z-40 flex items-center gap-3 rounded border border-line bg-card px-4 py-2 text-sm text-ink md:inset-x-auto md:bottom-6 md:right-6 md:max-w-sm"
    >
      <p className="flex-1">{text}</p>
      {state === "login" && (
        <a
          href="/api/login"
          className="flex min-h-11 items-center px-2 font-semibold underline underline-offset-4"
        >
          다시 로그인
        </a>
      )}
    </div>
  );
}
