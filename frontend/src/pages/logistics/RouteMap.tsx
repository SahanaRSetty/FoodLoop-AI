import { MapPin } from "lucide-react";
import { MapContainer, Marker, Polyline, Popup, TileLayer } from "react-leaflet";

import { EmptyState } from "@/components/shared/EmptyState";
import type { RouteStopItem } from "@/types/logistics";

interface RouteMapProps {
    stops: RouteStopItem[];
}

export function RouteMap({ stops }: RouteMapProps) {
    if (stops.length === 0) {
        return (
            <EmptyState
                icon={MapPin}
                title="No route coordinates loaded"
                description="Select or optimize a route with pickup and NGO locations to preview the ordered stops."
            />
        );
    }

    const positions: Array<[number, number]> = stops.map((s) => [Number(s.latitude), Number(s.longitude)]);
    const center = positions[0];

    return (
        <div className="h-72 w-full overflow-hidden rounded-lg border border-border">
            <MapContainer center={center} zoom={12} className="h-full w-full" scrollWheelZoom={false}>
                <TileLayer
                    attribution="&copy; OpenStreetMap contributors"
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                {stops.map((stop) => (
                    <Marker key={`${stop.stop_order}-${stop.location_id}`} position={[Number(stop.latitude), Number(stop.longitude)]}>
                        <Popup>
                            <strong>
                                #{stop.stop_order} ({stop.stop_type.toUpperCase()})
                            </strong>
                            <div>{stop.label}</div>
                            <div>{stop.city}</div>
                        </Popup>
                    </Marker>
                ))}
                {positions.length > 1 ? <Polyline positions={positions} /> : null}
            </MapContainer>
        </div>
    );
}
