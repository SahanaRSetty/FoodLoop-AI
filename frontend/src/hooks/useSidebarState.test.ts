import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useSidebarState } from "@/hooks/useSidebarState";

const KEY = "foodloop.sidebar.collapsed";

afterEach(() => {
    vi.restoreAllMocks();
});

describe("useSidebarState", () => {
    it("starts expanded", () => {
        expect(renderHook(() => useSidebarState()).result.current.collapsed).toBe(false);
    });

    it("toggles and persists the value", () => {
        const { result } = renderHook(() => useSidebarState());
        act(() => result.current.toggle());
        expect(result.current.collapsed).toBe(true);
        expect(window.localStorage.getItem(KEY)).toBe("true");
        act(() => result.current.toggle());
        expect(window.localStorage.getItem(KEY)).toBe("false");
    });

    it("restores a stored collapsed value and can expand", () => {
        window.localStorage.setItem(KEY, "true");
        const { result } = renderHook(() => useSidebarState());
        expect(result.current.collapsed).toBe(true);
        act(() => result.current.expand());
        expect(result.current.collapsed).toBe(false);
    });

    it("falls back to expanded when storage cannot be read", () => {
        vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
            throw new Error("blocked");
        });
        expect(renderHook(() => useSidebarState()).result.current.collapsed).toBe(false);
    });

    it("keeps working when storage cannot be written", () => {
        vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
            throw new Error("blocked");
        });
        const { result } = renderHook(() => useSidebarState());
        act(() => result.current.toggle());
        expect(result.current.collapsed).toBe(true);
    });
});