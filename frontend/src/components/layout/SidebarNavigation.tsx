import { ChevronDown } from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router";

import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { adminNavItem, primaryNav, secondaryNav, type NavItem } from "@/config/navigation";
import { useCurrentUser } from "@/hooks/api/usePlatform";
import { cn } from "@/lib/utils";

interface SidebarNavigationProps {
    collapsed: boolean;
    /** Called after a link is chosen (the mobile sheet uses it to close itself). */
    onNavigate?: () => void;
    /** Called when a collapsed sidebar needs to open to show a submenu. */
    onRequestExpand?: () => void;
}

function linkClass(isActive: boolean, collapsed: boolean): string {
    return cn(
        "flex h-9 w-full items-center gap-3 rounded-md px-3 text-sm font-medium transition-colors",
        collapsed && "justify-center px-0",
        isActive
            ? "bg-sidebar-accent font-semibold text-sidebar-accent-foreground"
            : "text-sidebar-muted-foreground hover:bg-sidebar-accent/60 hover:text-sidebar-foreground",
    );
}

interface NavItemLinkProps {
    item: NavItem;
    collapsed: boolean;
    onNavigate?: () => void;
}

function NavItemLink({ item, collapsed, onNavigate }: NavItemLinkProps) {
    const Icon = item.icon;
    const link = (
        <NavLink
            to={item.path}
            end={!item.children}
            onClick={onNavigate}
            aria-label={collapsed ? item.label : undefined}
            className={({ isActive }) => linkClass(isActive, collapsed)}
        >
            <Icon className="size-4 shrink-0" aria-hidden="true" />
            {!collapsed && <span className="truncate">{item.label}</span>}
        </NavLink>
    );

    if (!collapsed) return link;

    return (
        <Tooltip>
            <TooltipTrigger asChild>{link}</TooltipTrigger>
            <TooltipContent side="right">{item.label}</TooltipContent>
        </Tooltip>
    );
}

interface NavGroupProps extends NavItemLinkProps {
    item: NavItem & { children: NavItem[] };
    onRequestExpand?: () => void;
}

function NavGroup({ item, collapsed, onNavigate, onRequestExpand }: NavGroupProps) {
    const { pathname } = useLocation();
    const groupActive = pathname === item.path || pathname.startsWith(`${item.path}/`);
    const [open, setOpen] = useState(groupActive);

    // Open the submenu automatically when navigating into the group.
    useEffect(() => {
        if (groupActive) setOpen(true);
    }, [groupActive]);

    const Icon = item.icon;

    if (collapsed) {
        return (
            <Tooltip>
                <TooltipTrigger asChild>
                    <button
                        type="button"
                        aria-label={`${item.label} (expand sidebar to see sections)`}
                        onClick={() => {
                            setOpen(true);
                            onRequestExpand?.();
                        }}
                        className={linkClass(groupActive, true)}
                    >
                        <Icon className="size-4 shrink-0" aria-hidden="true" />
                    </button>
                </TooltipTrigger>
                <TooltipContent side="right">{item.label}</TooltipContent>
            </Tooltip>
        );
    }

    return (
        <Collapsible open={open} onOpenChange={setOpen}>
            <div className="flex items-center gap-1">
                <div className="min-w-0 flex-1">
                    <NavItemLink item={item} collapsed={false} onNavigate={onNavigate} />
                </div>
                <CollapsibleTrigger asChild>
                    <Button
                        variant="ghost"
                        size="icon"
                        className="size-8 shrink-0 text-sidebar-muted-foreground"
                        aria-label={`${open ? "Collapse" : "Expand"} ${item.label} menu`}
                    >
                        <ChevronDown className={cn("transition-transform", open && "rotate-180")} aria-hidden="true" />
                    </Button>
                </CollapsibleTrigger>
            </div>
            <CollapsibleContent>
                <ul className="mt-1 ml-5 space-y-1 border-l border-sidebar-border pl-2">
                    {item.children.map((child) => (
                        <li key={child.id}>
                            <NavItemLink item={child} collapsed={false} onNavigate={onNavigate} />
                        </li>
                    ))}
                </ul>
            </CollapsibleContent>
        </Collapsible>
    );
}

export function SidebarNavigation({ collapsed, onNavigate, onRequestExpand }: SidebarNavigationProps) {
    const currentUser = useCurrentUser();
    const isPlatformAdmin = Boolean(currentUser.data?.roles?.includes("platform_admin"));

    return (
        <nav aria-label="Main navigation" className="flex min-h-0 flex-1 flex-col">
            <div className="flex-1 overflow-x-hidden overflow-y-auto p-3">
                <ul className="space-y-1">
                    {primaryNav.map((item) => (
                        <li key={item.id}>
                            {item.children ? (
                                <NavGroup
                                    item={{ ...item, children: item.children }}
                                    collapsed={collapsed}
                                    onNavigate={onNavigate}
                                    onRequestExpand={onRequestExpand}
                                />
                            ) : (
                                <NavItemLink item={item} collapsed={collapsed} onNavigate={onNavigate} />
                            )}
                        </li>
                    ))}
                </ul>
            </div>
            <div className="border-t border-sidebar-border p-3">
                <ul className="space-y-1">
                    {secondaryNav.map((item) => (
                        <li key={item.id}>
                            <NavItemLink item={item} collapsed={collapsed} onNavigate={onNavigate} />
                        </li>
                    ))}
                    {isPlatformAdmin ? (
                        <li key={adminNavItem.id}>
                            <NavItemLink item={adminNavItem} collapsed={collapsed} onNavigate={onNavigate} />
                        </li>
                    ) : null}
                </ul>
            </div>
        </nav>
    );
}