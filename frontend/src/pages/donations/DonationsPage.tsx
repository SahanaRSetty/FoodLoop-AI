import { Package, Plus, Search } from "lucide-react";
import { useMemo, useState } from "react";

import { PageContainer } from "@/components/layout/PageContainer";
import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
    useCancelDonation,
    useDonations,
    useFoodCategories,
    useSubmitDonation,
    type DonationRecord,
} from "@/hooks/api/usePlatform";
import { CreateDonationDialog } from "@/pages/donations/CreateDonationDialog";
import { DonationMatchingPanel } from "@/pages/donations/DonationMatchingPanel";
import { DonationSafetyPanel } from "@/pages/donations/DonationSafetyPanel";

export function DonationsPage() {
    const [search, setSearch] = useState("");
    const [statusFilter, setStatusFilter] = useState("");
    const [offset, setOffset] = useState(0);
    const [selected, setSelected] = useState<DonationRecord | null>(null);
    const [createOpen, setCreateOpen] = useState(false);
    const limit = 10;

    const donationsQuery = useDonations(statusFilter || undefined, offset, limit);
    const categoriesQuery = useFoodCategories();
    const submitMutation = useSubmitDonation();
    const cancelMutation = useCancelDonation();

    const filteredItems = useMemo(() => {
        const items = donationsQuery.data?.items ?? [];
        const q = search.trim().toLowerCase();
        if (!q) return items;
        return items.filter(
            (d) =>
                d.title.toLowerCase().includes(q) ||
                d.status.toLowerCase().includes(q) ||
                d.id.toLowerCase().includes(q),
        );
    }, [donationsQuery.data?.items, search]);

    const total = donationsQuery.data?.total ?? 0;

    return (
        <PageContainer
            title="Donations"
            description="Create, inspect, submit, and track surplus food donations with human-gated safety workflows."
            className="space-y-6"
            actions={
                !donationsQuery.isError ? (
                    <Button onClick={() => setCreateOpen(true)}>
                        <Plus className="size-4 mr-1.5" aria-hidden="true" />
                        Create Donation
                    </Button>
                ) : undefined
            }
        >
            {/* Filters */}
            <Card>
                <CardContent className="flex flex-wrap items-center gap-3 pt-6">
                    <div className="relative flex-1 min-w-48">
                        <Search className="absolute left-2.5 top-2.5 size-4 text-muted-foreground" aria-hidden="true" />
                        <Input
                            placeholder="Search by title, status, or ID…"
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            className="pl-8"
                        />
                    </div>
                    <Input
                        placeholder="Filter status (e.g. draft, approved)"
                        value={statusFilter}
                        onChange={(e) => {
                            setStatusFilter(e.target.value);
                            setOffset(0);
                        }}
                        className="w-56"
                    />
                    <Badge variant="outline">
                        {categoriesQuery.data ? `${categoriesQuery.data.length} categories` : "Categories"}
                    </Badge>
                </CardContent>
            </Card>

            <div className="grid gap-4 lg:grid-cols-3">
                {/* List */}
                <Card className="lg:col-span-2">
                    <CardHeader>
                        <CardTitle className="text-base">Donations</CardTitle>
                        <CardDescription>Showing {filteredItems.length} of {total} total</CardDescription>
                    </CardHeader>
                    <CardContent>
                        {donationsQuery.isLoading ? (
                            <div className="space-y-2">
                                <Skeleton className="h-14 w-full" />
                                <Skeleton className="h-14 w-full" />
                            </div>
                        ) : donationsQuery.isError ? (
                            <EmptyState
                                icon={Package}
                                title="Donations unavailable"
                                description="Sign in with an authorised account to view or manage donations."
                            />
                        ) : filteredItems.length === 0 ? (
                            <EmptyState
                                icon={Package}
                                title="No donations found"
                                description="No donations match the current filters."
                            />
                        ) : (
                            <div className="space-y-2">
                                {filteredItems.map((d) => (
                                    <div
                                        key={d.id}
                                        className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-sm"
                                    >
                                        <div>
                                            <div className="font-medium">{d.title}</div>
                                            <div className="text-xs text-muted-foreground">
                                                {d.total_estimated_weight_kg} kg · {d.items.length} item(s) · Pickup{" "}
                                                {new Date(d.pickup_window_start).toLocaleDateString()}
                                            </div>
                                        </div>
                                        <div className="flex items-center gap-2">
                                            {d.is_demo ? <Badge variant="outline">DEMO</Badge> : null}
                                            <Badge variant="secondary">{d.status}</Badge>
                                            <Button size="sm" variant="outline" onClick={() => setSelected(d)}>
                                                Details
                                            </Button>
                                            {d.status === "draft" ? (
                                                <Button
                                                    size="sm"
                                                    disabled={submitMutation.isPending}
                                                    onClick={() => submitMutation.mutate(d.id)}
                                                >
                                                    Submit
                                                </Button>
                                            ) : null}
                                            {!["verified", "completed_simulated", "cancelled", "expired"].includes(
                                                d.status,
                                            ) ? (
                                                <Button
                                                    size="sm"
                                                    variant="ghost"
                                                    disabled={cancelMutation.isPending}
                                                    onClick={() => cancelMutation.mutate(d.id)}
                                                >
                                                    Cancel
                                                </Button>
                                            ) : null}
                                        </div>
                                    </div>
                                ))}
                                <div className="flex items-center justify-between pt-2 text-xs text-muted-foreground">
                                    <Button
                                        size="sm"
                                        variant="outline"
                                        disabled={offset === 0}
                                        onClick={() => setOffset((o) => Math.max(0, o - limit))}
                                    >
                                        Previous
                                    </Button>
                                    <span>Page {Math.floor(offset / limit) + 1}</span>
                                    <Button
                                        size="sm"
                                        variant="outline"
                                        disabled={offset + limit >= total}
                                        onClick={() => setOffset((o) => o + limit)}
                                    >
                                        Next
                                    </Button>
                                </div>
                            </div>
                        )}
                    </CardContent>
                </Card>

                {/* Detail */}
                <Card>
                    <CardHeader>
                        <CardTitle className="text-base">Donation detail</CardTitle>
                        <CardDescription>Items, pickup window, and safety status</CardDescription>
                    </CardHeader>
                    <CardContent>
                        {!selected ? (
                            <EmptyState
                                icon={Package}
                                title="No donation selected"
                                description="Select Details on a donation to inspect its items and windows."
                            />
                        ) : (
                            <div className="space-y-3 text-sm">
                                <div>
                                    <div className="font-medium">{selected.title}</div>
                                    <div className="text-[11px] text-muted-foreground break-all">
                                        ID: {selected.id}
                                    </div>
                                </div>
                                <div className="text-xs text-muted-foreground">
                                    Status: <strong>{selected.status}</strong> · {selected.total_estimated_weight_kg} kg
                                </div>
                                <div className="text-xs text-muted-foreground">
                                    Window: {new Date(selected.pickup_window_start).toLocaleString()} –{" "}
                                    {new Date(selected.pickup_window_end).toLocaleString()}
                                </div>
                                {selected.expires_at ? (
                                    <div className="text-xs text-muted-foreground">
                                        Expires: {new Date(selected.expires_at).toLocaleString()}
                                    </div>
                                ) : null}
                                <DonationSafetyPanel
                                    donation={selected}
                                    onDonationUpdated={(updated) => setSelected(updated)}
                                />
                                <DonationMatchingPanel donation={selected} />
                            </div>
                        )}
                    </CardContent>
                </Card>
            </div>

            <CreateDonationDialog
                open={createOpen}
                onOpenChange={setCreateOpen}
                categories={categoriesQuery.data ?? []}
                onCreated={(created) => setSelected(created)}
            />
        </PageContainer>
    );
}
