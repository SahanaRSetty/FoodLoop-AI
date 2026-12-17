import { Bell, BellOff, Check, CheckCheck, Trash2 } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";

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
import {
    NOTIFICATION_CATEGORY_LABELS,
    type NotificationCategory,
    type NotificationItemRecord,
    useDeleteNotification,
    useMarkAllNotificationsRead,
    useMarkNotificationRead,
    useNotifications,
    useUnreadNotificationCount,
} from "@/hooks/api/useNotifications";
import { useCurrentUser } from "@/hooks/api/usePlatform";
import { cn } from "@/lib/utils";

const CATEGORIES: Array<{ value: NotificationCategory | null; label: string }> = [
    { value: null, label: "All" },
    { value: "donations", label: "Donations" },
    { value: "food_safety", label: "Food Safety" },
    { value: "ngo_matching", label: "NGO Matching" },
    { value: "logistics", label: "Logistics" },
    { value: "verification", label: "Verification" },
    { value: "ai_agents", label: "AI Agents" },
    { value: "account", label: "Account" },
];

function isSafeInternalPath(path: string | null): path is string {
    return Boolean(path && path.startsWith("/") && !path.startsWith("//") && !path.includes("://"));
}

function formatTimestamp(iso: string): string {
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
    });
}

export function NotificationButton() {
    const navigate = useNavigate();
    const currentUser = useCurrentUser();
    const isAuthenticated = Boolean(currentUser.data);

    const [open, setOpen] = useState(false);
    const [selectedCategory, setSelectedCategory] = useState<NotificationCategory | null>(null);
    const [limit, setLimit] = useState(10);

    const unreadQuery = useUnreadNotificationCount(isAuthenticated);
    const listQuery = useNotifications({
        category: selectedCategory,
        limit,
        offset: 0,
        enabled: isAuthenticated && open,
    });
    const markRead = useMarkNotificationRead();
    const markAllRead = useMarkAllNotificationsRead();
    const deleteNotif = useDeleteNotification();

    const unreadCount = isAuthenticated ? (unreadQuery.data?.unread_count ?? 0) : 0;
    const items = listQuery.data?.items ?? [];
    const total = listQuery.data?.total ?? 0;

    const handleOpenItem = (item: NotificationItemRecord) => {
        if (!item.is_read && !markRead.isPending) {
            markRead.mutate(item.id);
        }
        if (isSafeInternalPath(item.action_url)) {
            setOpen(false);
            void navigate(item.action_url);
        }
    };

    return (
        <DropdownMenu open={open} onOpenChange={setOpen}>
            <DropdownMenuTrigger asChild>
                <Button
                    variant="ghost"
                    size="icon"
                    className="relative"
                    aria-label={
                        isAuthenticated
                            ? `Notifications (${unreadCount} unread)`
                            : "Notifications (sign in required)"
                    }
                >
                    <Bell aria-hidden="true" />
                    {isAuthenticated && unreadCount > 0 ? (
                        <span
                            data-testid="notification-unread-badge"
                            className="absolute -top-0.5 -right-0.5 flex min-w-4 h-4 items-center justify-center rounded-full bg-primary px-1 text-[10px] font-semibold text-primary-foreground"
                        >
                            {unreadCount > 99 ? "99+" : unreadCount}
                        </span>
                    ) : null}
                </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-96 max-w-[calc(100vw-2rem)] p-0">
                <DropdownMenuLabel className="flex items-center justify-between px-3 py-2.5">
                    <div className="flex items-center gap-2">
                        <span>Notifications</span>
                        {isAuthenticated && unreadCount > 0 ? (
                            <Badge variant="secondary" className="text-[10px]">
                                {unreadCount} unread
                            </Badge>
                        ) : null}
                    </div>
                    {isAuthenticated && unreadCount > 0 ? (
                        <Button
                            size="sm"
                            variant="ghost"
                            className="h-7 px-2 text-xs"
                            disabled={markAllRead.isPending}
                            onClick={() => markAllRead.mutate()}
                        >
                            <CheckCheck className="mr-1 size-3.5" aria-hidden="true" />
                            Mark all read
                        </Button>
                    ) : null}
                </DropdownMenuLabel>
                <DropdownMenuSeparator className="my-0" />

                {!isAuthenticated ? (
                    <div className="p-3">
                        <EmptyState
                            compact
                            icon={BellOff}
                            title="Sign in to view notifications"
                            description="Notifications for donations, safety reviews, NGO matches, and deliveries appear here once signed in."
                        />
                    </div>
                ) : (
                    <>
                        <div className="flex flex-wrap gap-1 border-b px-3 py-2">
                            {CATEGORIES.map((cat) => {
                                const active = selectedCategory === cat.value;
                                return (
                                    <Button
                                        key={cat.label}
                                        size="sm"
                                        variant={active ? "default" : "outline"}
                                        className="h-6 px-2 text-[11px]"
                                        onClick={() => {
                                            setSelectedCategory(cat.value);
                                            setLimit(10);
                                        }}
                                    >
                                        {cat.label}
                                    </Button>
                                );
                            })}
                        </div>

                        <div className="max-h-80 overflow-y-auto divide-y">
                            {listQuery.isLoading ? (
                                <div className="p-4 text-center text-xs text-muted-foreground" role="status">
                                    Loading notifications…
                                </div>
                            ) : listQuery.isError ? (
                                <div className="p-4 text-center space-y-2" role="alert">
                                    <p className="text-xs text-destructive">
                                        {listQuery.error instanceof Error
                                            ? listQuery.error.message
                                            : "Failed to load notifications."}
                                    </p>
                                    <Button size="sm" variant="outline" onClick={() => void listQuery.refetch()}>
                                        Retry
                                    </Button>
                                </div>
                            ) : items.length === 0 ? (
                                <div className="p-3">
                                    <EmptyState
                                        compact
                                        icon={Bell}
                                        title="No notifications"
                                        description="You're all caught up."
                                    />
                                </div>
                            ) : (
                                items.map((item) => (
                                    <div
                                        key={item.id}
                                        className={cn(
                                            "flex items-start justify-between gap-2 px-3 py-2.5 text-xs transition-colors",
                                            item.is_read ? "bg-background" : "bg-primary/5",
                                        )}
                                    >
                                        <button
                                            type="button"
                                            className="flex-1 text-left space-y-1 focus:outline-none"
                                            onClick={() => handleOpenItem(item)}
                                        >
                                            <div className="flex items-center gap-1.5">
                                                {!item.is_read ? (
                                                    <span
                                                        className="size-1.5 shrink-0 rounded-full bg-primary"
                                                        aria-label="Unread"
                                                    />
                                                ) : null}
                                                <span className={cn("line-clamp-1", !item.is_read && "font-semibold")}>
                                                    {item.title}
                                                </span>
                                            </div>
                                            <p className="text-muted-foreground line-clamp-2">{item.message}</p>
                                            <div className="flex items-center gap-2 text-[10px] text-muted-foreground">
                                                <span>{NOTIFICATION_CATEGORY_LABELS[item.category]}</span>
                                                <span>·</span>
                                                <span>{formatTimestamp(item.created_at)}</span>
                                            </div>
                                        </button>
                                        <div className="flex shrink-0 items-center gap-1">
                                            {!item.is_read ? (
                                                <Button
                                                    size="icon"
                                                    variant="ghost"
                                                    className="size-6"
                                                    aria-label={`Mark "${item.title}" as read`}
                                                    disabled={markRead.isPending}
                                                    onClick={() => markRead.mutate(item.id)}
                                                >
                                                    <Check className="size-3.5" aria-hidden="true" />
                                                </Button>
                                            ) : null}
                                            <Button
                                                size="icon"
                                                variant="ghost"
                                                className="size-6 text-muted-foreground hover:text-destructive"
                                                aria-label={`Dismiss "${item.title}"`}
                                                disabled={deleteNotif.isPending}
                                                onClick={() => deleteNotif.mutate(item.id)}
                                            >
                                                <Trash2 className="size-3.5" aria-hidden="true" />
                                            </Button>
                                        </div>
                                    </div>
                                ))
                            )}
                        </div>

                        {items.length < total ? (
                            <div className="border-t p-2 text-center">
                                <Button
                                    size="sm"
                                    variant="ghost"
                                    className="h-7 w-full text-xs"
                                    onClick={() => setLimit((prev) => prev + 10)}
                                >
                                    Load more ({total - items.length} remaining)
                                </Button>
                            </div>
                        ) : null}
                    </>
                )}
            </DropdownMenuContent>
        </DropdownMenu>
    );
}
