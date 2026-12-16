import { Plus, Trash2 } from "lucide-react";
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
    useCreateDonation,
    useCreateLocation,
    useCreateOrganisation,
    useMyMemberships,
    type CreateDonationItemPayload,
    type DonationRecord,
    type FoodCategoryItem,
} from "@/hooks/api/usePlatform";

type StorageRequirement = "ambient" | "chilled" | "frozen" | "hot_held";

const STORAGE_OPTIONS: StorageRequirement[] = ["ambient", "chilled", "frozen", "hot_held"];

interface DraftItemRow {
    food_category_id: string;
    name: string;
    quantity: string;
    unit: string;
    estimated_weight_kg: string;
    storage_requirement: StorageRequirement;
}

function toStorageRequirement(value: string | undefined): StorageRequirement {
    if (value === "chilled" || value === "frozen" || value === "hot_held") {
        return value;
    }
    return "ambient";
}

function createEmptyItem(categories: FoodCategoryItem[]): DraftItemRow {
    const first = categories[0];
    return {
        food_category_id: first?.id ?? "",
        name: "",
        quantity: "1",
        unit: "kg",
        estimated_weight_kg: "1",
        storage_requirement: toStorageRequirement(first?.default_storage),
    };
}

function formatError(err: unknown): string {
    if (err instanceof Error && err.message) return err.message;
    return "Request failed. Please verify the entered details.";
}

interface CreateDonationDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    categories: FoodCategoryItem[];
    onCreated?: (donation: DonationRecord) => void;
}

export function CreateDonationDialog({
    open,
    onOpenChange,
    categories,
    onCreated,
}: CreateDonationDialogProps) {
    const membershipsQuery = useMyMemberships(open);
    const createDonation = useCreateDonation();
    const createOrg = useCreateOrganisation();
    const createLocation = useCreateLocation();

    const activeMemberships = (membershipsQuery.data ?? []).filter((m) => m.is_active);

    const [donorOrgId, setDonorOrgId] = useState("");
    const [pickupLocationId, setPickupLocationId] = useState("");
    const [title, setTitle] = useState("");
    const [description, setDescription] = useState("");
    const [pickupStart, setPickupStart] = useState("");
    const [pickupEnd, setPickupEnd] = useState("");
    const [expiresAt, setExpiresAt] = useState("");
    const [items, setItems] = useState<DraftItemRow[]>(() => [createEmptyItem(categories)]);
    const [formError, setFormError] = useState<string | null>(null);

    // Optional inline setup helpers when donor has no org or location UUID yet
    const [showNewOrg, setShowNewOrg] = useState(false);
    const [newOrgName, setNewOrgName] = useState("");
    const [showNewLocation, setShowNewLocation] = useState(false);
    const [locLabel, setLocLabel] = useState("");
    const [locAddress, setLocAddress] = useState("");
    const [locCity, setLocCity] = useState("");
    const [locLat, setLocLat] = useState("");
    const [locLng, setLocLng] = useState("");
    const [setupMessage, setSetupMessage] = useState<string | null>(null);

    useEffect(() => {
        if (!donorOrgId && activeMemberships.length > 0) {
            setDonorOrgId(activeMemberships[0].organisation_id);
        }
    }, [activeMemberships, donorOrgId]);

    useEffect(() => {
        if (categories.length === 0) return;
        setItems((prev) =>
            prev.map((item) =>
                item.food_category_id
                    ? item
                    : {
                          ...item,
                          food_category_id: categories[0].id,
                          storage_requirement: toStorageRequirement(categories[0].default_storage),
                      },
            ),
        );
    }, [categories]);

    async function handleCreateOrg() {
        setFormError(null);
        setSetupMessage(null);
        if (!newOrgName.trim()) {
            setFormError("Please enter a donor organisation name.");
            return;
        }
        try {
            const org = await createOrg.mutateAsync({
                name: newOrgName.trim(),
                org_type: "donor",
            });
            setDonorOrgId(org.id);
            setNewOrgName("");
            setShowNewOrg(false);
            setShowNewLocation(true);
            setSetupMessage(`Created donor organisation "${org.name}". Next, add a pickup location.`);
        } catch (err) {
            setFormError(formatError(err));
        }
    }

    async function handleCreateLocation() {
        setFormError(null);
        setSetupMessage(null);
        if (!donorOrgId.trim()) {
            setFormError("Select or create a donor organisation before adding a pickup location.");
            return;
        }
        const lat = Number(locLat);
        const lng = Number(locLng);
        if (!locLabel.trim() || !locAddress.trim() || !locCity.trim()) {
            setFormError("Location label, street address, and city are required.");
            return;
        }
        if (Number.isNaN(lat) || lat < -90 || lat > 90 || Number.isNaN(lng) || lng < -180 || lng > 180) {
            setFormError("Enter valid latitude (-90 to 90) and longitude (-180 to 180).");
            return;
        }
        try {
            const loc = await createLocation.mutateAsync({
                orgId: donorOrgId.trim(),
                payload: {
                    label: locLabel.trim(),
                    address_line_1: locAddress.trim(),
                    city: locCity.trim(),
                    latitude: lat,
                    longitude: lng,
                    is_primary: true,
                },
            });
            setPickupLocationId(loc.id);
            setLocLabel("");
            setLocAddress("");
            setLocCity("");
            setLocLat("");
            setLocLng("");
            setShowNewLocation(false);
            setSetupMessage(`Created pickup location "${loc.label}".`);
        } catch (err) {
            setFormError(formatError(err));
        }
    }

    function updateItem(index: number, patch: Partial<DraftItemRow>) {
        setItems((prev) => prev.map((row, idx) => (idx === index ? { ...row, ...patch } : row)));
    }

    function handleCategoryChange(index: number, categoryId: string) {
        const cat = categories.find((c) => c.id === categoryId);
        updateItem(index, {
            food_category_id: categoryId,
            storage_requirement: toStorageRequirement(cat?.default_storage),
        });
    }

    async function handleSubmit(e: FormEvent) {
        e.preventDefault();
        setFormError(null);

        if (!donorOrgId.trim()) {
            setFormError("Donor organisation ID is required.");
            return;
        }
        if (!pickupLocationId.trim()) {
            setFormError("Pickup location ID is required.");
            return;
        }
        if (!title.trim()) {
            setFormError("Donation title is required.");
            return;
        }
        if (!pickupStart || !pickupEnd) {
            setFormError("Pickup window start and end are required.");
            return;
        }
        const startDate = new Date(pickupStart);
        const endDate = new Date(pickupEnd);
        if (Number.isNaN(startDate.getTime()) || Number.isNaN(endDate.getTime()) || endDate <= startDate) {
            setFormError("Pickup window end must be after pickup window start.");
            return;
        }
        if (items.length === 0) {
            setFormError("At least one food item is required.");
            return;
        }

        const parsedItems: CreateDonationItemPayload[] = [];
        for (let i = 0; i < items.length; i += 1) {
            const row = items[i];
            const qty = Number(row.quantity);
            const weight = Number(row.estimated_weight_kg);
            if (!row.food_category_id) {
                setFormError(`Item ${i + 1}: please select a food category.`);
                return;
            }
            if (!row.name.trim()) {
                setFormError(`Item ${i + 1}: item name is required.`);
                return;
            }
            if (Number.isNaN(qty) || qty <= 0) {
                setFormError(`Item ${i + 1}: quantity must be greater than 0.`);
                return;
            }
            if (Number.isNaN(weight) || weight < 0) {
                setFormError(`Item ${i + 1}: estimated weight must be 0 or greater.`);
                return;
            }
            parsedItems.push({
                food_category_id: row.food_category_id,
                name: row.name.trim(),
                quantity: qty,
                unit: row.unit.trim() || "kg",
                estimated_weight_kg: weight,
                storage_requirement: row.storage_requirement,
            });
        }

        try {
            const created = await createDonation.mutateAsync({
                donor_organisation_id: donorOrgId.trim(),
                pickup_location_id: pickupLocationId.trim(),
                title: title.trim(),
                description: description.trim() ? description.trim() : null,
                pickup_window_start: startDate.toISOString(),
                pickup_window_end: endDate.toISOString(),
                expires_at: expiresAt ? new Date(expiresAt).toISOString() : null,
                items: parsedItems,
            });
            setTitle("");
            setDescription("");
            setPickupStart("");
            setPickupEnd("");
            setExpiresAt("");
            setItems([createEmptyItem(categories)]);
            setSetupMessage(null);
            onCreated?.(created);
            onOpenChange(false);
        } catch (err) {
            setFormError(formatError(err));
        }
    }

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
                <DialogHeader>
                    <DialogTitle>Create surplus food donation</DialogTitle>
                    <DialogDescription>
                        New donations start in <strong>draft</strong> status and require submission and
                        human food-safety review before matching.
                    </DialogDescription>
                </DialogHeader>

                <form onSubmit={handleSubmit} className="space-y-4">
                    {formError ? (
                        <div
                            role="alert"
                            className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive"
                        >
                            {formError}
                        </div>
                    ) : null}
                    {setupMessage ? (
                        <div className="rounded-md border border-emerald-600/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-800 dark:text-emerald-200">
                            {setupMessage}
                        </div>
                    ) : null}

                    {/* Organisation & Location */}
                    <div className="grid gap-3 sm:grid-cols-2">
                        <div className="space-y-1.5">
                            <div className="flex items-center justify-between gap-2">
                                <Label htmlFor="donation-org-id">Donor Organisation ID</Label>
                                <button
                                    type="button"
                                    className="text-xs text-primary underline-offset-2 hover:underline"
                                    onClick={() => setShowNewOrg((v) => !v)}
                                >
                                    {showNewOrg ? "Hide org setup" : "+ New donor org"}
                                </button>
                            </div>
                            {activeMemberships.length > 0 ? (
                                <select
                                    id="donation-org-id"
                                    value={donorOrgId}
                                    onChange={(e) => setDonorOrgId(e.target.value)}
                                    className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-xs"
                                >
                                    {activeMemberships.map((m) => (
                                        <option key={m.id} value={m.organisation_id}>
                                            {m.organisation_id} ({m.role})
                                        </option>
                                    ))}
                                </select>
                            ) : (
                                <Input
                                    id="donation-org-id"
                                    placeholder="Organisation UUID"
                                    value={donorOrgId}
                                    onChange={(e) => setDonorOrgId(e.target.value)}
                                />
                            )}
                        </div>

                        <div className="space-y-1.5">
                            <div className="flex items-center justify-between gap-2">
                                <Label htmlFor="donation-location-id">Pickup Location ID</Label>
                                <button
                                    type="button"
                                    className="text-xs text-primary underline-offset-2 hover:underline"
                                    onClick={() => setShowNewLocation((v) => !v)}
                                >
                                    {showNewLocation ? "Hide location setup" : "+ New location"}
                                </button>
                            </div>
                            <Input
                                id="donation-location-id"
                                placeholder="Pickup location UUID"
                                value={pickupLocationId}
                                onChange={(e) => setPickupLocationId(e.target.value)}
                            />
                        </div>
                    </div>

                    {showNewOrg ? (
                        <div className="rounded-lg border bg-muted/30 p-3 space-y-2">
                            <div className="text-xs font-medium">Quick-create donor organisation</div>
                            <div className="flex flex-wrap gap-2">
                                <Input
                                    placeholder="Organisation name (e.g. Green Kitchen)"
                                    value={newOrgName}
                                    onChange={(e) => setNewOrgName(e.target.value)}
                                    className="flex-1 min-w-44"
                                />
                                <Button
                                    type="button"
                                    size="sm"
                                    variant="secondary"
                                    disabled={createOrg.isPending}
                                    onClick={handleCreateOrg}
                                >
                                    {createOrg.isPending ? "Creating…" : "Create Organisation"}
                                </Button>
                            </div>
                        </div>
                    ) : null}

                    {showNewLocation ? (
                        <div className="rounded-lg border bg-muted/30 p-3 space-y-2">
                            <div className="text-xs font-medium">Quick-create pickup location</div>
                            <div className="grid gap-2 sm:grid-cols-3">
                                <Input
                                    placeholder="Label (e.g. Main Kitchen)"
                                    value={locLabel}
                                    onChange={(e) => setLocLabel(e.target.value)}
                                />
                                <Input
                                    placeholder="Street address"
                                    value={locAddress}
                                    onChange={(e) => setLocAddress(e.target.value)}
                                />
                                <Input
                                    placeholder="City"
                                    value={locCity}
                                    onChange={(e) => setLocCity(e.target.value)}
                                />
                            </div>
                            <div className="flex flex-wrap items-center gap-2">
                                <Input
                                    type="number"
                                    step="any"
                                    placeholder="Latitude (e.g. 37.7749)"
                                    value={locLat}
                                    onChange={(e) => setLocLat(e.target.value)}
                                    className="w-40"
                                />
                                <Input
                                    type="number"
                                    step="any"
                                    placeholder="Longitude (e.g. -122.4194)"
                                    value={locLng}
                                    onChange={(e) => setLocLng(e.target.value)}
                                    className="w-44"
                                />
                                <Button
                                    type="button"
                                    size="sm"
                                    variant="secondary"
                                    disabled={createLocation.isPending}
                                    onClick={handleCreateLocation}
                                >
                                    {createLocation.isPending ? "Saving…" : "Save Location"}
                                </Button>
                            </div>
                        </div>
                    ) : null}

                    {/* Core details */}
                    <div className="space-y-1.5">
                        <Label htmlFor="donation-title">Donation Title</Label>
                        <Input
                            id="donation-title"
                            placeholder="e.g. Evening bakery surplus loaves"
                            value={title}
                            onChange={(e) => setTitle(e.target.value)}
                            maxLength={200}
                        />
                    </div>

                    <div className="space-y-1.5">
                        <Label htmlFor="donation-description">Description (optional)</Label>
                        <Input
                            id="donation-description"
                            placeholder="Packaging notes, pickup access, or dietary details"
                            value={description}
                            onChange={(e) => setDescription(e.target.value)}
                        />
                    </div>

                    <div className="grid gap-3 sm:grid-cols-3">
                        <div className="space-y-1.5">
                            <Label htmlFor="pickup-start">Pickup Window Start</Label>
                            <Input
                                id="pickup-start"
                                type="datetime-local"
                                value={pickupStart}
                                onChange={(e) => setPickupStart(e.target.value)}
                            />
                        </div>
                        <div className="space-y-1.5">
                            <Label htmlFor="pickup-end">Pickup Window End</Label>
                            <Input
                                id="pickup-end"
                                type="datetime-local"
                                value={pickupEnd}
                                onChange={(e) => setPickupEnd(e.target.value)}
                            />
                        </div>
                        <div className="space-y-1.5">
                            <Label htmlFor="expires-at">Expires At (optional)</Label>
                            <Input
                                id="expires-at"
                                type="datetime-local"
                                value={expiresAt}
                                onChange={(e) => setExpiresAt(e.target.value)}
                            />
                        </div>
                    </div>

                    {/* Food Items */}
                    <div className="space-y-2">
                        <div className="flex items-center justify-between">
                            <Label>Food Items</Label>
                            <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                onClick={() => setItems((prev) => [...prev, createEmptyItem(categories)])}
                            >
                                <Plus className="size-3.5 mr-1" aria-hidden="true" />
                                Add item
                            </Button>
                        </div>

                        <div className="space-y-2">
                            {items.map((item, idx) => (
                                <div key={idx} className="rounded-lg border p-3 space-y-2">
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="text-xs font-medium text-muted-foreground">
                                            Item {idx + 1}
                                        </span>
                                        {items.length > 1 ? (
                                            <Button
                                                type="button"
                                                size="sm"
                                                variant="ghost"
                                                aria-label={`Remove item ${idx + 1}`}
                                                onClick={() =>
                                                    setItems((prev) => prev.filter((_, i) => i !== idx))
                                                }
                                            >
                                                <Trash2 className="size-3.5" aria-hidden="true" />
                                            </Button>
                                        ) : null}
                                    </div>
                                    <div className="grid gap-2 sm:grid-cols-2">
                                        <div className="space-y-1">
                                            <Label htmlFor={`item-cat-${idx}`} className="text-xs">
                                                Food Category
                                            </Label>
                                            <select
                                                id={`item-cat-${idx}`}
                                                value={item.food_category_id}
                                                onChange={(e) => handleCategoryChange(idx, e.target.value)}
                                                className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-xs"
                                            >
                                                {categories.length === 0 ? (
                                                    <option value="">No categories loaded</option>
                                                ) : null}
                                                {categories.map((cat) => (
                                                    <option key={cat.id} value={cat.id}>
                                                        {cat.name}
                                                    </option>
                                                ))}
                                            </select>
                                        </div>
                                        <div className="space-y-1">
                                            <Label htmlFor={`item-name-${idx}`} className="text-xs">
                                                Item Name
                                            </Label>
                                            <Input
                                                id={`item-name-${idx}`}
                                                placeholder="e.g. Whole wheat bread"
                                                value={item.name}
                                                onChange={(e) => updateItem(idx, { name: e.target.value })}
                                            />
                                        </div>
                                    </div>
                                    <div className="grid gap-2 sm:grid-cols-4">
                                        <div className="space-y-1">
                                            <Label htmlFor={`item-qty-${idx}`} className="text-xs">
                                                Quantity
                                            </Label>
                                            <Input
                                                id={`item-qty-${idx}`}
                                                type="number"
                                                step="any"
                                                min="0.01"
                                                value={item.quantity}
                                                onChange={(e) => updateItem(idx, { quantity: e.target.value })}
                                            />
                                        </div>
                                        <div className="space-y-1">
                                            <Label htmlFor={`item-unit-${idx}`} className="text-xs">
                                                Unit
                                            </Label>
                                            <Input
                                                id={`item-unit-${idx}`}
                                                value={item.unit}
                                                onChange={(e) => updateItem(idx, { unit: e.target.value })}
                                            />
                                        </div>
                                        <div className="space-y-1">
                                            <Label htmlFor={`item-weight-${idx}`} className="text-xs">
                                                Est. Weight (kg)
                                            </Label>
                                            <Input
                                                id={`item-weight-${idx}`}
                                                type="number"
                                                step="any"
                                                min="0"
                                                value={item.estimated_weight_kg}
                                                onChange={(e) =>
                                                    updateItem(idx, { estimated_weight_kg: e.target.value })
                                                }
                                            />
                                        </div>
                                        <div className="space-y-1">
                                            <Label htmlFor={`item-storage-${idx}`} className="text-xs">
                                                Storage
                                            </Label>
                                            <select
                                                id={`item-storage-${idx}`}
                                                value={item.storage_requirement}
                                                onChange={(e) =>
                                                    updateItem(idx, {
                                                        storage_requirement: toStorageRequirement(
                                                            e.target.value,
                                                        ),
                                                    })
                                                }
                                                className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-xs"
                                            >
                                                {STORAGE_OPTIONS.map((opt) => (
                                                    <option key={opt} value={opt}>
                                                        {opt}
                                                    </option>
                                                ))}
                                            </select>
                                        </div>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </div>

                    <DialogFooter>
                        <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                            Cancel
                        </Button>
                        <Button type="submit" disabled={createDonation.isPending}>
                            {createDonation.isPending ? "Creating…" : "Create Draft Donation"}
                        </Button>
                    </DialogFooter>
                </form>
            </DialogContent>
        </Dialog>
    );
}
