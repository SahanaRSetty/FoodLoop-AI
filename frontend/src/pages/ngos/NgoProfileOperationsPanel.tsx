import { CalendarClock, MapPin, PackageCheck, Warehouse } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
    useAddNgoAcceptedCategory,
    useAddNgoAvailability,
    useAddNgoServiceArea,
    useFoodCategories,
    useNgoAcceptedCategories,
    useNgoAvailability,
    useNgoCapacity,
    useNgoServiceAreas,
    useUpsertNgoCapacity,
    type NgoProfileRecord,
} from "@/hooks/api/usePlatform";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"] as const;
const STORAGE_TYPES = ["ambient", "chilled", "frozen", "hot_held"] as const;

export function NgoProfileOperationsPanel({ ngo }: { ngo: NgoProfileRecord }) {
    const categoriesQuery = useFoodCategories();
    const serviceAreasQuery = useNgoServiceAreas(ngo.id);
    const acceptedCatsQuery = useNgoAcceptedCategories(ngo.id);
    const capacityQuery = useNgoCapacity(ngo.id);
    const availabilityQuery = useNgoAvailability(ngo.id);

    const addServiceArea = useAddNgoServiceArea();
    const addCategory = useAddNgoAcceptedCategory();
    const upsertCapacity = useUpsertNgoCapacity();
    const addAvailability = useAddNgoAvailability();

    // Service area form
    const [city, setCity] = useState("");
    const [region, setRegion] = useState("");
    const [lat, setLat] = useState("");
    const [lng, setLng] = useState("");
    const [radiusKm, setRadiusKm] = useState("15");
    const [areaErr, setAreaErr] = useState<string | null>(null);
    const [areaMsg, setAreaMsg] = useState<string | null>(null);

    // Accepted category form
    const [catId, setCatId] = useState("");
    const [catNotes, setCatNotes] = useState("");
    const [catErr, setCatErr] = useState<string | null>(null);
    const [catMsg, setCatMsg] = useState<string | null>(null);

    // Capacity form
    const [storageType, setStorageType] = useState<(typeof STORAGE_TYPES)[number]>("ambient");
    const [effectiveDate, setEffectiveDate] = useState(() => new Date().toISOString().slice(0, 10));
    const [maxCap, setMaxCap] = useState("100");
    const [availCap, setAvailCap] = useState("100");
    const [capErr, setCapErr] = useState<string | null>(null);
    const [capMsg, setCapMsg] = useState<string | null>(null);

    // Availability form
    const [dayOfWeek, setDayOfWeek] = useState("0");
    const [windowStart, setWindowStart] = useState("08:00");
    const [windowEnd, setWindowEnd] = useState("18:00");
    const [availErr, setAvailErr] = useState<string | null>(null);
    const [availMsg, setAvailMsg] = useState<string | null>(null);

    const categoriesList = Array.isArray(categoriesQuery.data) ? categoriesQuery.data : [];
    const serviceAreasList = Array.isArray(serviceAreasQuery.data) ? serviceAreasQuery.data : [];
    const acceptedCatsList = Array.isArray(acceptedCatsQuery.data) ? acceptedCatsQuery.data : [];
    const capacityList = Array.isArray(capacityQuery.data) ? capacityQuery.data : [];
    const availabilityList = Array.isArray(availabilityQuery.data) ? availabilityQuery.data : [];

    const categoryMap = new Map(categoriesList.map((c) => [c.id, c.name]));

    async function handleAddArea(e: FormEvent) {
        e.preventDefault();
        setAreaErr(null);
        setAreaMsg(null);
        const nLat = Number(lat);
        const nLng = Number(lng);
        const nRad = Number(radiusKm);
        if (!city.trim()) {
            setAreaErr("City is required.");
            return;
        }
        if (Number.isNaN(nLat) || nLat < -90 || nLat > 90 || Number.isNaN(nLng) || nLng < -180 || nLng > 180) {
            setAreaErr("Valid latitude (-90..90) and longitude (-180..180) are required.");
            return;
        }
        if (Number.isNaN(nRad) || nRad <= 0) {
            setAreaErr("Radius (km) must be greater than 0.");
            return;
        }
        try {
            await addServiceArea.mutateAsync({
                ngoId: ngo.id,
                payload: {
                    city: city.trim(),
                    region: region.trim() || null,
                    center_latitude: nLat,
                    center_longitude: nLng,
                    max_radius_km: nRad,
                },
            });
            setCity("");
            setRegion("");
            setAreaMsg("Service area added.");
        } catch (err) {
            setAreaErr(err instanceof Error ? err.message : "Failed to add service area.");
        }
    }

    async function handleAddCategory(e: FormEvent) {
        e.preventDefault();
        setCatErr(null);
        setCatMsg(null);
        if (!catId) {
            setCatErr("Select a food category.");
            return;
        }
        try {
            await addCategory.mutateAsync({
                ngoId: ngo.id,
                payload: { food_category_id: catId, notes: catNotes.trim() || null },
            });
            setCatNotes("");
            setCatMsg("Accepted food category added.");
        } catch (err) {
            setCatErr(err instanceof Error ? err.message : "Failed to add accepted category.");
        }
    }

    async function handleUpsertCapacity(e: FormEvent) {
        e.preventDefault();
        setCapErr(null);
        setCapMsg(null);
        const maxVal = Number(maxCap);
        const availVal = Number(availCap);
        if (!effectiveDate) {
            setCapErr("Effective date is required.");
            return;
        }
        if (Number.isNaN(maxVal) || maxVal <= 0 || Number.isNaN(availVal) || availVal < 0) {
            setCapErr("Max capacity must be > 0 and available capacity >= 0.");
            return;
        }
        if (availVal > maxVal) {
            setCapErr("Available capacity cannot exceed max capacity.");
            return;
        }
        try {
            await upsertCapacity.mutateAsync({
                ngoId: ngo.id,
                payload: {
                    storage_type: storageType,
                    effective_date: effectiveDate,
                    max_capacity_kg: maxVal,
                    available_capacity_kg: availVal,
                },
            });
            setCapMsg("Capacity updated.");
        } catch (err) {
            setCapErr(err instanceof Error ? err.message : "Failed to update capacity.");
        }
    }

    async function handleAddAvailability(e: FormEvent) {
        e.preventDefault();
        setAvailErr(null);
        setAvailMsg(null);
        if (!windowStart || !windowEnd || windowEnd <= windowStart) {
            setAvailErr("Window end time must be after window start time.");
            return;
        }
        try {
            await addAvailability.mutateAsync({
                ngoId: ngo.id,
                payload: {
                    day_of_week: Number(dayOfWeek),
                    window_start: `${windowStart}:00`,
                    window_end: `${windowEnd}:00`,
                },
            });
            setAvailMsg("Availability window added.");
        } catch (err) {
            setAvailErr(err instanceof Error ? err.message : "Failed to add availability window.");
        }
    }

    return (
        <div className="space-y-4 border-t pt-3 text-xs">
            {/* 1. Service Areas */}
            <div className="space-y-2">
                <div className="flex items-center gap-1.5 font-semibold uppercase tracking-wide text-muted-foreground">
                    <MapPin className="size-3.5" aria-hidden="true" />
                    Service Areas ({serviceAreasList.length})
                </div>
                {serviceAreasList.length > 0 ? (
                    <ul className="space-y-1">
                        {serviceAreasList.map((sa) => (
                            <li key={sa.id} className="flex items-center justify-between rounded border px-2 py-1">
                                <span>
                                    {sa.city}
                                    {sa.region ? `, ${sa.region}` : ""} ({sa.max_radius_km} km)
                                </span>
                                <Badge variant="outline">{sa.is_active ? "Active" : "Inactive"}</Badge>
                            </li>
                        ))}
                    </ul>
                ) : (
                    <div className="text-muted-foreground">No service areas configured.</div>
                )}

                <form onSubmit={handleAddArea} className="space-y-1.5 rounded border bg-muted/20 p-2">
                    <div className="font-medium">Add service area</div>
                    {areaErr ? <div role="alert" className="text-destructive">{areaErr}</div> : null}
                    {areaMsg ? <div className="text-emerald-700 dark:text-emerald-300">{areaMsg}</div> : null}
                    <div className="grid gap-1.5 sm:grid-cols-2">
                        <Input placeholder="City" value={city} onChange={(e) => setCity(e.target.value)} className="h-7 text-xs" />
                        <Input placeholder="Region (optional)" value={region} onChange={(e) => setRegion(e.target.value)} className="h-7 text-xs" />
                    </div>
                    <div className="grid gap-1.5 sm:grid-cols-3">
                        <Input type="number" step="any" placeholder="Latitude" value={lat} onChange={(e) => setLat(e.target.value)} className="h-7 text-xs" />
                        <Input type="number" step="any" placeholder="Longitude" value={lng} onChange={(e) => setLng(e.target.value)} className="h-7 text-xs" />
                        <Input type="number" step="any" min="0.1" placeholder="Radius km" value={radiusKm} onChange={(e) => setRadiusKm(e.target.value)} className="h-7 text-xs" />
                    </div>
                    <Button type="submit" size="sm" variant="secondary" disabled={addServiceArea.isPending}>
                        {addServiceArea.isPending ? "Saving…" : "Add Service Area"}
                    </Button>
                </form>
            </div>

            {/* 2. Accepted Food Categories */}
            <div className="space-y-2 border-t pt-3">
                <div className="flex items-center gap-1.5 font-semibold uppercase tracking-wide text-muted-foreground">
                    <PackageCheck className="size-3.5" aria-hidden="true" />
                    Accepted Categories ({acceptedCatsList.length})
                </div>
                {acceptedCatsList.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                        {acceptedCatsList.map((ac) => (
                            <Badge key={ac.id} variant="secondary">
                                {categoryMap.get(ac.food_category_id) ?? ac.food_category_id.slice(0, 8)}
                            </Badge>
                        ))}
                    </div>
                ) : (
                    <div className="text-muted-foreground">No accepted categories configured.</div>
                )}

                <form onSubmit={handleAddCategory} className="space-y-1.5 rounded border bg-muted/20 p-2">
                    <div className="font-medium">Add accepted category</div>
                    {catErr ? <div role="alert" className="text-destructive">{catErr}</div> : null}
                    {catMsg ? <div className="text-emerald-700 dark:text-emerald-300">{catMsg}</div> : null}
                    <select
                        aria-label="Accepted Food Category"
                        value={catId}
                        onChange={(e) => setCatId(e.target.value)}
                        className="flex h-7 w-full rounded-md border border-input bg-background px-2 text-xs"
                    >
                        <option value="">Select category…</option>
                        {categoriesList.map((c) => (
                            <option key={c.id} value={c.id}>{c.name}</option>
                        ))}
                    </select>
                    <Input placeholder="Notes (optional)" value={catNotes} onChange={(e) => setCatNotes(e.target.value)} className="h-7 text-xs" />
                    <Button type="submit" size="sm" variant="secondary" disabled={addCategory.isPending}>
                        {addCategory.isPending ? "Saving…" : "Add Category"}
                    </Button>
                </form>
            </div>

            {/* 3. Capacity Management */}
            <div className="space-y-2 border-t pt-3">
                <div className="flex items-center gap-1.5 font-semibold uppercase tracking-wide text-muted-foreground">
                    <Warehouse className="size-3.5" aria-hidden="true" />
                    Storage Capacity
                </div>
                {capacityQuery.isError ? (
                    <div className="text-muted-foreground">
                        Capacity records are restricted to NGO organisation members or admin/operator roles.
                    </div>
                ) : capacityList.length > 0 ? (
                    <ul className="space-y-1">
                        {capacityList.slice(0, 5).map((cap) => (
                            <li key={cap.id} className="flex items-center justify-between rounded border px-2 py-1">
                                <span>{cap.effective_date} · {cap.storage_type}</span>
                                <span>{cap.available_capacity_kg} / {cap.max_capacity_kg} kg</span>
                            </li>
                        ))}
                    </ul>
                ) : (
                    <div className="text-muted-foreground">No capacity entries recorded.</div>
                )}

                <form onSubmit={handleUpsertCapacity} className="space-y-1.5 rounded border bg-muted/20 p-2">
                    <div className="font-medium">Update capacity</div>
                    {capErr ? <div role="alert" className="text-destructive">{capErr}</div> : null}
                    {capMsg ? <div className="text-emerald-700 dark:text-emerald-300">{capMsg}</div> : null}
                    <div className="grid gap-1.5 sm:grid-cols-2">
                        <select
                            aria-label="Capacity Storage Type"
                            value={storageType}
                            onChange={(e) => setStorageType(e.target.value as (typeof STORAGE_TYPES)[number])}
                            className="flex h-7 w-full rounded-md border border-input bg-background px-2 text-xs"
                        >
                            {STORAGE_TYPES.map((st) => (
                                <option key={st} value={st}>{st}</option>
                            ))}
                        </select>
                        <Input aria-label="Capacity Effective Date" type="date" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} className="h-7 text-xs" />
                    </div>
                    <div className="grid gap-1.5 sm:grid-cols-2">
                        <Input aria-label="Max Capacity (kg)" type="number" step="any" min="0.1" placeholder="Max kg" value={maxCap} onChange={(e) => setMaxCap(e.target.value)} className="h-7 text-xs" />
                        <Input aria-label="Available Capacity (kg)" type="number" step="any" min="0" placeholder="Available kg" value={availCap} onChange={(e) => setAvailCap(e.target.value)} className="h-7 text-xs" />
                    </div>
                    <Button type="submit" size="sm" variant="secondary" disabled={upsertCapacity.isPending}>
                        {upsertCapacity.isPending ? "Saving…" : "Save Capacity"}
                    </Button>
                </form>
            </div>

            {/* 4. Availability Windows */}
            <div className="space-y-2 border-t pt-3">
                <div className="flex items-center gap-1.5 font-semibold uppercase tracking-wide text-muted-foreground">
                    <CalendarClock className="size-3.5" aria-hidden="true" />
                    Availability Windows
                </div>
                {availabilityQuery.isError ? (
                    <div className="text-muted-foreground">
                        Availability windows are restricted to NGO organisation members or admin/operator roles.
                    </div>
                ) : availabilityList.length > 0 ? (
                    <ul className="space-y-1">
                        {availabilityList.map((av) => (
                            <li key={av.id} className="flex items-center justify-between rounded border px-2 py-1">
                                <span>{DAYS[av.day_of_week] ?? `Day ${av.day_of_week}`}</span>
                                <span>{av.window_start.slice(0, 5)} – {av.window_end.slice(0, 5)}</span>
                            </li>
                        ))}
                    </ul>
                ) : (
                    <div className="text-muted-foreground">No availability windows recorded.</div>
                )}

                <form onSubmit={handleAddAvailability} className="space-y-1.5 rounded border bg-muted/20 p-2">
                    <div className="font-medium">Add availability window</div>
                    {availErr ? <div role="alert" className="text-destructive">{availErr}</div> : null}
                    {availMsg ? <div className="text-emerald-700 dark:text-emerald-300">{availMsg}</div> : null}
                    <div className="grid gap-1.5 sm:grid-cols-3">
                        <select
                            aria-label="Day of Week"
                            value={dayOfWeek}
                            onChange={(e) => setDayOfWeek(e.target.value)}
                            className="flex h-7 w-full rounded-md border border-input bg-background px-2 text-xs"
                        >
                            {DAYS.map((d, idx) => (
                                <option key={d} value={String(idx)}>{d}</option>
                            ))}
                        </select>
                        <Label htmlFor="avail-start" className="sr-only">Window Start</Label>
                        <Input id="avail-start" aria-label="Window Start" type="time" value={windowStart} onChange={(e) => setWindowStart(e.target.value)} className="h-7 text-xs" />
                        <Label htmlFor="avail-end" className="sr-only">Window End</Label>
                        <Input id="avail-end" aria-label="Window End" type="time" value={windowEnd} onChange={(e) => setWindowEnd(e.target.value)} className="h-7 text-xs" />
                    </div>
                    <Button type="submit" size="sm" variant="secondary" disabled={addAvailability.isPending}>
                        {addAvailability.isPending ? "Saving…" : "Add Availability"}
                    </Button>
                </form>
            </div>
        </div>
    );
}
