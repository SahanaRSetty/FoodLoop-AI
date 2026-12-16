import { Suspense, useEffect, useState } from "react";
import { Outlet } from "react-router";

import { AppHeader } from "@/components/layout/AppHeader";
import { AppSidebar } from "@/components/layout/AppSidebar";
import { RouteErrorBoundary } from "@/components/shared/RouteErrorBoundary";
import { Skeleton } from "@/components/ui/skeleton";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useSidebarState } from "@/hooks/useSidebarState";
import { cn } from "@/lib/utils";

export function AppLayout() {
    const { collapsed, toggle, expand } = useSidebarState();
    const [mobileOpen, setMobileOpen] = useState(false);

    // If the window grows to desktop width while the slide-over is open, close it.
    useEffect(() => {
        const query = window.matchMedia("(min-width: 1024px)");
        const handleChange = (event: MediaQueryListEvent) => {
            if (event.matches) setMobileOpen(false);
        };
        query.addEventListener("change", handleChange);
        return () => query.removeEventListener("change", handleChange);
    }, []);

    return (
        <TooltipProvider delayDuration={200}>
            <a
                href="#main-content"
                className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground"
            >
                Skip to main content
            </a>

            <AppSidebar
                collapsed={collapsed}
                mobileOpen={mobileOpen}
                onMobileOpenChange={setMobileOpen}
                onRequestExpand={expand}
            />

            <div
                className={cn(
                    "flex min-h-screen min-w-0 flex-col overflow-x-clip transition-[padding] duration-200",
                    collapsed ? "lg:pl-16" : "lg:pl-64",
                )}
            >
                <AppHeader collapsed={collapsed} onToggleSidebar={toggle} onOpenMobileNav={() => setMobileOpen(true)} />
                <main id="main-content" tabIndex={-1} className="min-w-0 flex-1 focus:outline-none">
                    <RouteErrorBoundary>
                        <Suspense
                            fallback={
                                <div className="space-y-4 p-6" aria-busy="true" aria-label="Loading page">
                                    <Skeleton className="h-8 w-48" />
                                    <Skeleton className="h-32 w-full" />
                                </div>
                            }
                        >
                            <Outlet />
                        </Suspense>
                    </RouteErrorBoundary>
                </main>
            </div>
        </TooltipProvider>
    );
}