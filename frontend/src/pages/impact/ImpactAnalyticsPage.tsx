import { BarChart3, CheckCircle2, Download, RefreshCw, Sparkles, Truck } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { PageContainer } from "@/components/layout/PageContainer";
import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
    getImpactCsvDownloadUrl,
    useImpactAssumptions,
    useImpactSummary,
    useNgoImpact,
} from "@/hooks/api/useImpact";
import { AUTH_TOKEN_STORAGE_KEY } from "@/services/api/client";

export function ImpactAnalyticsPage() {
    const [startDate, setStartDate] = useState("");
    const [endDate, setEndDate] = useState("");
    const [exportError, setExportError] = useState<string | null>(null);
    const [exporting, setExporting] = useState(false);

    const summaryQuery = useImpactSummary(startDate || undefined, endDate || undefined);
    const ngoQuery = useNgoImpact();
    const assumptionsQuery = useImpactAssumptions();

    const summary = summaryQuery.data;

    const comparisonData = summary
        ? [
              {
                  label: "Verified (kg)",
                  Verified: Number(summary.verified_distributions.total_verified_weight_kg),
                  EstimatedReal: Number(summary.total_real_estimated_weight_kg),
                  Simulated: Number(summary.simulated_activity.simulated_weight_kg),
              },
          ]
        : [];

    const handleRefresh = () => {
        void summaryQuery.refetch();
        void ngoQuery.refetch();
        void assumptionsQuery.refetch();
    };

    const handleExportCsv = async () => {
        setExportError(null);
        setExporting(true);
        try {
            const token =
                typeof window !== "undefined"
                    ? window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY)
                    : null;
            const res = await fetch(
                getImpactCsvDownloadUrl(startDate || undefined, endDate || undefined),
                {
                    headers: token ? { Authorization: `Bearer ${token}` } : {},
                },
            );
            if (!res.ok) {
                throw new Error(
                    res.status === 401
                        ? "Sign in to export the impact CSV report."
                        : `Export failed (${res.status})`,
                );
            }
            const csvText = await res.text();
            const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
            const blobUrl = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = blobUrl;
            a.download = "foodloop_impact_report.csv";
            document.body.appendChild(a);
            a.click();
            a.remove();
            URL.revokeObjectURL(blobUrl);
        } catch (err) {
            setExportError(err instanceof Error ? err.message : "Failed to export CSV.");
        } finally {
            setExporting(false);
        }
    };

    return (
        <PageContainer
            title="Impact Analytics"
            description="Verified food redistribution outcomes, separated from estimated environmental impact and SIMULATION activity."
            actions={
                <div className="flex flex-wrap items-center gap-2">
                    <Button variant="outline" size="sm" onClick={handleRefresh}>
                        <RefreshCw className="mr-1.5 size-3.5" aria-hidden="true" />
                        Refresh
                    </Button>
                    <Button
                        size="sm"
                        variant="outline"
                        disabled={exporting}
                        onClick={() => void handleExportCsv()}
                    >
                        <Download className="mr-1.5 size-3.5" aria-hidden="true" />
                        {exporting ? "Exporting…" : "Export CSV"}
                    </Button>
                </div>
            }
            className="space-y-6"
        >
            {exportError ? (
                <div role="alert" className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                    {exportError}
                </div>
            ) : null}
            {/* Date-range filter */}
            <Card>
                <CardContent className="flex flex-wrap items-end gap-4 pt-6">
                    <div>
                        <label htmlFor="impact-start-date" className="mb-1 block text-xs font-medium text-muted-foreground">
                            Start date
                        </label>
                        <Input
                            id="impact-start-date"
                            type="date"
                            value={startDate}
                            onChange={(e) => setStartDate(e.target.value)}
                            className="w-44"
                        />
                    </div>
                    <div>
                        <label htmlFor="impact-end-date" className="mb-1 block text-xs font-medium text-muted-foreground">
                            End date
                        </label>
                        <Input
                            id="impact-end-date"
                            type="date"
                            value={endDate}
                            onChange={(e) => setEndDate(e.target.value)}
                            className="w-44"
                        />
                    </div>
                    {(startDate || endDate) && (
                        <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => {
                                setStartDate("");
                                setEndDate("");
                            }}
                        >
                            Clear dates
                        </Button>
                    )}
                </CardContent>
            </Card>

            {summaryQuery.isLoading ? (
                <div className="grid gap-4 lg:grid-cols-3">
                    <Skeleton className="h-44 w-full rounded-xl" />
                    <Skeleton className="h-44 w-full rounded-xl" />
                    <Skeleton className="h-44 w-full rounded-xl" />
                </div>
            ) : summaryQuery.isError ? (
                <Card>
                    <CardContent className="pt-6">
                        <EmptyState
                            icon={BarChart3}
                            title="Impact summary unavailable"
                            description="Sign in with an authorised account or retry loading analytics."
                            action={
                                <Button size="sm" variant="outline" onClick={handleRefresh}>
                                    Retry
                                </Button>
                            }
                        />
                    </CardContent>
                </Card>
            ) : summary ? (
                <>
                    {/* Three strictly separated sections */}
                    <div className="grid gap-4 lg:grid-cols-3">
                        {/* A. Verified Impact */}
                        <Card>
                            <CardHeader>
                                <div className="flex items-center justify-between gap-2">
                                    <CardTitle className="flex items-center gap-2 text-base">
                                        <CheckCircle2 className="size-4 text-primary" aria-hidden="true" />
                                        Verified impact
                                    </CardTitle>
                                    <Badge>Verified only</Badge>
                                </div>
                                <CardDescription>
                                    Human-verified real distributions only. Simulated and demo runs excluded.
                                </CardDescription>
                            </CardHeader>
                            <CardContent className="grid grid-cols-2 gap-3 text-sm">
                                <div>
                                    <div className="text-xs text-muted-foreground">Food rescued</div>
                                    <div className="text-lg font-semibold">
                                        {summary.verified_distributions.total_verified_weight_kg} kg
                                    </div>
                                </div>
                                <div>
                                    <div className="text-xs text-muted-foreground">Verified distributions</div>
                                    <div className="text-lg font-semibold">
                                        {summary.verified_distributions.total_verified_distributions}
                                    </div>
                                </div>
                                <div>
                                    <div className="text-xs text-muted-foreground">Verified deliveries</div>
                                    <div className="text-lg font-semibold">
                                        {summary.verified_distributions.total_verified_deliveries}
                                    </div>
                                </div>
                                <div>
                                    <div className="text-xs text-muted-foreground">Verified meals</div>
                                    <div className="text-lg font-semibold">
                                        {summary.verified_distributions.verified_meals_supported ?? "Unavailable"}
                                    </div>
                                </div>
                            </CardContent>
                        </Card>

                        {/* B. Estimated Impact */}
                        <Card className="border-dashed">
                            <CardHeader>
                                <div className="flex items-center justify-between gap-2">
                                    <CardTitle className="flex items-center gap-2 text-base">
                                        <Sparkles className="size-4" aria-hidden="true" />
                                        Estimated impact
                                    </CardTitle>
                                    <Badge variant="warning">Estimate</Badge>
                                </div>
                                <CardDescription>
                                    Derived from configured assumption sets. Never added to verified totals.
                                </CardDescription>
                            </CardHeader>
                            <CardContent className="grid grid-cols-2 gap-3 text-sm">
                                <div>
                                    <div className="text-xs text-muted-foreground">Real food declared</div>
                                    <div className="text-lg font-semibold">{summary.total_real_estimated_weight_kg} kg</div>
                                </div>
                                <div>
                                    <div className="text-xs text-muted-foreground">Estimated meals</div>
                                    <div className="text-lg font-semibold">{summary.estimated_impact.real_estimated_meals}</div>
                                </div>
                                <div>
                                    <div className="text-xs text-muted-foreground">CO₂e avoided</div>
                                    <div className="text-lg font-semibold">
                                        {summary.estimated_impact.real_estimated_co2e_kg} kg
                                    </div>
                                </div>
                                <div>
                                    <div className="text-xs text-muted-foreground">Water saved</div>
                                    <div className="text-lg font-semibold">
                                        {summary.estimated_impact.real_estimated_water_liters} L
                                    </div>
                                </div>
                            </CardContent>
                        </Card>

                        {/* C. Simulated Activity */}
                        <Card className="border-dashed">
                            <CardHeader>
                                <div className="flex items-center justify-between gap-2">
                                    <CardTitle className="flex items-center gap-2 text-base">
                                        <Truck className="size-4" aria-hidden="true" />
                                        Simulated activity
                                    </CardTitle>
                                    <Badge variant="outline">SIMULATION</Badge>
                                </div>
                                <CardDescription>
                                    Demo and simulated runs. Strictly excluded from verified impact metrics.
                                </CardDescription>
                            </CardHeader>
                            <CardContent className="grid grid-cols-2 gap-3 text-sm">
                                <div>
                                    <div className="text-xs text-muted-foreground">Simulated deliveries</div>
                                    <div className="text-lg font-semibold">
                                        {summary.simulated_activity.simulated_deliveries_count}
                                    </div>
                                </div>
                                <div>
                                    <div className="text-xs text-muted-foreground">Simulated weight</div>
                                    <div className="text-lg font-semibold">{summary.simulated_activity.simulated_weight_kg} kg</div>
                                </div>
                                <div>
                                    <div className="text-xs text-muted-foreground">Simulated assignments</div>
                                    <div className="text-lg font-semibold">
                                        {summary.simulated_activity.simulated_assignments_count}
                                    </div>
                                </div>
                                <div>
                                    <div className="text-xs text-muted-foreground">Demo donations</div>
                                    <div className="text-lg font-semibold">{summary.simulated_activity.demo_donations_count}</div>
                                </div>
                            </CardContent>
                        </Card>
                    </div>

                    {/* Charts (rendered from real API data only) */}
                    <div className="grid gap-4 lg:grid-cols-2">
                        <Card>
                            <CardHeader>
                                <CardTitle className="text-base">Verified vs Estimated vs Simulated (kg)</CardTitle>
                                <CardDescription>Side-by-side comparison without mixing categories</CardDescription>
                            </CardHeader>
                            <CardContent className="h-64">
                                <ResponsiveContainer width="100%" height="100%">
                                    <BarChart data={comparisonData}>
                                        <CartesianGrid strokeDasharray="3 3" />
                                        <XAxis dataKey="label" />
                                        <YAxis />
                                        <Tooltip />
                                        <Legend />
                                        <Bar dataKey="Verified" fill="#1b4332" />
                                        <Bar dataKey="EstimatedReal" name="Real Declared (Est.)" fill="#40916c" />
                                        <Bar dataKey="Simulated" fill="#b7e4c7" />
                                    </BarChart>
                                </ResponsiveContainer>
                            </CardContent>
                        </Card>

                        <Card>
                            <CardHeader>
                                <CardTitle className="text-base">Real donations by food category</CardTitle>
                                <CardDescription>Estimated kg across active food categories</CardDescription>
                            </CardHeader>
                            <CardContent>
                                {summary.by_food_category.length === 0 ? (
                                    <EmptyState
                                        icon={BarChart3}
                                        title="No category data yet"
                                        description="Category distribution appears once real donations are recorded."
                                    />
                                ) : (
                                    <div className="h-56">
                                        <ResponsiveContainer width="100%" height="100%">
                                            <BarChart
                                                data={summary.by_food_category.map((c) => ({
                                                    name: c.category_name,
                                                    kg: Number(c.estimated_weight_kg),
                                                }))}
                                            >
                                                <CartesianGrid strokeDasharray="3 3" />
                                                <XAxis dataKey="name" />
                                                <YAxis />
                                                <Tooltip />
                                                <Bar dataKey="kg" name="Estimated kg" fill="#2d6a4f" />
                                            </BarChart>
                                        </ResponsiveContainer>
                                    </div>
                                )}
                            </CardContent>
                        </Card>
                    </div>

                    {/* NGO Impact & Methodology */}
                    <div className="grid gap-4 lg:grid-cols-2">
                        <Card>
                            <CardHeader>
                                <CardTitle className="text-base">NGO participation</CardTitle>
                                <CardDescription>Organisation-scoped verified distribution totals</CardDescription>
                            </CardHeader>
                            <CardContent>
                                {(ngoQuery.data?.length ?? 0) === 0 ? (
                                    <EmptyState
                                        icon={CheckCircle2}
                                        title="No NGO impact records"
                                        description="Verified NGO distribution summaries will appear here."
                                    />
                                ) : (
                                    <ul className="space-y-2 text-sm">
                                        {ngoQuery.data?.map((ngo) => (
                                            <li
                                                key={ngo.ngo_profile_id}
                                                className="flex items-center justify-between rounded border p-2.5"
                                            >
                                                <div>
                                                    <div className="font-medium">{ngo.ngo_type}</div>
                                                    <div className="text-xs text-muted-foreground">
                                                        {ngo.verified_distribution_count} verified distributions ·{" "}
                                                        {ngo.beneficiaries_reached} beneficiaries
                                                    </div>
                                                </div>
                                                <Badge variant={ngo.is_verified ? "default" : "outline"}>
                                                    {ngo.verified_weight_kg} kg
                                                </Badge>
                                            </li>
                                        ))}
                                    </ul>
                                )}
                            </CardContent>
                        </Card>

                        <Card>
                            <CardHeader>
                                <CardTitle className="text-base">Methodology &amp; assumption sets</CardTitle>
                                <CardDescription>Traceable conversion factors and explicit data limitations</CardDescription>
                            </CardHeader>
                            <CardContent className="space-y-3 text-sm">
                                {(assumptionsQuery.data?.length ?? 0) === 0 ? (
                                    <p className="text-muted-foreground">
                                        No active assumption sets configured. Meal and CO₂e conversions are disabled rather
                                        than invented.
                                    </p>
                                ) : (
                                    <ul className="space-y-2">
                                        {assumptionsQuery.data?.map((a) => (
                                            <li key={a.id} className="rounded border p-2.5">
                                                <div className="flex items-center justify-between font-medium">
                                                    <span>{a.name}</span>
                                                    <Badge variant="outline">{a.version_code}</Badge>
                                                </div>
                                                <div className="mt-1 text-xs text-muted-foreground">
                                                    {a.kg_per_meal} kg/meal · {a.co2e_kg_per_kg_food} kg CO₂e/kg ·{" "}
                                                    {a.water_liters_per_kg_food} L water/kg
                                                </div>
                                                {a.source_citation ? (
                                                    <div className="mt-1 text-xs text-muted-foreground">
                                                        Source: {a.source_citation}
                                                    </div>
                                                ) : null}
                                            </li>
                                        ))}
                                    </ul>
                                )}

                                {summary.data_limitations.length > 0 ? (
                                    <div className="rounded-md bg-muted/60 p-3 text-xs text-muted-foreground">
                                        <strong>Data limitations:</strong> {summary.data_limitations.join(" ")}
                                    </div>
                                ) : null}
                                <div className="text-xs text-muted-foreground">
                                    Last calculated: {new Date(summary.generated_at).toLocaleString()}
                                </div>
                            </CardContent>
                        </Card>
                    </div>
                </>
            ) : null}
        </PageContainer>
    );
}
