import { AlertTriangle, BookOpen, Search, ShieldAlert } from "lucide-react";
import { useState } from "react";

import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useRagQuery, useRagStatus, type RagQueryRecord } from "@/hooks/api/useRag";

export function KnowledgeSearchPanel() {
    const [query, setQuery] = useState("");
    const [jurisdiction, setJurisdiction] = useState("");
    const [sourceName, setSourceName] = useState("");
    const [result, setResult] = useState<RagQueryRecord | null>(null);

    const statusQuery = useRagStatus();
    const ragQueryMutation = useRagQuery();

    const handleSearch = (e: React.FormEvent) => {
        e.preventDefault();
        const trimmed = query.trim();
        if (trimmed.length < 2) return;

        ragQueryMutation.mutate(
            {
                query: trimmed,
                jurisdiction: jurisdiction.trim() || undefined,
                source_name: sourceName.trim() || undefined,
                top_k: 5,
                hybrid_ranking: true,
                use_llm: false,
            },
            {
                onSuccess: (data) => {
                    setResult(data);
                },
            },
        );
    };

    return (
        <Card>
            <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                        <CardTitle className="flex items-center gap-2 text-base">
                            <BookOpen className="size-4" aria-hidden="true" />
                            Food Safety Knowledge Search (RAG)
                        </CardTitle>
                        <CardDescription>
                            Semantic retrieval across ingested food-safety guidelines. Citations are
                            informational only; human food-safety review remains mandatory.
                        </CardDescription>
                    </div>
                    {statusQuery.data ? (
                        <div className="flex flex-wrap items-center gap-1.5 text-xs">
                            <Badge variant={statusQuery.data.available ? "default" : "secondary"}>
                                Provider: {statusQuery.data.provider}
                            </Badge>
                            {statusQuery.data.model ? (
                                <Badge variant="outline">{statusQuery.data.model}</Badge>
                            ) : null}
                            <Badge variant="outline">
                                {statusQuery.data.chunks_with_active_model}/{statusQuery.data.total_chunks} indexed
                            </Badge>
                        </div>
                    ) : null}
                </div>
            </CardHeader>
            <CardContent className="space-y-4">
                <form onSubmit={handleSearch} className="grid gap-2 md:grid-cols-4">
                    <Input
                        aria-label="Knowledge search query"
                        placeholder="Search safety guidance (e.g. chilled transport temperature)"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                        className="md:col-span-2"
                    />
                    <Input
                        aria-label="Jurisdiction filter"
                        placeholder="Jurisdiction (e.g. India)"
                        value={jurisdiction}
                        onChange={(e) => setJurisdiction(e.target.value)}
                    />
                    <div className="flex gap-2">
                        <Input
                            aria-label="Source filter"
                            placeholder="Source (e.g. FSSAI)"
                            value={sourceName}
                            onChange={(e) => setSourceName(e.target.value)}
                        />
                        <Button
                            type="submit"
                            disabled={ragQueryMutation.isPending || query.trim().length < 2}
                        >
                            <Search className="mr-1.5 size-4" aria-hidden="true" />
                            {ragQueryMutation.isPending ? "Searching…" : "Search"}
                        </Button>
                    </div>
                </form>

                {ragQueryMutation.isError ? (
                    <p className="text-sm text-destructive" role="alert">
                        {ragQueryMutation.error.message}
                    </p>
                ) : null}

                {result ? (
                    <div className="space-y-3">
                        <div className="flex flex-wrap items-center gap-2 text-xs">
                            <Badge
                                variant={
                                    result.retrieval_mode === "vector_semantic" ? "default" : "secondary"
                                }
                            >
                                Mode: {result.retrieval_mode}
                            </Badge>
                            {result.embedding_model ? (
                                <Badge variant="outline">Model: {result.embedding_model}</Badge>
                            ) : null}
                            <Badge variant="outline">
                                Confidence: {(result.confidence * 100).toFixed(0)}%
                            </Badge>
                            {result.insufficient_evidence ? (
                                <Badge variant="destructive">Insufficient evidence</Badge>
                            ) : null}
                        </div>

                        {result.retrieval_mode === "lexical_fallback" ? (
                            <div className="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                                <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                                <span>
                                    Lexical fallback active: semantic vector embeddings were not matched for
                                    the active model. Results reflect keyword overlap only.
                                </span>
                            </div>
                        ) : null}

                        <div className="flex items-start gap-2 rounded-md border bg-muted/40 p-3 text-xs text-muted-foreground">
                            <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                            <span>{result.safety_notice}</span>
                        </div>

                        {result.citations.length === 0 ? (
                            <EmptyState
                                icon={BookOpen}
                                title="No matching citations found"
                                description={result.answer}
                            />
                        ) : (
                            <ul className="space-y-2">
                                {result.citations.map((c) => (
                                    <li key={c.chunk_id} className="rounded-md border p-3 text-xs space-y-1.5">
                                        <div className="flex flex-wrap items-center justify-between gap-2">
                                            <span className="font-medium text-foreground">
                                                {c.title} · {c.source_name}
                                            </span>
                                            <div className="flex flex-wrap gap-1.5">
                                                {c.jurisdiction ? (
                                                    <Badge variant="outline">{c.jurisdiction}</Badge>
                                                ) : null}
                                                <Badge variant="outline">Chunk #{c.chunk_index}</Badge>
                                                <Badge variant="secondary">
                                                    Similarity {(c.relevance_score * 100).toFixed(1)}%
                                                </Badge>
                                            </div>
                                        </div>
                                        <p className="text-muted-foreground whitespace-pre-line">{c.passage}</p>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </div>
                ) : (
                    <EmptyState
                        icon={Search}
                        title="Search food-safety knowledge"
                        description="Enter a query above to retrieve semantic citations from FSSAI and other ingested guidance."
                    />
                )}
            </CardContent>
        </Card>
    );
}
