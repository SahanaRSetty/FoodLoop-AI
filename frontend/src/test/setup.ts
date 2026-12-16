import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

// jsdom gaps that Radix UI and the app shell rely on.
class ResizeObserverStub {
    observe(): void { }
    unobserve(): void { }
    disconnect(): void { }
}
globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver;

window.matchMedia = (query: string): MediaQueryList => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => { },
    removeEventListener: () => { },
    addListener: () => { },
    removeListener: () => { },
    dispatchEvent: () => false,
});

Element.prototype.scrollIntoView = () => { };
Element.prototype.hasPointerCapture = () => false;
Element.prototype.setPointerCapture = () => { };
Element.prototype.releasePointerCapture = () => { };

beforeEach(() => {
    // Safety net: no test may reach a real network. Tests that need responses install their own mock.
    vi.stubGlobal(
        "fetch",
        vi.fn(async () => {
            throw new TypeError("Unexpected network request in a test: mock fetch explicitly.");
        }),
    );
});

afterEach(() => {
    cleanup(); // automatic cleanup is not registered because Vitest globals are off
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    window.localStorage.clear();
});