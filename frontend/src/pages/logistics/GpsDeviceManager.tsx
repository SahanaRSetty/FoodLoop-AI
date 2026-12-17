import { KeyRound, Plus, Radio, ShieldAlert } from "lucide-react";
import { useState } from "react";

import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
    useGpsDevices,
    useRegisterGpsDevice,
    useRevokeGpsDevice,
    useRotateGpsDeviceCredential,
    useToggleGpsDeviceStatus,
} from "@/hooks/api/useGps";
import { useCurrentUser } from "@/hooks/api/usePlatform";

export function GpsDeviceManager() {
    const currentUser = useCurrentUser();
    const canManageDevices = Boolean(
        currentUser.data?.roles?.some((r) =>
            ["platform_admin", "admin", "logistics_coordinator"].includes(r),
        ),
    );

    const devicesQuery = useGpsDevices(canManageDevices);
    const registerDevice = useRegisterGpsDevice();
    const toggleStatus = useToggleGpsDeviceStatus();
    const rotateCred = useRotateGpsDeviceCredential();
    const revokeDevice = useRevokeGpsDevice();

    const [deviceIdentifier, setDeviceIdentifier] = useState("");
    const [label, setLabel] = useState("");
    const [partnerId, setPartnerId] = useState("");
    const [vehicleId, setVehicleId] = useState("");
    const [oneTimeSecret, setOneTimeSecret] = useState<string | null>(null);
    const [errorMsg, setErrorMsg] = useState<string | null>(null);

    if (!canManageDevices) {
        return (
            <Card>
                <CardContent className="pt-6">
                    <EmptyState
                        icon={ShieldAlert}
                        title="GPS device management restricted"
                        description="Only authorised platform administrators or logistics coordinators can register or revoke GPS devices."
                    />
                </CardContent>
            </Card>
        );
    }

    const handleRegister = async (e: React.FormEvent) => {
        e.preventDefault();
        setErrorMsg(null);
        setOneTimeSecret(null);
        try {
            const res = await registerDevice.mutateAsync({
                device_identifier: deviceIdentifier.trim(),
                label: label.trim(),
                partner_id: partnerId.trim(),
                vehicle_id: vehicleId.trim(),
            });
            setOneTimeSecret(res.device_secret);
            setDeviceIdentifier("");
            setLabel("");
        } catch (err) {
            setErrorMsg(err instanceof Error ? err.message : "Failed to register device.");
        }
    };

    return (
        <Card>
            <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                    <Radio className="size-4" aria-hidden="true" />
                    GPS Device Registry & Credentials
                </CardTitle>
                <CardDescription>
                    Register vehicle GPS devices. Generated credentials are shown once and stored as
                    SHA-256 hashes only.
                </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
                <form onSubmit={(e) => void handleRegister(e)} className="grid gap-2 md:grid-cols-5">
                    <Input
                        aria-label="Device identifier"
                        placeholder="Device ID (e.g. van-01-gps)"
                        value={deviceIdentifier}
                        onChange={(e) => setDeviceIdentifier(e.target.value)}
                    />
                    <Input
                        aria-label="Device label"
                        placeholder="Label (e.g. Cold Van #1)"
                        value={label}
                        onChange={(e) => setLabel(e.target.value)}
                    />
                    <Input
                        aria-label="Partner UUID"
                        placeholder="Partner UUID"
                        value={partnerId}
                        onChange={(e) => setPartnerId(e.target.value)}
                    />
                    <Input
                        aria-label="Vehicle UUID"
                        placeholder="Vehicle UUID"
                        value={vehicleId}
                        onChange={(e) => setVehicleId(e.target.value)}
                    />
                    <Button
                        type="submit"
                        disabled={
                            registerDevice.isPending ||
                            !deviceIdentifier.trim() ||
                            !label.trim() ||
                            !partnerId.trim() ||
                            !vehicleId.trim()
                        }
                    >
                        <Plus className="mr-1.5 size-4" aria-hidden="true" />
                        Register device
                    </Button>
                </form>

                {errorMsg ? (
                    <p className="text-sm text-destructive" role="alert">
                        {errorMsg}
                    </p>
                ) : null}

                {oneTimeSecret ? (
                    <div
                        role="status"
                        className="rounded-md border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950 space-y-1"
                    >
                        <p className="font-semibold">
                            One-time GPS device credential (copy now — it will not be shown again):
                        </p>
                        <code className="block break-all rounded bg-white/80 px-2 py-1">
                            {oneTimeSecret}
                        </code>
                    </div>
                ) : null}

                {devicesQuery.isLoading ? (
                    <p className="text-xs text-muted-foreground">Loading GPS devices…</p>
                ) : (devicesQuery.data?.length ?? 0) === 0 ? (
                    <EmptyState
                        icon={Radio}
                        title="No GPS devices registered"
                        description="Register a device above to enable authenticated device coordinate ingestion."
                    />
                ) : (
                    <ul className="space-y-2 text-xs">
                        {devicesQuery.data?.map((d) => (
                            <li
                                key={d.id}
                                className="flex flex-wrap items-center justify-between gap-2 rounded border p-3"
                            >
                                <div className="space-y-1">
                                    <div className="flex flex-wrap items-center gap-1.5">
                                        <span className="font-medium text-sm">{d.label}</span>
                                        <Badge variant="outline">{d.device_identifier}</Badge>
                                        <Badge
                                            variant={
                                                d.is_revoked
                                                    ? "destructive"
                                                    : d.is_active
                                                      ? "default"
                                                      : "secondary"
                                            }
                                        >
                                            {d.is_revoked
                                                ? "Revoked"
                                                : d.is_active
                                                  ? "Active"
                                                  : "Inactive"}
                                        </Badge>
                                    </div>
                                    <p className="text-muted-foreground">
                                        Prefix: <code>{d.credential_prefix}…</code> · Vehicle:{" "}
                                        {d.vehicle_id.slice(0, 8)} · Last seen:{" "}
                                        {d.last_seen_at
                                            ? new Date(d.last_seen_at).toLocaleString()
                                            : "Never"}
                                    </p>
                                </div>
                                {!d.is_revoked ? (
                                    <div className="flex flex-wrap gap-1.5">
                                        <Button
                                            size="sm"
                                            variant="outline"
                                            onClick={() =>
                                                toggleStatus.mutate({
                                                    deviceId: d.id,
                                                    isActive: !d.is_active,
                                                    reason: d.is_active
                                                        ? "Deactivated by administrator"
                                                        : "Reactivated by administrator",
                                                })
                                            }
                                        >
                                            {d.is_active ? "Deactivate" : "Activate"}
                                        </Button>
                                        <Button
                                            size="sm"
                                            variant="outline"
                                            onClick={() => {
                                                setOneTimeSecret(null);
                                                void rotateCred.mutateAsync(d.id).then((res) => {
                                                    setOneTimeSecret(res.device_secret);
                                                });
                                            }}
                                        >
                                            <KeyRound className="mr-1 size-3" aria-hidden="true" />
                                            Rotate key
                                        </Button>
                                        <Button
                                            size="sm"
                                            variant="destructive"
                                            onClick={() =>
                                                revokeDevice.mutate({
                                                    deviceId: d.id,
                                                    reason: "Revoked via device management",
                                                })
                                            }
                                        >
                                            Revoke
                                        </Button>
                                    </div>
                                ) : null}
                            </li>
                        ))}
                    </ul>
                )}
            </CardContent>
        </Card>
    );
}
