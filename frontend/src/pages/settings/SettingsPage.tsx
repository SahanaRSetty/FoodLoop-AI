import { Bell, MailCheck, Settings, Shield } from "lucide-react";
import { useEffect, useState } from "react";

import { PageContainer } from "@/components/layout/PageContainer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
    type NotificationPreferenceUpdateInput,
    useNotificationPreferences,
    useUpdateNotificationPreferences,
} from "@/hooks/api/useNotifications";
import {
    useCurrentUser,
    useLlmStatus,
    useLogin,
    useLogout,
    useMyMemberships,
    useOrganisationDetail,
    useOrganisationMembers,
    useRegister,
    useResendVerification,
} from "@/hooks/api/usePlatform";
import { useSystemInfo } from "@/hooks/api/useSystemInfo";
import { ApiError } from "@/services/api/errors";

export function SettingsPage() {
    const [authMode, setAuthMode] = useState<"login" | "register">("login");
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [fullName, setFullName] = useState("");
    const [phone, setPhone] = useState("");
    const [regError, setRegError] = useState<string | null>(null);
    const [pendingVerificationEmail, setPendingVerificationEmail] = useState<string | null>(null);
    const [selectedOrgId, setSelectedOrgId] = useState<string>("");

    const systemInfo = useSystemInfo();
    const currentUser = useCurrentUser();
    const llmStatus = useLlmStatus();
    const memberships = useMyMemberships(Boolean(currentUser.data));
    const orgDetail = useOrganisationDetail(selectedOrgId || undefined, Boolean(selectedOrgId));
    const orgMembers = useOrganisationMembers(selectedOrgId || undefined, Boolean(selectedOrgId));
    const login = useLogin();
    const register = useRegister();
    const resendVerification = useResendVerification();
    const logout = useLogout();
    const notifPrefs = useNotificationPreferences(Boolean(currentUser.data));
    const updateNotifPrefs = useUpdateNotificationPreferences();
    const [prefDraft, setPrefDraft] = useState<NotificationPreferenceUpdateInput | null>(null);

    useEffect(() => {
        if (notifPrefs.data) {
            setPrefDraft({
                in_app_enabled: notifPrefs.data.in_app_enabled,
                email_enabled: notifPrefs.data.email_enabled,
                donations_enabled: notifPrefs.data.donations_enabled,
                food_safety_enabled: notifPrefs.data.food_safety_enabled,
                ngo_matching_enabled: notifPrefs.data.ngo_matching_enabled,
                logistics_enabled: notifPrefs.data.logistics_enabled,
                verification_enabled: notifPrefs.data.verification_enabled,
                ai_agents_enabled: notifPrefs.data.ai_agents_enabled,
                account_security_enabled: notifPrefs.data.account_security_enabled,
            });
        } else if (!currentUser.data) {
            setPrefDraft(null);
        }
    }, [notifPrefs.data, currentUser.data]);

    const isLoginPendingVerification =
        login.isError &&
        ((login.error instanceof ApiError && login.error.code === "email_not_verified") ||
            login.error.message.toLowerCase().includes("verification is pending"));

    const handleRegisterSubmit = () => {
        setRegError(null);
        const trimmedName = fullName.trim();
        const trimmedEmail = email.trim().toLowerCase();
        if (!trimmedName) {
            setRegError("Full name is required.");
            return;
        }
        if (!trimmedEmail.includes("@") || !trimmedEmail.split("@")[1]?.includes(".")) {
            setRegError("Enter a valid email address.");
            return;
        }
        if (password.length < 8) {
            setRegError("Password must be at least 8 characters.");
            return;
        }
        register.mutate(
            {
                email: trimmedEmail,
                full_name: trimmedName,
                password,
                ...(phone.trim() ? { phone: phone.trim() } : {}),
            },
            {
                onSuccess: (data) => {
                    setPendingVerificationEmail(data.email);
                    setPassword("");
                },
            },
        );
    };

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
                        ) : pendingVerificationEmail && register.isSuccess ? (
                            <div className="space-y-3" data-testid="registration-pending">
                                <div className="flex items-start gap-2 rounded border border-primary/30 bg-primary/5 p-3">
                                    <MailCheck className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" />
                                    <div className="space-y-1">
                                        <p className="font-medium text-foreground">
                                            Verification required for {pendingVerificationEmail}
                                        </p>
                                        <p className="text-xs text-muted-foreground">
                                            {register.data.message}
                                        </p>
                                    </div>
                                </div>
                                {resendVerification.isSuccess ? (
                                    <p className="text-xs text-primary" role="status">
                                        {resendVerification.data.message}
                                    </p>
                                ) : null}
                                {resendVerification.isError ? (
                                    <p className="text-xs text-destructive" role="alert">
                                        {resendVerification.error.message}
                                    </p>
                                ) : null}
                                <div className="flex flex-wrap gap-2">
                                    <Button
                                        size="sm"
                                        variant="outline"
                                        disabled={resendVerification.isPending}
                                        onClick={() =>
                                            resendVerification.mutate({ email: pendingVerificationEmail })
                                        }
                                    >
                                        {resendVerification.isPending ? "Sending…" : "Resend verification email"}
                                    </Button>
                                    <Button
                                        size="sm"
                                        variant="ghost"
                                        onClick={() => {
                                            setPendingVerificationEmail(null);
                                            setAuthMode("login");
                                        }}
                                    >
                                        Back to sign in
                                    </Button>
                                </div>
                            </div>
                        ) : (
                            <div className="space-y-3">
                                <div className="flex gap-2">
                                    <Button
                                        size="sm"
                                        variant={authMode === "login" ? "default" : "outline"}
                                        onClick={() => {
                                            setAuthMode("login");
                                            setRegError(null);
                                        }}
                                    >
                                        Sign in
                                    </Button>
                                    <Button
                                        size="sm"
                                        variant={authMode === "register" ? "default" : "outline"}
                                        onClick={() => {
                                            setAuthMode("register");
                                            setRegError(null);
                                        }}
                                    >
                                        Create account
                                    </Button>
                                </div>

                                {authMode === "login" ? (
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
                                            <div className="space-y-2 rounded border border-destructive/30 bg-destructive/5 p-2.5 text-xs text-destructive" role="alert">
                                                <p>{login.error.message}</p>
                                                {isLoginPendingVerification && email.trim() ? (
                                                    <Button
                                                        size="sm"
                                                        variant="outline"
                                                        disabled={resendVerification.isPending}
                                                        onClick={() =>
                                                            resendVerification.mutate({
                                                                email: email.trim().toLowerCase(),
                                                            })
                                                        }
                                                    >
                                                        {resendVerification.isPending
                                                            ? "Sending…"
                                                            : "Resend verification email"}
                                                    </Button>
                                                ) : null}
                                            </div>
                                        ) : null}
                                        {resendVerification.isSuccess ? (
                                            <p className="text-xs text-primary" role="status">
                                                {resendVerification.data.message}
                                            </p>
                                        ) : null}
                                        {resendVerification.isError ? (
                                            <p className="text-xs text-destructive" role="alert">
                                                {resendVerification.error.message}
                                            </p>
                                        ) : null}
                                        <Button
                                            size="sm"
                                            disabled={!email.trim() || !password || login.isPending}
                                            onClick={() => login.mutate({ email, password })}
                                        >
                                            {login.isPending ? "Signing in…" : "Sign in"}
                                        </Button>
                                    </div>
                                ) : (
                                    <div className="space-y-2">
                                        <Input
                                            type="text"
                                            placeholder="Full name"
                                            value={fullName}
                                            onChange={(e) => setFullName(e.target.value)}
                                        />
                                        <Input
                                            type="email"
                                            placeholder="Email"
                                            value={email}
                                            onChange={(e) => setEmail(e.target.value)}
                                        />
                                        <Input
                                            type="password"
                                            placeholder="Password (min 8 characters)"
                                            value={password}
                                            onChange={(e) => setPassword(e.target.value)}
                                        />
                                        <Input
                                            type="tel"
                                            placeholder="Phone (optional)"
                                            value={phone}
                                            onChange={(e) => setPhone(e.target.value)}
                                        />
                                        {regError ? (
                                            <p className="text-xs text-destructive" role="alert">{regError}</p>
                                        ) : null}
                                        {register.isError ? (
                                            <p className="text-xs text-destructive" role="alert">{register.error.message}</p>
                                        ) : null}
                                        <Button
                                            size="sm"
                                            disabled={register.isPending}
                                            onClick={handleRegisterSubmit}
                                        >
                                            {register.isPending ? "Creating account…" : "Register"}
                                        </Button>
                                    </div>
                                )}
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
                                            {(currentUser.data.email_verified ?? currentUser.data.is_verified)
                                                ? "Email Verified"
                                                : "Email Unverified"}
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

            {currentUser.data ? (
                <Card>
                    <CardHeader>
                        <CardTitle className="flex items-center gap-2 text-base">
                            <Bell className="size-4" aria-hidden="true" /> Notification Preferences
                        </CardTitle>
                        <CardDescription>
                            Control in-app and optional email notifications (email is disabled by default in demo mode)
                        </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4 text-xs">
                        {notifPrefs.isLoading || !prefDraft ? (
                            <p className="text-muted-foreground">Loading notification preferences…</p>
                        ) : notifPrefs.isError ? (
                            <p className="text-destructive" role="alert">
                                Unable to load notification preferences.
                            </p>
                        ) : (
                            <>
                                <div className="grid gap-2 sm:grid-cols-2">
                                    {(
                                        [
                                            ["in_app_enabled", "In-app notifications"],
                                            ["email_enabled", "Email notifications (verified email required)"],
                                            ["donations_enabled", "Donation updates"],
                                            ["food_safety_enabled", "Food safety updates"],
                                            ["ngo_matching_enabled", "NGO matching updates"],
                                            ["logistics_enabled", "Logistics updates"],
                                            ["verification_enabled", "Verification updates"],
                                            ["ai_agents_enabled", "AI agent updates"],
                                            ["account_security_enabled", "Account & security updates"],
                                        ] as Array<[keyof NotificationPreferenceUpdateInput, string]>
                                    ).map(([field, label]) => (
                                        <label
                                            key={field}
                                            className="flex items-center justify-between gap-2 rounded border p-2.5 cursor-pointer"
                                        >
                                            <span>{label}</span>
                                            <input
                                                type="checkbox"
                                                checked={prefDraft[field]}
                                                onChange={(e) =>
                                                    setPrefDraft((prev) =>
                                                        prev ? { ...prev, [field]: e.target.checked } : prev,
                                                    )
                                                }
                                            />
                                        </label>
                                    ))}
                                </div>
                                {updateNotifPrefs.isSuccess ? (
                                    <p className="text-primary" role="status">
                                        Notification preferences saved.
                                    </p>
                                ) : null}
                                {updateNotifPrefs.isError ? (
                                    <p className="text-destructive" role="alert">
                                        {updateNotifPrefs.error.message}
                                    </p>
                                ) : null}
                                <Button
                                    size="sm"
                                    disabled={updateNotifPrefs.isPending}
                                    onClick={() => updateNotifPrefs.mutate(prefDraft)}
                                >
                                    {updateNotifPrefs.isPending ? "Saving…" : "Save preferences"}
                                </Button>
                            </>
                        )}
                    </CardContent>
                </Card>
            ) : null}
        </PageContainer>
    );
}
