import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { OfflineReady } from "./OfflineReady";

// 상태는 시험마다 바꾼다. 실제 서비스 워커는 시험에서 돌리지 않는다.
const store = vi.hoisted(() => ({ state: "none" as "none" | "preparing" | "ready" | "updated" }));

vi.mock("@/lib/offline", () => ({
  useOffline: () => store.state,
}));

afterEach(() => {
  cleanup();
  store.state = "none";
});

describe("OfflineReady", () => {
  it("none 이면 아무것도 그리지 않는다", () => {
    store.state = "none";
    const { container } = render(<OfflineReady />);
    expect(container).toBeEmptyDOMElement();
  });

  it("preparing 이면 준비 중 글을 보인다", () => {
    store.state = "preparing";
    render(<OfflineReady />);
    expect(screen.getByRole("status")).toHaveTextContent("오프라인 준비 중");
  });

  it("ready 이면 준비됨 글을 보인다", () => {
    store.state = "ready";
    render(<OfflineReady />);
    expect(screen.getByRole("status")).toHaveTextContent("오프라인 준비됨. 인터넷이 끊겨도 열립니다");
  });

  it("updated 이면 새 내용 글과 새로 보기 버튼을 보인다", () => {
    store.state = "updated";
    render(<OfflineReady />);
    expect(screen.getByRole("status")).toHaveTextContent("새 내용이 있습니다");
    expect(screen.getByRole("button", { name: "새로 보기" })).toBeInTheDocument();
  });

  it("새로 보기 버튼은 화면을 다시 불러온다", () => {
    store.state = "updated";
    const reload = vi.fn();
    const original = window.location;
    Object.defineProperty(window, "location", { configurable: true, value: { ...original, reload } });
    try {
      render(<OfflineReady />);
      fireEvent.click(screen.getByRole("button", { name: "새로 보기" }));
      expect(reload).toHaveBeenCalledTimes(1);
    } finally {
      Object.defineProperty(window, "location", { configurable: true, value: original });
    }
  });

  it("바깥 여백은 className 으로 받는다", () => {
    store.state = "ready";
    const { container } = render(<OfflineReady className="mt-3" />);
    expect(container.firstElementChild).toHaveClass("mt-3");
    expect(container.firstElementChild).toHaveClass("text-xs", "text-sub");
  });
});
