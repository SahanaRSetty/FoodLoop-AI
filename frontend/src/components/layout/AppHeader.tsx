import { Menu, PanelLeftClose, PanelLeftOpen, Search } from "lucide-react";

import { Breadcrumbs } from "@/components/layout/Breadcrumbs";
import { NotificationButton } from "@/components/layout/NotificationButton";
import { SimulationBadge } from "@/components/layout/SimulationBadge";
import { UserMenu } from "@/components/layout/UserMenu";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

interface AppHeaderProps {
    collapsed: boolean;
    onToggleSidebar: () => void;
    onOpenMobileNav: () => void;
}

/**
 * Search is visible but disabled: there is nothing to search yet.
 * The disabled controls use pointer-events-none so hover reaches the wrapper and the tooltip opens
 * (browsers do not fire hover events on disabled form controls).
 */
function HeaderSearch() {
    return (
        <Tooltip>
            <TooltipTrigger asChild>
                <div tabIndex={0} role="group" aria-label="Search (coming soon)" className="hidden rounded-md sm:block">
                    <div className="relative hidden md:block">
                        <Search
                            className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
                            aria-hidden="true"
                        />
                        <Input disabled aria-label="Search" placeholder="Search" className="pointer-events-none w-56 pl-8 lg:w-64" />
                    </div>
                    <Button disabled variant="ghost" size="icon" className="md:hidden" aria-label="Search">
                        <Search aria-hidden="true" />
                    </Button>
                </div>
            </TooltipTrigger>
            <TooltipContent>Search is coming soon</TooltipContent>
        </Tooltip>
    );
}

export function AppHeader({ collapsed, onToggleSidebar, onOpenMobileNav }: AppHeaderProps) {
    return (
        <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center gap-2 border-b bg-background/90 px-4 backdrop-blur sm:gap-3 sm:px-6">
            <Button variant="ghost" size="icon" className="lg:hidden" onClick={onOpenMobileNav} aria-label="Open navigation menu">
                <Menu aria-hidden="true" />
            </Button>

            <Tooltip>
                <TooltipTrigger asChild>
                    <Button
                        variant="ghost"
                        size="icon"
                        className="hidden lg:inline-flex"
                        onClick={onToggleSidebar}
                        aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                    >
                        {collapsed ? <PanelLeftOpen aria-hidden="true" /> : <PanelLeftClose aria-hidden="true" />}
                    </Button>
                </TooltipTrigger>
                <TooltipContent>{collapsed ? "Expand sidebar" : "Collapse sidebar"}</TooltipContent>
            </Tooltip>

            <div className="min-w-0 flex-1">
                <Breadcrumbs />
            </div>

            <HeaderSearch />
            <SimulationBadge />
            <NotificationButton />
            <UserMenu />
        </header>
    );
}