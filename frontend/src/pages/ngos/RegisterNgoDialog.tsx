import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
    useCreateLocation,
    useCreateOrganisation,
    useMyMemberships,
    useRegisterNgo,
    type NgoProfileRecord,
} from "@/hooks/api/usePlatform";

interface RegisterNgoDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    onCreated?: (ngo: NgoProfileRecord) => void;
}

export function RegisterNgoDialog({ open, onOpenChange, onCreated }: RegisterNgoDialogProps) {
    const memberships = useMyMemberships(open);
    const createOrg = useCreateOrganisation();
    const createLocation = useCreateLocation();
    const registerNgo = useRegisterNgo();

    const activeMemberships = (memberships.data ?? []).filter((m) => m.is_active);

    const [orgId, setOrgId] = useState("");
    const [primaryLocationId, setPrimaryLocationId] = useState("");
    const [ngoType, setNgoType] = useState("community_kitchen");
    const [beneficiaries, setBeneficiaries] = useState("100");
    const [hasColdStorage, setHasColdStorage] = useState(false);
    const [hasFreezerStorage, setHasFreezerStorage] = useState(false);
    const [acceptsPrepared, setAcceptsPrepared] = useState(true);

    const [showNewOrg, setShowNewOrg] = useState(false);
    const [newOrgName, setNewOrgName] = useState("");
    const [showNewLoc, setShowNewLoc] = useState(false);
    const [locLabel, setLocLabel] = useState("");
    const [locAddress, setLocAddress] = useState("");
    const [locCity, setLocCity] = useState("");
    const [locLat, setLocLat] = useState("");
    const [locLng, setLocLng] = useState("");
    const [error, setError] = useState<string | null>(null);
    const [info, setInfo] = useState<string | null>(null);

    useEffect(() => {
        if (!orgId && activeMemberships.length > 0) {
            setOrgId(activeMemberships[0].organisation_id);
        }
    }, [activeMemberships, orgId]);

    async function handleCreateOrg() {
        setError(null);
        setInfo(null);
        if (!newOrgName.trim()) {
            setError("Organisation name is required.");
            return;
        }
        try {
            const org = await createOrg.mutateAsync({
                name: newOrgName.trim(),
                org_type: "ngo",
            });
            setOrgId(org.id);
            setNewOrgName("");
            setShowNewOrg(false);
            setShowNewLoc(true);
            setInfo(`Created NGO organisation "${org.name}".`);
        } catch (err) {
            setError(err instanceof Error ? err.message : "Failed to create NGO organisation.");
        }
    }

    async function handleCreateLocation() {
        setError(null);
        setInfo(null);
        if (!orgId.trim()) {
            setError("Organisation ID is required before adding a location.");
            return;
        }
        const lat = Number(locLat);
        const lng = Number(locLng);
        if (!locLabel.trim() || !locAddress.trim() || !locCity.trim()) {
            setError("Location label, address, and city are required.");
            return;
        }
        if (Number.isNaN(lat) || lat < -90 || lat > 90 || Number.isNaN(lng) || lng < -180 || lng > 180) {
            setError("Valid latitude and longitude are required.");
            return;
        }
        try {
            const loc = await createLocation.mutateAsync({
                orgId: orgId.trim(),
                payload: {
                    label: locLabel.trim(),
                    address_line_1: locAddress.trim(),
                    city: locCity.trim(),
                    country_code: "IN",
                    latitude: lat,
                    longitude: lng,
                    is_primary: true,
                },
            });
            setPrimaryLocationId(loc.id);
            setShowNewLoc(false);
            setInfo(`Created primary location "${loc.label}".`);
        } catch (err) {
            setError(err instanceof Error ? err.message : "Failed to create location.");
        }
    }

    async function handleSubmit(e: FormEvent) {
        e.preventDefault();
        setError(null);
        if (!orgId.trim()) {
            setError("NGO Organisation ID is required.");
            return;
        }
        if (!ngoType.trim()) {
            setError("NGO type is required.");
            return;
        }
        const daily = Number(beneficiaries);
        if (Number.isNaN(daily) || daily < 0) {
            setError("Daily beneficiaries must be 0 or greater.");
            return;
        }
        try {
            const created = await registerNgo.mutateAsync({
                organisation_id: orgId.trim(),
                ngo_type: ngoType.trim(),
                primary_location_id: primaryLocationId.trim() || null,
                beneficiaries_served_daily: Math.floor(daily),
                has_cold_storage: hasColdStorage,
                has_freezer_storage: hasFreezerStorage,
                accepts_prepared_food: acceptsPrepared,
            });
            onCreated?.(created);
            onOpenChange(false);
        } catch (err) {
            setError(err instanceof Error ? err.message : "Failed to register NGO profile.");
        }
    }

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
                <DialogHeader>
                    <DialogTitle>Register NGO profile</DialogTitle>
                    <DialogDescription>
                        Newly registered NGOs start unverified until reviewed by an authorised verifier or
                        administrator.
                    </DialogDescription>
                </DialogHeader>

                <form onSubmit={handleSubmit} className="space-y-4">
                    {error ? (
                        <div
                            role="alert"
                            className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive"
                        >
                            {error}
                        </div>
                    ) : null}
                    {info ? (
                        <div className="rounded-md border border-emerald-600/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-800 dark:text-emerald-200">
                            {info}
                        </div>
                    ) : null}

                    <div className="grid gap-3 sm:grid-cols-2">
                        <div className="space-y-1.5">
                            <div className="flex items-center justify-between">
                                <Label htmlFor="ngo-org-id">NGO Organisation ID</Label>
                                <button
                                    type="button"
                                    className="text-xs text-primary underline-offset-2 hover:underline"
                                    onClick={() => setShowNewOrg((v) => !v)}
                                >
                                    {showNewOrg ? "Hide" : "+ New NGO org"}
                                </button>
                            </div>
                            <Input
                                id="ngo-org-id"
                                placeholder="Organisation UUID"
                                value={orgId}
                                onChange={(e) => setOrgId(e.target.value)}
                            />
                        </div>
                        <div className="space-y-1.5">
                            <div className="flex items-center justify-between">
                                <Label htmlFor="ngo-loc-id">Primary Location ID (optional)</Label>
                                <button
                                    type="button"
                                    className="text-xs text-primary underline-offset-2 hover:underline"
                                    onClick={() => setShowNewLoc((v) => !v)}
                                >
                                    {showNewLoc ? "Hide" : "+ New location"}
                                </button>
                            </div>
                            <Input
                                id="ngo-loc-id"
                                placeholder="Location UUID"
                                value={primaryLocationId}
                                onChange={(e) => setPrimaryLocationId(e.target.value)}
                            />
                        </div>
                    </div>

                    {showNewOrg ? (
                        <div className="rounded-md border bg-muted/30 p-3 space-y-2">
                            <div className="text-xs font-medium">Create NGO organisation</div>
                            <div className="flex gap-2">
                                <Input
                                    placeholder="NGO organisation name"
                                    value={newOrgName}
                                    onChange={(e) => setNewOrgName(e.target.value)}
                                />
                                <Button
                                    type="button"
                                    size="sm"
                                    variant="secondary"
                                    disabled={createOrg.isPending}
                                    onClick={handleCreateOrg}
                                >
                                    {createOrg.isPending ? "Creating…" : "Create Org"}
                                </Button>
                            </div>
                        </div>
                    ) : null}

                    {showNewLoc ? (
                        <div className="rounded-md border bg-muted/30 p-3 space-y-2">
                            <div className="text-xs font-medium">Create primary NGO location</div>
                            <div className="grid gap-2 sm:grid-cols-3">
                                <Input placeholder="Label" value={locLabel} onChange={(e) => setLocLabel(e.target.value)} />
                                <Input placeholder="Address" value={locAddress} onChange={(e) => setLocAddress(e.target.value)} />
                                <Input placeholder="City" value={locCity} onChange={(e) => setLocCity(e.target.value)} />
                            </div>
                            <div className="flex flex-wrap gap-2">
                                <Input type="number" step="any" placeholder="Latitude" value={locLat} onChange={(e) => setLocLat(e.target.value)} className="w-36" />
                                <Input type="number" step="any" placeholder="Longitude" value={locLng} onChange={(e) => setLocLng(e.target.value)} className="w-36" />
                                <Button type="button" size="sm" variant="secondary" disabled={createLocation.isPending} onClick={handleCreateLocation}>
                                    {createLocation.isPending ? "Saving…" : "Save Location"}
                                </Button>
                            </div>
                        </div>
                    ) : null}

                    <div className="grid gap-3 sm:grid-cols-2">
                        <div className="space-y-1.5">
                            <Label htmlFor="ngo-type">NGO Type</Label>
                            <Input
                                id="ngo-type"
                                placeholder="e.g. community_kitchen, food_bank"
                                value={ngoType}
                                onChange={(e) => setNgoType(e.target.value)}
                            />
                        </div>
                        <div className="space-y-1.5">
                            <Label htmlFor="ngo-beneficiaries">Daily Beneficiaries Served</Label>
                            <Input
                                id="ngo-beneficiaries"
                                type="number"
                                min="0"
                                value={beneficiaries}
                                onChange={(e) => setBeneficiaries(e.target.value)}
                            />
                        </div>
                    </div>

                    <div className="flex flex-wrap gap-4 text-xs">
                        <label className="flex items-center gap-1.5">
                            <input type="checkbox" checked={hasColdStorage} onChange={(e) => setHasColdStorage(e.target.checked)} />
                            Cold storage
                        </label>
                        <label className="flex items-center gap-1.5">
                            <input type="checkbox" checked={hasFreezerStorage} onChange={(e) => setHasFreezerStorage(e.target.checked)} />
                            Freezer storage
                        </label>
                        <label className="flex items-center gap-1.5">
                            <input type="checkbox" checked={acceptsPrepared} onChange={(e) => setAcceptsPrepared(e.target.checked)} />
                            Accepts prepared food
                        </label>
                    </div>

                    <DialogFooter>
                        <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                            Cancel
                        </Button>
                        <Button type="submit" disabled={registerNgo.isPending}>
                            {registerNgo.isPending ? "Registering…" : "Register NGO"}
                        </Button>
                    </DialogFooter>
                </form>
            </DialogContent>
        </Dialog>
    );
}
