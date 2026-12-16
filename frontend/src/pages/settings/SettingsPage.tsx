import { Shield, Settings } from "lucide-react";
import { useState } from "react";

import { PageContainer } from "@/components/layout/PageContainer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
    useCurrentUser,
    useLlmStatus,
    useLogin,
    useLogout,
    useMyMemberships,
    useOrganisationDetail,
    useOrganisationMembers,
} from "@/hooks/api/usePlatform";
import { useSystemInfo } from "@/hooks/api/useSystemInfo";

export function SettingsPage() {
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [selectedOrgId, setSelectedOrgId] = useState<string>("");

    const systemInfo = useSystemInfo();
    const currentUser = useCurrentUser();
    const llmStatus = useLlmStatus();
    const memberships = useMyMemberships(Boolean(currentUser.data));
    const orgDetail = useOrganisationDetail(selectedOrgId || undefined, Boolean(selectedOrgId));
    const orgMembers = useOrganisationMembers(selectedOrgId || undefined, Boolean(selectedOrgId));
    const login = useLogin();
    const logout = useLogout();

    return (
        <PageContainer
            title="Settings"
            description="Account session and read-only runtime configuration status. Server configuration cannot be edited from the browser."
            className="space-y-6"
        >
            <div className="grid gap-4 lg:grid-cols-2">
                {/* Authentication Session */}
                <Card>
                    <CardHeader>
                        <CardTitle className="flex items-center gap-2 text-base">
                            <Settings className="size-4" aria-hidden="true" /> Account session
                        </CardTitle>
                        <CardDescription>Sign in with your FoodLoop AI account to access protected APIs</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3 text-sm">
                        {currentUser.data ? (
                            <div className="space-y-2">
                                <div>
                                    <strong>{currentUser.data.full_name}</strong> ({currentUser.data.email})
                                </div>
                                <div className="flex flex-wrap gap-1.5">
                                    {currentUser.data.roles.map((r) => (
                                        <Badge key={r} variant="secondary">
                                            {r}
                                        </Badge>
                                    ))}
                                </div>
                                {logout.isError ? (
                                    <p role="alert" className="text-xs text-destructive">
                                        {logout.error instanceof Error
                                            ? logout.error.message
                                            : "Sign out request failed; local session cleared."}
                                    </p>
                                ) : null}
                                <Button size="sm" variant="outline" disabled={logout.isPending} onClick={() => logout.mutate()}>
                                    {logout.isPending ? "Signing out…" : "Sign out"}
                                </Button>
                            </div>
                        ) : (
                            <div className="space-y-2">
                                <Input
                                    type="email"
                                    placeholder="Email"
                                    value={email}
                                    onChange={(e) => setEmail(e.target.value)}
                                />
                                <Input
                                    type="password"
                                    placeholder="Password"
                                    value={password}
                                    onChange={(e) => setPassword(e.target.value)}
                                />
                                {login.isError ? (
                                    <p className="text-xs text-destructive">{login.error.message}</p>
                                ) : null}
                                <Button
                                    size="sm"
                                    disabled={!email.trim() || !password || login.isPending}
                                    onClick={() => login.mutate({ email, password })}
                                >
                                    {login.isPending ? "Signing in…" : "Sign in"}
                                </Button>
                            </div>
                        )}
                    </CardContent>
                </Card>

                {/* Read-Only Runtime Status */}
                <Card>
                    <CardHeader>
                        <CardTitle className="text-base">Platform runtime (read-only)</CardTitle>
                        <CardDescription>No secrets, API keys, or database URLs are exposed</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-2 text-sm">
                        <div className="flex justify-between">
                            <span className="text-muted-foreground">Environment</span>
                            <Badge variant="outline">{systemInfo.data?.environment ?? "Unavailable"}</Badge>
                        </div>
                        <div className="flex justify-between">
                            <span className="text-muted-foreground">Transport mode</span>
                            <Badge variant="outline">
                                {systemInfo.data?.transport_mode === "simulation" ? "SIMULATION" : systemInfo.data?.transport_mode ?? "Unavailable"}
                            </Badge>
                        </div>
                        <div className="flex justify-between">
                            <span className="text-muted-foreground">LLM mode</span>
                            <span>{llmStatus.data?.active_mode ?? systemInfo.data?.llm_mode ?? "deterministic_only"}</span>
                        </div>
                        <div className="flex justify-between">
                            <span className="text-muted-foreground">Embedding provider</span>
                            <span>{llmStatus.data?.embedding_provider ?? "Sign in to view"}</span>
                        </div>
                    </CardContent>
                </Card>
            </div>

            {/* User Status, Organisation Memberships & Admin Controls */}
            <Card>
                <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-base">
                        <Shield className="size-4" aria-hidden="true" /> Organisation &amp; Administrative Controls
                    </CardTitle>
                    <CardDescription>
                        Account status, organisation memberships, and role governance boundaries
                    </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 text-sm">
                    {!currentUser.data ? (
                        <p className="text-xs text-muted-foreground">
                            Sign in to inspect your account status, roles, and organisation memberships.
                        </p>
                    ) : (
                        <div className="space-y-4">
                            <div className="grid gap-2 sm:grid-cols-3 text-xs">
                                <div className="rounded border p-2.5">
                                    <div className="text-muted-foreground">Account Status</div>
                                    <div className="mt-1 flex flex-wrap gap-1.5">
                                        <Badge variant={currentUser.data.is_active ? "default" : "destructive"}>
                                            {currentUser.data.is_active ? "Active" : "Inactive"}
                                        </Badge>
                                        <Badge variant="outline">
                                            {currentUser.data.is_verified ? "Verified" : "Unverified"}
                                        </Badge>
                                        {currentUser.data.is_demo ? <Badge variant="outline">DEMO</Badge> : null}
                                    </div>
                                </div>
                                <div className="rounded border p-2.5 sm:col-span-2">
                                    <div className="text-muted-foreground">Platform Roles</div>
                                    <div className="mt-1 flex flex-wrap gap-1.5">
                                        {currentUser.data.roles.map((r) => (
                                            <Badge key={r} variant="secondary">{r}</Badge>
                                        ))}
                                    </div>
                                </div>
                            </div>

                            <div className="space-y-2">
                                <div className="text-xs font-medium">My Organisation Memberships</div>
                                {memberships.isLoading ? (
                                    <div className="text-xs text-muted-foreground">Loading memberships…</div>
                                ) : (memberships.data?.length ?? 0) === 0 ? (
                                    <div className="text-xs text-muted-foreground">No organisation memberships found.</div>
                                ) : (
                                    <ul className="space-y-1.5 text-xs">
                                        {memberships.data?.map((m) => (
                                            <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-2">
                                                <div>
                                                    <span className="font-medium">{m.organisation_id}</span> · Role: <strong>{m.role}</strong>
                                                </div>
                                                <Button
                                                    size="sm"
                                                    variant="outline"
                                                    onClick={() => setSelectedOrgId(m.organisation_id)}
                                                >
                                                    Inspect Org
                                                </Button>
                                            </li>
                                        ))}
                                    </ul>
                                )}
                            </div>

                            {selectedOrgId ? (
                                <div className="rounded border bg-muted/20 p-3 space-y-2 text-xs">
                                    <div className="font-medium">
                                        Organisation Detail:{" "}
                                        {orgDetail.data ? `${orgDetail.data.name} (${orgDetail.data.org_type})` : selectedOrgId}
                                    </div>
                                    {orgMembers.isError ? (
                                        <div className="text-destructive">Unable to load organisation members.</div>
                                    ) : (
                                        <ul className="space-y-1">
                                            {(orgMembers.data ?? []).map((mem) => (
                                                <li key={mem.id} className="flex justify-between">
                                                    <span>User {mem.user_id}</span>
                                                    <span>{mem.role} ({mem.is_active ? "active" : "inactive"})</span>
                                                </li>
                                            ))}
                                        </ul>
                                    )}
                                </div>
                            ) : null}

                            <div className="rounded border border-dashed p-3 text-xs text-muted-foreground">
                                Platform-wide user directory, global organisation listing, and platform role-assignment
                                endpoints are not exposed by the backend API. Privileged roles (such as{" "}
                                <strong>admin</strong>, <strong>verifier</strong>, or <strong>human_reviewer</strong>)
                                cannot be self-granted or modified from the browser.
                            </div>
                        </div>
                    )}
                </CardContent>
            </Card>
        </PageContainer>
    );
}
