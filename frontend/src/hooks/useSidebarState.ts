import { useCallback, useEffect, useState } from "react";

const STORAGE_KEY = "foodloop.sidebar.collapsed";

function readStoredValue(): boolean {
    try {
        return window.localStorage.getItem(STORAGE_KEY) === "true";
    } catch {
        // Storage can be unavailable (private mode, blocked). Fall back to expanded.
        return false;
    }
}

/** Desktop sidebar collapsed flag, remembered in localStorage. */
export function useSidebarState() {
    const [collapsed, setCollapsed] = useState<boolean>(readStoredValue);

    useEffect(() => {
        try {
            window.localStorage.setItem(STORAGE_KEY, String(collapsed));
        } catch {
            // Ignore: the preference just won't persist.
        }
    }, [collapsed]);

    const toggle = useCallback(() => setCollapsed((current) => !current), []);
    const expand = useCallback(() => setCollapsed(false), []);

    return { collapsed, toggle, expand };
}