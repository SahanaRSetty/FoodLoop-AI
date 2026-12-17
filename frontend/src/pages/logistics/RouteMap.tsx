import { MapPin } from "lucide-react";
import { MapContainer, Marker, Polyline, Popup, TileLayer } from "react-leaflet";

import { EmptyState } from "@/components/shared/EmptyState";
import type { RouteStopItem } from "@/types/logistics";

export interface VehicleMapPosition {
    latitude: number;
    longitude: number;
    label?: string;
    sourceBadge?: string;
    updatedAt?: string | null;
}

interface RouteMapProps {
    stops: RouteStopItem[];
    vehiclePosition?: VehicleMapPosition | null;
}

export function RouteMap({ stops, vehiclePosition }: RouteMapProps) {
    if (stops.length === 0 && !vehiclePosition) {
        return (
            <EmptyState
                icon={MapPin}
                title="No route coordinates loaded"
                description="Select an assignment or optimize a route to preview stops and vehicle location."
            />
        );
    }

    const positions: Array<[number, number]> = stops.map((s) => [Number(s.latitude), Number(s.longitude)]);
    const center: [number, number] = vehiclePosition
        ? [vehiclePosition.latitude, vehiclePosition.longitude]
        : positions[0];

    return (
        <div className="h-72 w-full overflow-hidden rounded-lg border border-border">
            <MapContainer center={center} zoom={12} className="h-full w-full" scrollWheelZoom={false}>
                <TileLayer
                    attribution="&copy; OpenStreetMap contributors"
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                {stops.map((stop) => (
                    <Marker
                        key={`${stop.stop_order}-${stop.location_id}`}
                        position={[Number(stop.latitude), Number(stop.longitude)]}
                    >
                        <Popup>
                            <strong>
                                #{stop.stop_order} ({stop.stop_type.toUpperCase()})
                            </strong>
                            <div>{stop.label}</div>
                            <div>{stop.city}</div>
                        </Popup>
                    </Marker>
                ))}
                {vehiclePosition ? (
                    <Marker position={[vehiclePosition.latitude, vehiclePosition.longitude]}>
                        <Popup>
                            <strong>{vehiclePosition.label ?? "Vehicle Position"}</strong>
                            {vehiclePosition.sourceBadge ? <div>Source: {vehiclePosition.sourceBadge}</div> : null}
                            {vehiclePosition.updatedAt ? (
                                <div>Updated: {new Date(vehiclePosition.updatedAt).toLocaleString()}</div>
                            ) : null}
                        </Popup>
                    </Marker>
                ) : null}
                {positions.length > 1 ? <Polyline positions={positions} /> : null}
            </MapContainer>
        </div>
    );
}
