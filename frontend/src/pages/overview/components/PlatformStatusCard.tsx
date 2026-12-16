import { XCircle, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, ParseError, type ApiClientError } from "@/services/api/errors";

export type StatusTone = "success" | "warning" | "error" | "neutral";

export interface StatusLine {
    label: string;
    value: ReactNode;
}

interface PlatformStatusCardProps {
    title: string;
    icon: LucideIcon;
    loading: boolean;
    error: ApiClientError | null;
    tone: StatusTone;
    statusLabel: string;
    lines: StatusLine[];
}

const TONE_TO_BADGE = {
    success: "success",
    warning: "warning",
    error: "destructive",
    neutral: "secondary",
} as const;

export function PlatformStatusCard({ title, icon: Icon, loading, error, tone, statusLabel, lines }: PlatformStatusCardProps) {
    const requestId = error instanceof ApiError || error instanceof ParseError ? error.requestId : null;

    return (
        <Card className="gap-3">
            <CardHeader className="flex-row items-center gap-2.5">
                <div className="flex size-8 items-center justify-center rounded-md bg-accent text-accent-foreground">
                    <Icon className="size-4" aria-hidden="true" />
                </div>
                <CardTitle>{title}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
                {loading ? (
                    <div role="status" aria-label={`Loading ${title}`} className="space-y-2">
                        <Skeleton className="h-5 w-20" />
                        <Skeleton className="h-4 w-full" />
                        <Skeleton className="h-4 w-2/3" />
                    </div>
                ) : error ? (
                    <div role="alert" className="flex gap-2 text-sm">
                        <XCircle className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden="true" />
                        <div className="min-w-0 space-y-1">
                            <p className="font-medium text-destructive">Unavailable</p>
                            <p className="text-muted-foreground">{error.message}</p>
                            {requestId && <p className="font-mono text-xs text-muted-foreground">Request ID: {requestId}</p>}
                        </div>
                    </div>
                ) : (
                    <>
                        <Badge variant={TONE_TO_BADGE[tone]}>{statusLabel}</Badge>
                        {lines.length > 0 && (
                            <dl className="space-y-1.5 text-sm">
                                {lines.map((line) => (
                                    <div key={line.label} className="flex items-start justify-between gap-3">
                                        <dt className="shrink-0 text-muted-foreground">{line.label}</dt>
                                        <dd className="min-w-0 text-right font-medium break-words">{line.value}</dd>
                                    </div>
                                ))}
                            </dl>
                        )}
                    </>
                )}
            </CardContent>
        </Card>
    );
}