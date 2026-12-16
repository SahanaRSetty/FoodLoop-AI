import { LogIn, LogOut, Settings, User } from "lucide-react";
import { Link, useNavigate } from "react-router";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuItem,
    DropdownMenuLabel,
    DropdownMenuSeparator,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useCurrentUser, useLogout } from "@/hooks/api/usePlatform";

function getInitials(name: string): string {
    const parts = name.trim().split(/\s+/).filter(Boolean);
    if (parts.length === 0) return "U";
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function UserMenu() {
    const currentUser = useCurrentUser();
    const logout = useLogout();
    const navigate = useNavigate();
    const user = currentUser.data ?? null;

    const handleSignOut = () => {
        logout.mutate(undefined, {
            onSettled: () => {
                void navigate("/settings");
            },
        });
    };

    return (
        <DropdownMenu>
            <DropdownMenuTrigger asChild>
                <Button
                    variant="ghost"
                    size="icon"
                    className="rounded-full"
                    aria-label={user ? `Account menu (${user.full_name})` : "Account menu (not signed in)"}
                >
                    <Avatar className="size-8">
                        <AvatarFallback>
                            {user ? (
                                <span className="text-xs font-medium">{getInitials(user.full_name)}</span>
                            ) : (
                                <User className="size-4" aria-hidden="true" />
                            )}
                        </AvatarFallback>
                    </Avatar>
                </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-64">
                {user ? (
                    <>
                        <DropdownMenuLabel className="space-y-1">
                            <span className="block truncate font-medium">{user.full_name}</span>
                            <span className="block truncate text-xs font-normal text-muted-foreground">
                                {user.email}
                            </span>
                            {user.roles?.length ? (
                                <div className="flex flex-wrap gap-1 pt-1">
                                    {user.roles.map((r) => (
                                        <Badge key={r} variant="secondary" className="text-[10px]">
                                            {r}
                                        </Badge>
                                    ))}
                                </div>
                            ) : null}
                        </DropdownMenuLabel>
                        {logout.isError ? (
                            <div role="alert" className="px-2 py-1 text-xs text-destructive">
                                {logout.error instanceof Error
                                    ? logout.error.message
                                    : "Sign out request failed; local session cleared."}
                            </div>
                        ) : null}
                        <DropdownMenuSeparator />
                        <DropdownMenuItem asChild>
                            <Link to="/settings">
                                <Settings aria-hidden="true" />
                                Settings
                            </Link>
                        </DropdownMenuItem>
                        <DropdownMenuItem disabled={logout.isPending} onSelect={handleSignOut}>
                            <LogOut aria-hidden="true" />
                            {logout.isPending ? "Signing out…" : "Sign out"}
                        </DropdownMenuItem>
                    </>
                ) : (
                    <>
                        <DropdownMenuLabel>
                            <span className="block">Not signed in</span>
                            <span className="block text-xs font-normal text-muted-foreground">
                                Sign in on Settings to access protected workflows.
                            </span>
                        </DropdownMenuLabel>
                        <DropdownMenuSeparator />
                        <DropdownMenuItem asChild>
                            <Link to="/settings">
                                <LogIn aria-hidden="true" />
                                Sign in
                            </Link>
                        </DropdownMenuItem>
                        <DropdownMenuItem asChild>
                            <Link to="/settings">
                                <Settings aria-hidden="true" />
                                Settings
                            </Link>
                        </DropdownMenuItem>
                    </>
                )}
            </DropdownMenuContent>
        </DropdownMenu>
    );
}
