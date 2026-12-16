import { Leaf } from "lucide-react";

import { SidebarNavigation } from "@/components/layout/SidebarNavigation";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";

interface AppSidebarProps {
    collapsed: boolean;
    mobileOpen: boolean;
    onMobileOpenChange: (open: boolean) => void;
    onRequestExpand: () => void;
}

interface SidebarContentProps {
    collapsed: boolean;
    /** Leave room for the sheet's close button. */
    reserveCloseButton?: boolean;
    onNavigate?: () => void;
    onRequestExpand?: () => void;
}

function SidebarContent({ collapsed, reserveCloseButton = false, onNavigate, onRequestExpand }: SidebarContentProps) {
    return (
        <div className="flex h-full min-h-0 flex-col">
            <div
                className={cn(
                    "flex h-16 shrink-0 items-center gap-3 border-b border-sidebar-border",
                    collapsed ? "justify-center px-2" : "px-4",
                    reserveCloseButton && "pr-12",
                )}
            >
                <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                    <Leaf className="size-5" aria-hidden="true" />
                </div>
                {!collapsed && (
                    <div className="min-w-0">
                        <p className="truncate text-sm leading-tight font-semibold">FoodLoop AI</p>
                        <p className="truncate text-xs text-sidebar-muted-foreground">Intelligent Food Redistribution</p>
                    </div>
                )}
            </div>
            <SidebarNavigation collapsed={collapsed} onNavigate={onNavigate} onRequestExpand={onRequestExpand} />
        </div>
    );
}

export function AppSidebar({ collapsed, mobileOpen, onMobileOpenChange, onRequestExpand }: AppSidebarProps) {
    return (
        <>
            {/* Desktop: fixed sidebar */}
            <aside
                className={cn(
                    "fixed inset-y-0 left-0 z-30 hidden border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-200 lg:block",
                    collapsed ? "w-16" : "w-64",
                )}
            >
                <SidebarContent collapsed={collapsed} onRequestExpand={onRequestExpand} />
            </aside>

            {/* Tablet and mobile: slide-over */}
            <Sheet open={mobileOpen} onOpenChange={onMobileOpenChange}>
                <SheetContent
                    side="left"
                    className="w-72 gap-0 border-sidebar-border bg-sidebar p-0 text-sidebar-foreground sm:max-w-72 lg:hidden"
                >
                    <SheetTitle className="sr-only">Navigation</SheetTitle>
                    <SheetDescription className="sr-only">Main navigation for FoodLoop AI.</SheetDescription>
                    <SidebarContent collapsed={false} reserveCloseButton onNavigate={() => onMobileOpenChange(false)} />
                </SheetContent>
            </Sheet>
        </>
    );
}