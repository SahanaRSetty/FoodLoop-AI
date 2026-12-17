import { CheckCircle2, Loader2, MailCheck, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { PageContainer } from "@/components/layout/PageContainer";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useResendVerification, useVerifyEmail } from "@/hooks/api/usePlatform";

export function VerifyEmailPage() {
    const [searchParams] = useSearchParams();
    const token = searchParams.get("token")?.trim() ?? "";

    const verifyEmail = useVerifyEmail();
    const resend = useResendVerification();
    const [resendEmail, setResendEmail] = useState("");
    const submittedTokenRef = useRef<string | null>(null);

    useEffect(() => {
        if (!token) return;
        if (submittedTokenRef.current === token) return;
        submittedTokenRef.current = token;
        verifyEmail.mutate({ token });
    }, [token, verifyEmail]);

    const handleResend = (e: React.FormEvent) => {
        e.preventDefault();
        if (!resendEmail.trim() || resend.isPending) return;
        resend.mutate({ email: resendEmail.trim() });
    };

    return (
        <PageContainer
            title="Verify Email"
            description="Confirm your FoodLoop AI email address to activate sign-in access."
            className="max-w-xl"
        >
            <Card>
                <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-base">
                        <MailCheck className="size-4 text-primary" aria-hidden="true" />
                        Email Verification
                    </CardTitle>
                    <CardDescription>
                        Verification links are single-use and expire after 24 hours.
                    </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 text-sm">
                    {!token ? (
                        <div className="space-y-3">
                            <div className="flex items-start gap-2 rounded border border-destructive/30 bg-destructive/5 p-3 text-destructive">
                                <XCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                                <div>
                                    <p className="font-medium">Missing verification token</p>
                                    <p className="text-xs">
                                        Open the verification link from your email, or request a new verification link below.
                                    </p>
                                </div>
                            </div>
                        </div>
                    ) : verifyEmail.isPending ? (
                        <div className="flex items-center gap-2 rounded border p-3 text-muted-foreground" role="status">
                            <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                            <span>Verifying your email address…</span>
                        </div>
                    ) : verifyEmail.isSuccess ? (
                        <div className="space-y-3">
                            <div className="flex items-start gap-2 rounded border border-primary/30 bg-primary/5 p-3">
                                <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" />
                                <div>
                                    <p className="font-medium text-foreground">Email verified</p>
                                    <p className="text-xs text-muted-foreground">{verifyEmail.data.message}</p>
                                </div>
                            </div>
                            <Button asChild size="sm">
                                <Link to="/settings">Sign in on Settings</Link>
                            </Button>
                        </div>
                    ) : verifyEmail.isError ? (
                        <div className="space-y-3">
                            <div className="flex items-start gap-2 rounded border border-destructive/30 bg-destructive/5 p-3 text-destructive" role="alert">
                                <XCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                                <div>
                                    <p className="font-medium">Verification failed</p>
                                    <p className="text-xs">{verifyEmail.error.message}</p>
                                </div>
                            </div>
                        </div>
                    ) : null}

                    {!verifyEmail.isSuccess ? (
                        <form onSubmit={handleResend} className="space-y-2 border-t pt-4">
                            <p className="text-xs font-medium text-foreground">
                                Need a new verification link?
                            </p>
                            <div className="flex flex-col gap-2 sm:flex-row">
                                <Input
                                    type="email"
                                    placeholder="Enter your registered email"
                                    aria-label="Email address for resend"
                                    value={resendEmail}
                                    onChange={(e) => setResendEmail(e.target.value)}
                                />
                                <Button
                                    type="submit"
                                    size="sm"
                                    variant="outline"
                                    disabled={!resendEmail.trim() || resend.isPending}
                                >
                                    {resend.isPending ? "Sending…" : "Resend link"}
                                </Button>
                            </div>
                            {resend.isSuccess ? (
                                <p className="text-xs text-primary" role="status">
                                    {resend.data.message}
                                </p>
                            ) : null}
                            {resend.isError ? (
                                <p className="text-xs text-destructive" role="alert">
                                    {resend.error.message}
                                </p>
                            ) : null}
                        </form>
                    ) : null}
                </CardContent>
            </Card>
        </PageContainer>
    );
}
