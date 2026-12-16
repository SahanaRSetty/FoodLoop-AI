import { Bell, BellOff } from "lucide-react";

import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuLabel,
    DropdownMenuSeparator,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

/** No backend notifications API exists yet; no count badge or synthetic items are shown. */
export function NotificationButton() {
    return (
        <DropdownMenu>
            <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" aria-label="Notifications (not yet available)">
                    <Bell aria-hidden="true" />
                </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-80 max-w-[calc(100vw-2rem)]">
                <DropdownMenuLabel className="flex items-center justify-between">
                    <span>Notifications</span>
                    <Badge variant="outline" className="text-[10px]">
                        Not yet available
                    </Badge>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <EmptyState
                    compact
                    icon={BellOff}
                    title="Notifications not yet available"
                    description="No notifications backend API is configured yet. Updates about donations, matches, and deliveries will appear here once available."
                />
            </DropdownMenuContent>
        </DropdownMenu>
    );
}
