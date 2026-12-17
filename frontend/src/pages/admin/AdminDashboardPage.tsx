import { Building2, ClipboardList, KeyRound, Radio, ShieldAlert, ShieldCheck, Users } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { PageContainer } from "@/components/layout/PageContainer";
import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useAdminAudit, useAdminOrganisationDetail, useAdminOrganisations, useAdminOverview, useAdminRoles, useAdminUserDetail, useAdminUsers, useAssignUserRole, useReactivateOrganisation, useReactivateUser, useRevokeUserRole, useSuspendOrganisation, useSuspendUser } from "@/hooks/api/useAdmin";
import { useTransportBookingStats, useTransportProviderStatus } from "@/hooks/api/useBookings";
import { useCurrentUser } from "@/hooks/api/usePlatform";
import { GpsDeviceManager } from "@/pages/logistics/GpsDeviceManager";

type AdminTab = "overview" | "users" | "organisations" | "roles" | "gps" | "audit";

type ConfirmAction =
    | { kind: "suspend_user"; userId: string; label: string }
    | { kind: "reactivate_user"; userId: string; label: string }
    | { kind: "suspend_org"; organisationId: string; label: string }
    | { kind: "reactivate_org"; organisationId: string; label: string }
    | { kind: "assign_role"; userId: string; roleName: string; label: string }
    | { kind: "revoke_role"; userId: string; roleId: string; roleName: string; label: string };

export function AdminDashboardPage() {
    const currentUser = useCurrentUser();
    const isPlatformAdmin = Boolean(currentUser.data?.roles?.includes("platform_admin"));

    const [activeTab, setActiveTab] = useState<AdminTab>("overview");
    const [userSearch, setUserSearch] = useState("");
    const [userActiveFilter, setUserActiveFilter] = useState<"all" | "active" | "suspended">("all");
    const [selectedUserId, setSelectedUserId] = useState<string | undefined>(undefined);

    const [orgSearch, setOrgSearch] = useState("");
    const [orgStatusFilter, setOrgStatusFilter] = useState<"all" | "active" | "suspended">("all");
    const [selectedOrgId, setSelectedOrgId] = useState<string | undefined>(undefined);

    const [roleToAssign, setRoleToAssign] = useState("human_reviewer");
    const [auditEntityFilter, setAuditEntityFilter] = useState("");
    const [auditActionFilter, setAuditActionFilter] = useState("");

    const [confirmAction, setConfirmAction] = useState<ConfirmAction | null>(null);
    const [actionReason, setActionReason] = useState("");
    const [actionFeedback, setActionFeedback] = useState<string | null>(null);

    const overviewQuery = useAdminOverview(isPlatformAdmin);
    const providerStatusQuery = useTransportProviderStatus(isPlatformAdmin);
    const bookingStatsQuery = useTransportBookingStats(isPlatformAdmin);
    const usersQuery = useAdminUsers(
        {
            q: userSearch.trim() || undefined,
            is_active:
                userActiveFilter === "all" ? undefined : userActiveFilter === "active",
            limit: 25,
            offset: 0,
        },
        isPlatformAdmin,
    );
    const userDetailQuery = useAdminUserDetail(selectedUserId, isPlatformAdmin);
    const orgsQuery = useAdminOrganisations(
        {
            q: orgSearch.trim() || undefined,
            is_active:
                orgStatusFilter === "all" ? undefined : orgStatusFilter === "active",
            limit: 25,
            offset: 0,
        },
        isPlatformAdmin,
    );
    const orgDetailQuery = useAdminOrganisationDetail(selectedOrgId, isPlatformAdmin);
    const rolesQuery = useAdminRoles(isPlatformAdmin);
    const auditQuery = useAdminAudit(
        {
            entity_type: auditEntityFilter.trim() || undefined,
            action: auditActionFilter.trim() || undefined,
            limit: 25,
            offset: 0,
        },
        isPlatformAdmin,
    );

    const suspendUser = useSuspendUser();
    const reactivateUser = useReactivateUser();
    const suspendOrg = useSuspendOrganisation();
    const reactivateOrg = useReactivateOrganisation();
    const assignRole = useAssignUserRole();
    const revokeRole = useRevokeUserRole();

    if (currentUser.isLoading) {
        return (
            <PageContainer title="Platform Administration" className="space-y-4">
                <Skeleton className="h-28 w-full" />
            </PageContainer>
        );
    }

    if (!currentUser.data || !isPlatformAdmin) {
        return (
            <PageContainer
                title="Platform Administration"
                description="Restricted to authorised platform_admin accounts."
            >
                <Card>
                    <CardContent className="pt-6 space-y-4">
                        <EmptyState
                            icon={ShieldAlert}
                            title="Platform administrator access required"
                            description="You must be signed in with the dedicated platform_admin role to access global user, organisation, role, and audit controls."
                        />
                        <div className="flex justify-center">
                            <Button asChild variant="outline">
                                <Link to="/">Return to Overview</Link>
                            </Button>
                        </div>
                    </CardContent>
                </Card>
            </PageContainer>
        );
    }

    const isPendingMutation =
        suspendUser.isPending ||
        reactivateUser.isPending ||
        suspendOrg.isPending ||
        reactivateOrg.isPending ||
        assignRole.isPending ||
        revokeRole.isPending;

    const handleConfirmSubmit = async () => {
        if (!confirmAction) return;
        const reason = actionReason.trim();
        if (reason.length < 5) return;
        setActionFeedback(null);

        try {
            if (confirmAction.kind === "suspend_user") {
                await suspendUser.mutateAsync({ userId: confirmAction.userId, reason });
                setActionFeedback(`Suspended user ${confirmAction.label}.`);
            } else if (confirmAction.kind === "reactivate_user") {
                await reactivateUser.mutateAsync({ userId: confirmAction.userId, reason });
                setActionFeedback(`Reactivated user ${confirmAction.label}.`);
            } else if (confirmAction.kind === "suspend_org") {
                await suspendOrg.mutateAsync({
                    organisationId: confirmAction.organisationId,
                    reason,
                });
                setActionFeedback(`Suspended organisation ${confirmAction.label}.`);
            } else if (confirmAction.kind === "reactivate_org") {
                await reactivateOrg.mutateAsync({
                    organisationId: confirmAction.organisationId,
                    reason,
                });
                setActionFeedback(`Reactivated organisation ${confirmAction.label}.`);
            } else if (confirmAction.kind === "assign_role") {
                await assignRole.mutateAsync({
                    userId: confirmAction.userId,
                    roleName: confirmAction.roleName,
                    reason,
                    confirm: true,
                });
                setActionFeedback(`Assigned role ${confirmAction.roleName} to ${confirmAction.label}.`);
            } else if (confirmAction.kind === "revoke_role") {
                await revokeRole.mutateAsync({
                    userId: confirmAction.userId,
                    roleId: confirmAction.roleId,
                    reason,
                });
                setActionFeedback(`Revoked role ${confirmAction.roleName} from ${confirmAction.label}.`);
            }
            setConfirmAction(null);
            setActionReason("");
        } catch (err) {
            setActionFeedback(err instanceof Error ? err.message : "Administrative action failed.");
        }
    };

    return (
        <PageContainer
            title="Platform Administration"
            description="Platform-wide governance for user accounts, organisations, RBAC role assignments, and immutable audit history."
            className="space-y-6"
        >
            <div className="flex flex-wrap gap-2" role="tablist" aria-label="Administration sections">
                {(
                    [
                        { id: "overview", label: "Overview", icon: ShieldCheck },
                        { id: "users", label: "Users", icon: Users },
                        { id: "organisations", label: "Organisations", icon: Building2 },
                        { id: "roles", label: "Roles & RBAC", icon: KeyRound },
                        { id: "gps", label: "GPS Devices", icon: Radio },
                        { id: "audit", label: "Audit Log", icon: ClipboardList },
                    ] as const
                ).map((tab) => {
                    const Icon = tab.icon;
                    return (
                        <Button
                            key={tab.id}
                            role="tab"
                            aria-selected={activeTab === tab.id}
                            variant={activeTab === tab.id ? "default" : "outline"}
                            size="sm"
                            onClick={() => setActiveTab(tab.id)}
                        >
                            <Icon className="mr-1.5 size-4" aria-hidden="true" />
                            {tab.label}
                        </Button>
                    );
                })}
            </div>

            {actionFeedback ? (
                <div className="rounded-md border bg-muted/50 px-3 py-2 text-sm" role="status">
                    {actionFeedback}
                </div>
            ) : null}

            {activeTab === "overview" ? (
                <div className="space-y-4">
                    {overviewQuery.isLoading ? (
                        <Skeleton className="h-32 w-full" />
                    ) : overviewQuery.isError ? (
                        <p className="text-sm text-destructive">{overviewQuery.error.message}</p>
                    ) : overviewQuery.data ? (
                        <>
                            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                                <Card>
                                    <CardHeader className="pb-2">
                                        <CardDescription>Total Users</CardDescription>
                                        <CardTitle className="text-2xl">
                                            {overviewQuery.data.total_users}
                                        </CardTitle>
                                    </CardHeader>
                                    <CardContent className="text-xs text-muted-foreground">
                                        {overviewQuery.data.active_users} active ·{" "}
                                        {overviewQuery.data.suspended_users} suspended
                                    </CardContent>
                                </Card>
                                <Card>
                                    <CardHeader className="pb-2">
                                        <CardDescription>Email Verification</CardDescription>
                                        <CardTitle className="text-2xl">
                                            {overviewQuery.data.email_verified_users}
                                        </CardTitle>
                                    </CardHeader>
                                    <CardContent className="text-xs text-muted-foreground">
                                        {overviewQuery.data.unverified_users} unverified
                                    </CardContent>
                                </Card>
                                <Card>
                                    <CardHeader className="pb-2">
                                        <CardDescription>Organisations</CardDescription>
                                        <CardTitle className="text-2xl">
                                            {overviewQuery.data.total_organisations}
                                        </CardTitle>
                                    </CardHeader>
                                    <CardContent className="text-xs text-muted-foreground">
                                        {overviewQuery.data.active_organisations} active ·{" "}
                                        {overviewQuery.data.suspended_organisations} suspended
                                    </CardContent>
                                </Card>
                                <Card>
                                    <CardHeader className="pb-2">
                                        <CardDescription>NGO Verification</CardDescription>
                                        <CardTitle className="text-sm font-medium">
                                            {Object.entries(overviewQuery.data.ngo_verification_summary)
                                                .map(([k, v]) => `${k}: ${v}`)
                                                .join(" · ") || "No NGOs registered"}
                                        </CardTitle>
                                    </CardHeader>
                                    <CardContent className="text-xs text-muted-foreground">
                                        Human verification gates remain enforced
                                    </CardContent>
                                </Card>
                            </div>

                            <Card>
                                <CardHeader>
                                    <CardTitle className="text-base">
                                        Transport Provider & Sandbox Bookings (DEMO)
                                    </CardTitle>
                                    <CardDescription>
                                        Live external transport booking is intentionally disabled.
                                    </CardDescription>
                                </CardHeader>
                                <CardContent className="text-xs space-y-2">
                                    {providerStatusQuery.data ? (
                                        <div className="flex flex-wrap gap-1.5">
                                            <Badge variant="secondary">
                                                Mode: {providerStatusQuery.data.active_mode}
                                            </Badge>
                                            <Badge variant="outline">
                                                Provider: {providerStatusQuery.data.active_provider_id}
                                            </Badge>
                                            <Badge variant="outline">
                                                Sandbox: {providerStatusQuery.data.sandbox_healthy ? "Healthy" : "Degraded"}
                                            </Badge>
                                        </div>
                                    ) : null}
                                    {bookingStatsQuery.data ? (
                                        <p className="text-muted-foreground">
                                            Total: {bookingStatsQuery.data.total_bookings} · Active:{" "}
                                            {bookingStatsQuery.data.active_bookings} · Confirmed:{" "}
                                            {bookingStatsQuery.data.confirmed_bookings} · Cancelled:{" "}
                                            {bookingStatsQuery.data.cancelled_bookings} · Failed:{" "}
                                            {bookingStatsQuery.data.failed_bookings}
                                        </p>
                                    ) : null}
                                </CardContent>
                            </Card>

                            <Card>
                                <CardHeader>
                                    <CardTitle className="text-base">Recent Governance Activity</CardTitle>
                                </CardHeader>
                                <CardContent>
                                    {overviewQuery.data.recent_admin_activity.length === 0 ? (
                                        <EmptyState
                                            icon={ClipboardList}
                                            title="No recent administrative events"
                                            description="Suspensions, reactivations, and role changes appear here."
                                        />
                                    ) : (
                                        <ul className="space-y-2 text-xs">
                                            {overviewQuery.data.recent_admin_activity.map((ev) => (
                                                <li
                                                    key={ev.id}
                                                    className="flex flex-wrap items-center justify-between gap-2 rounded border p-2.5"
                                                >
                                                    <div>
                                                        <span className="font-medium">{ev.action}</span>{" "}
                                                        <span className="text-muted-foreground">
                                                            ({ev.entity_type} · {ev.entity_id})
                                                        </span>
                                                        {ev.reason ? (
                                                            <p className="text-muted-foreground mt-0.5">
                                                                Reason: {ev.reason}
                                                            </p>
                                                        ) : null}
                                                    </div>
                                                    <span className="text-muted-foreground">
                                                        {new Date(ev.created_at).toLocaleString()}
                                                    </span>
                                                </li>
                                            ))}
                                        </ul>
                                    )}
                                </CardContent>
                            </Card>
                        </>
                    ) : null}
                </div>
            ) : null}

            {activeTab === "users" ? (
                <div className="grid gap-4 lg:grid-cols-3">
                    <Card className="lg:col-span-2">
                        <CardHeader>
                            <CardTitle className="text-base">Platform Users</CardTitle>
                            <div className="flex flex-wrap gap-2 pt-2">
                                <Input
                                    aria-label="Search users"
                                    placeholder="Search by email or name"
                                    value={userSearch}
                                    onChange={(e) => setUserSearch(e.target.value)}
                                    className="max-w-xs"
                                />
                                <select
                                    aria-label="Filter users by status"
                                    className="h-9 rounded-md border bg-background px-2.5 text-sm"
                                    value={userActiveFilter}
                                    onChange={(e) =>
                                        setUserActiveFilter(
                                            e.target.value as "all" | "active" | "suspended",
                                        )
                                    }
                                >
                                    <option value="all">All statuses</option>
                                    <option value="active">Active</option>
                                    <option value="suspended">Suspended</option>
                                </select>
                            </div>
                        </CardHeader>
                        <CardContent>
                            {usersQuery.isLoading ? (
                                <Skeleton className="h-32 w-full" />
                            ) : usersQuery.data?.items.length === 0 ? (
                                <EmptyState
                                    icon={Users}
                                    title="No matching users"
                                    description="Adjust the search or status filter."
                                />
                            ) : (
                                <ul className="space-y-2 text-xs">
                                    {usersQuery.data?.items.map((u) => (
                                        <li
                                            key={u.id}
                                            className="flex flex-wrap items-center justify-between gap-2 rounded border p-3"
                                        >
                                            <div className="space-y-1">
                                                <div className="flex flex-wrap items-center gap-1.5">
                                                    <span className="font-medium text-sm">
                                                        {u.full_name}
                                                    </span>
                                                    <Badge variant={u.is_active ? "default" : "destructive"}>
                                                        {u.is_active ? "Active" : "Suspended"}
                                                    </Badge>
                                                    <Badge variant="outline">
                                                        {u.email_verified ? "Email verified" : "Unverified"}
                                                    </Badge>
                                                </div>
                                                <p className="text-muted-foreground">{u.email}</p>
                                                <div className="flex flex-wrap gap-1">
                                                    {u.roles.map((r) => (
                                                        <Badge key={r} variant="secondary">
                                                            {r}
                                                        </Badge>
                                                    ))}
                                                </div>
                                            </div>
                                            <div className="flex flex-wrap gap-1.5">
                                                <Button
                                                    size="sm"
                                                    variant="outline"
                                                    onClick={() => setSelectedUserId(u.id)}
                                                >
                                                    Inspect
                                                </Button>
                                                {u.is_active ? (
                                                    <Button
                                                        size="sm"
                                                        variant="destructive"
                                                        onClick={() => {
                                                            setActionReason("");
                                                            setConfirmAction({
                                                                kind: "suspend_user",
                                                                userId: u.id,
                                                                label: u.email,
                                                            });
                                                        }}
                                                    >
                                                        Suspend
                                                    </Button>
                                                ) : (
                                                    <Button
                                                        size="sm"
                                                        onClick={() => {
                                                            setActionReason("");
                                                            setConfirmAction({
                                                                kind: "reactivate_user",
                                                                userId: u.id,
                                                                label: u.email,
                                                            });
                                                        }}
                                                    >
                                                        Reactivate
                                                    </Button>
                                                )}
                                            </div>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </CardContent>
                    </Card>

                    <Card>
                        <CardHeader>
                            <CardTitle className="text-base">User Details</CardTitle>
                        </CardHeader>
                        <CardContent className="text-xs space-y-3">
                            {!selectedUserId ? (
                                <p className="text-muted-foreground">
                                    Select a user to inspect memberships and role history.
                                </p>
                            ) : userDetailQuery.isLoading ? (
                                <Skeleton className="h-24 w-full" />
                            ) : userDetailQuery.data ? (
                                <>
                                    <div>
                                        <p className="font-medium text-sm">
                                            {userDetailQuery.data.full_name}
                                        </p>
                                        <p className="text-muted-foreground">
                                            {userDetailQuery.data.email}
                                        </p>
                                    </div>
                                    <div className="space-y-1">
                                        <p className="font-medium">Organisations</p>
                                        {userDetailQuery.data.memberships.length === 0 ? (
                                            <p className="text-muted-foreground">No memberships</p>
                                        ) : (
                                            userDetailQuery.data.memberships.map((m) => (
                                                <div key={m.id} className="rounded border p-2">
                                                    {m.organisation_name} ({m.org_type}) · {m.role}
                                                </div>
                                            ))
                                        )}
                                    </div>
                                    <div className="space-y-1">
                                        <p className="font-medium">Role Assignments</p>
                                        {userDetailQuery.data.role_assignments.map((ra) => (
                                            <div
                                                key={ra.id}
                                                className="flex items-center justify-between rounded border p-2"
                                            >
                                                <span>
                                                    {ra.role_name} ({ra.is_active ? "active" : "revoked"})
                                                </span>
                                                {ra.is_active ? (
                                                    <Button
                                                        size="sm"
                                                        variant="outline"
                                                        onClick={() => {
                                                            setActionReason("");
                                                            setConfirmAction({
                                                                kind: "revoke_role",
                                                                userId: userDetailQuery.data.id,
                                                                roleId: ra.role_id,
                                                                roleName: ra.role_name,
                                                                label: userDetailQuery.data.email,
                                                            });
                                                        }}
                                                    >
                                                        Revoke
                                                    </Button>
                                                ) : null}
                                            </div>
                                        ))}
                                    </div>
                                    <div className="space-y-1.5 border-t pt-2">
                                        <p className="font-medium">Assign Platform Role</p>
                                        <div className="flex gap-1.5">
                                            <select
                                                aria-label="Select platform role to assign"
                                                className="h-8 flex-1 rounded-md border bg-background px-2 text-xs"
                                                value={roleToAssign}
                                                onChange={(e) => setRoleToAssign(e.target.value)}
                                            >
                                                {(rolesQuery.data ?? []).map((r) => (
                                                    <option key={r.id} value={r.name}>
                                                        {r.name}
                                                    </option>
                                                ))}
                                            </select>
                                            <Button
                                                size="sm"
                                                onClick={() => {
                                                    setActionReason("");
                                                    setConfirmAction({
                                                        kind: "assign_role",
                                                        userId: userDetailQuery.data.id,
                                                        roleName: roleToAssign,
                                                        label: userDetailQuery.data.email,
                                                    });
                                                }}
                                            >
                                                Assign
                                            </Button>
                                        </div>
                                    </div>
                                </>
                            ) : null}
                        </CardContent>
                    </Card>
                </div>
            ) : null}

            {activeTab === "organisations" ? (
                <div className="grid gap-4 lg:grid-cols-3">
                    <Card className="lg:col-span-2">
                        <CardHeader>
                            <CardTitle className="text-base">Organisations</CardTitle>
                            <div className="flex flex-wrap gap-2 pt-2">
                                <Input
                                    aria-label="Search organisations"
                                    placeholder="Search by organisation name"
                                    value={orgSearch}
                                    onChange={(e) => setOrgSearch(e.target.value)}
                                    className="max-w-xs"
                                />
                                <select
                                    aria-label="Filter organisations by status"
                                    className="h-9 rounded-md border bg-background px-2.5 text-sm"
                                    value={orgStatusFilter}
                                    onChange={(e) =>
                                        setOrgStatusFilter(
                                            e.target.value as "all" | "active" | "suspended",
                                        )
                                    }
                                >
                                    <option value="all">All statuses</option>
                                    <option value="active">Active</option>
                                    <option value="suspended">Suspended</option>
                                </select>
                            </div>
                        </CardHeader>
                        <CardContent>
                            {orgsQuery.isLoading ? (
                                <Skeleton className="h-32 w-full" />
                            ) : orgsQuery.data?.items.length === 0 ? (
                                <EmptyState
                                    icon={Building2}
                                    title="No matching organisations"
                                    description="Adjust the search or status filter."
                                />
                            ) : (
                                <ul className="space-y-2 text-xs">
                                    {orgsQuery.data?.items.map((o) => (
                                        <li
                                            key={o.id}
                                            className="flex flex-wrap items-center justify-between gap-2 rounded border p-3"
                                        >
                                            <div className="space-y-1">
                                                <div className="flex flex-wrap items-center gap-1.5">
                                                    <span className="font-medium text-sm">{o.name}</span>
                                                    <Badge variant="outline">{o.org_type}</Badge>
                                                    <Badge variant={o.is_active ? "default" : "destructive"}>
                                                        {o.is_active ? "Active" : "Suspended"}
                                                    </Badge>
                                                    {o.ngo_verification_status ? (
                                                        <Badge variant="secondary">
                                                            NGO: {o.ngo_verification_status}
                                                        </Badge>
                                                    ) : null}
                                                </div>
                                                <p className="text-muted-foreground">
                                                    {o.member_count} member(s)
                                                </p>
                                            </div>
                                            <div className="flex gap-1.5">
                                                <Button
                                                    size="sm"
                                                    variant="outline"
                                                    onClick={() => setSelectedOrgId(o.id)}
                                                >
                                                    Inspect
                                                </Button>
                                                {o.is_active ? (
                                                    <Button
                                                        size="sm"
                                                        variant="destructive"
                                                        onClick={() => {
                                                            setActionReason("");
                                                            setConfirmAction({
                                                                kind: "suspend_org",
                                                                organisationId: o.id,
                                                                label: o.name,
                                                            });
                                                        }}
                                                    >
                                                        Suspend
                                                    </Button>
                                                ) : (
                                                    <Button
                                                        size="sm"
                                                        onClick={() => {
                                                            setActionReason("");
                                                            setConfirmAction({
                                                                kind: "reactivate_org",
                                                                organisationId: o.id,
                                                                label: o.name,
                                                            });
                                                        }}
                                                    >
                                                        Reactivate
                                                    </Button>
                                                )}
                                            </div>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </CardContent>
                    </Card>

                    <Card>
                        <CardHeader>
                            <CardTitle className="text-base">Organisation Details</CardTitle>
                        </CardHeader>
                        <CardContent className="text-xs space-y-3">
                            {!selectedOrgId ? (
                                <p className="text-muted-foreground">
                                    Select an organisation to inspect memberships and verification status.
                                </p>
                            ) : orgDetailQuery.isLoading ? (
                                <Skeleton className="h-24 w-full" />
                            ) : orgDetailQuery.data ? (
                                <>
                                    <div>
                                        <p className="font-medium text-sm">{orgDetailQuery.data.name}</p>
                                        <p className="text-muted-foreground">
                                            Type: {orgDetailQuery.data.org_type}
                                            {orgDetailQuery.data.ngo_verification_status
                                                ? ` · NGO verification: ${orgDetailQuery.data.ngo_verification_status}`
                                                : ""}
                                        </p>
                                    </div>
                                    <div className="space-y-1">
                                        <p className="font-medium">Memberships</p>
                                        {orgDetailQuery.data.memberships.map((m) => (
                                            <div key={m.id} className="rounded border p-2">
                                                {m.user_full_name} ({m.user_email}) · {m.role}
                                            </div>
                                        ))}
                                    </div>
                                </>
                            ) : null}
                        </CardContent>
                    </Card>
                </div>
            ) : null}

            {activeTab === "roles" ? (
                <Card>
                    <CardHeader>
                        <CardTitle className="text-base">Platform Role Catalogue</CardTitle>
                        <CardDescription>
                            Platform-level roles and explicit permission keys. Select a user in the Users
                            tab to assign or revoke roles.
                        </CardDescription>
                    </CardHeader>
                    <CardContent>
                        {rolesQuery.isLoading ? (
                            <Skeleton className="h-32 w-full" />
                        ) : (
                            <div className="grid gap-3 md:grid-cols-2">
                                {(rolesQuery.data ?? []).map((role) => (
                                    <div key={role.id} className="rounded border p-3 text-xs space-y-2">
                                        <div className="flex items-center justify-between">
                                            <span className="font-medium text-sm">{role.name}</span>
                                            <Badge variant={role.is_system ? "secondary" : "outline"}>
                                                {role.is_system ? "System" : "Custom"}
                                            </Badge>
                                        </div>
                                        {role.description ? (
                                            <p className="text-muted-foreground">{role.description}</p>
                                        ) : null}
                                        {role.permissions.length > 0 ? (
                                            <ul className="list-disc pl-4 space-y-0.5 text-muted-foreground">
                                                {role.permissions.map((p) => (
                                                    <li key={p.permission_key}>
                                                        <code>{p.permission_key}</code>
                                                        {p.description ? ` — ${p.description}` : ""}
                                                    </li>
                                                ))}
                                            </ul>
                                        ) : (
                                            <p className="text-muted-foreground">
                                                Scoped by route-level role checks.
                                            </p>
                                        )}
                                    </div>
                                ))}
                            </div>
                        )}
                    </CardContent>
                </Card>
            ) : null}

            {activeTab === "gps" ? <GpsDeviceManager /> : null}

            {activeTab === "audit" ? (
                <Card>
                    <CardHeader>
                        <CardTitle className="text-base">Administrative Audit Log</CardTitle>
                        <div className="flex flex-wrap gap-2 pt-2">
                            <Input
                                aria-label="Filter audit by entity type"
                                placeholder="Entity type (e.g. user, organisation)"
                                value={auditEntityFilter}
                                onChange={(e) => setAuditEntityFilter(e.target.value)}
                                className="max-w-xs"
                            />
                            <Input
                                aria-label="Filter audit by action"
                                placeholder="Action (e.g. user_suspended)"
                                value={auditActionFilter}
                                onChange={(e) => setAuditActionFilter(e.target.value)}
                                className="max-w-xs"
                            />
                        </div>
                    </CardHeader>
                    <CardContent>
                        {auditQuery.isLoading ? (
                            <Skeleton className="h-32 w-full" />
                        ) : auditQuery.data?.items.length === 0 ? (
                            <EmptyState
                                icon={ClipboardList}
                                title="No audit events found"
                                description="Adjust filters or perform an administrative action."
                            />
                        ) : (
                            <ul className="space-y-2 text-xs">
                                {auditQuery.data?.items.map((ev) => (
                                    <li key={ev.id} className="rounded border p-3 space-y-1">
                                        <div className="flex flex-wrap items-center justify-between gap-2">
                                            <span className="font-medium">
                                                {ev.action} · {ev.entity_type} ({ev.entity_id})
                                            </span>
                                            <span className="text-muted-foreground">
                                                {new Date(ev.created_at).toLocaleString()}
                                            </span>
                                        </div>
                                        <p className="text-muted-foreground">
                                            Actor: {ev.actor_type}
                                            {ev.actor_user_id ? ` (${ev.actor_user_id})` : ""}
                                            {ev.reason ? ` · Reason: ${ev.reason}` : ""}
                                        </p>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </CardContent>
                </Card>
            ) : null}

            <Dialog
                open={Boolean(confirmAction)}
                onOpenChange={(open) => {
                    if (!open) {
                        setConfirmAction(null);
                        setActionReason("");
                    }
                }}
            >
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Confirm administrative action</DialogTitle>
                        <DialogDescription>
                            {confirmAction ? `Target: ${confirmAction.label}. ` : ""}
                            This action is recorded in the immutable audit log. Provide a clear reason
                            (minimum 5 characters).
                        </DialogDescription>
                    </DialogHeader>
                    <Input
                        aria-label="Administrative action reason"
                        placeholder="Reason for this administrative action"
                        value={actionReason}
                        onChange={(e) => setActionReason(e.target.value)}
                    />
                    <DialogFooter>
                        <Button
                            variant="outline"
                            onClick={() => {
                                setConfirmAction(null);
                                setActionReason("");
                            }}
                        >
                            Cancel
                        </Button>
                        <Button
                            disabled={isPendingMutation || actionReason.trim().length < 5}
                            onClick={() => void handleConfirmSubmit()}
                        >
                            {isPendingMutation ? "Applying…" : "Confirm action"}
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </PageContainer>
    );
}
