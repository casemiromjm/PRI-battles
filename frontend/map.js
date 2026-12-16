/**
 * Interactive Leaflet map for exploring all battles and visualizing ranked search results.
 */
class BattleMap {
    constructor(containerId, statusEl, fitResultsBtn) {
        this.statusEl = statusEl;
        this.fitResultsBtn = fitResultsBtn;

        this.battlesById = new Map();
        this.allMarkers = new Map();     // battle_id -> L.CircleMarker (explore/background layer)
        this.resultMarkers = new Map();  // battle_id -> L.Marker (ranked search hits)
        this.activeHits = null;          // Map<battle_id, hit> or null in explore mode
        this.showOthers = true;

        this.map = L.map(containerId, { worldCopyJump: true }).setView([15, -25], 3);

        const lightGray = L.tileLayer(
            "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
            {
                attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
                maxZoom: 16,
            }
        );
        const lightGrayLabels = L.tileLayer(
            "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
            { maxZoom: 16, zIndex: 2 }
        );
        const lightBasemap = L.layerGroup([lightGray, lightGrayLabels]);

        const osm = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            maxZoom: 19,
        }).addTo(this.map);

        L.control.layers({ OpenStreetMap: osm, "Light Gray": lightBasemap }, null, { position: "topright" }).addTo(this.map);

        this.bgLayer = L.layerGroup().addTo(this.map);
        this.resultsLayer = L.layerGroup().addTo(this.map);
    }

    setBattles(battles) {
        this.battlesById.clear();
        this.allMarkers.clear();
        this.bgLayer.clearLayers();

        for (const b of battles) {
            this.battlesById.set(b.id, b);
            if (b.lat == null || b.lon == null) continue;

            const marker = L.circleMarker([b.lat, b.lon], this._exploreStyle());
            marker.bindPopup(() => this._popupHtml(b, this.activeHits?.get(b.id) || null));
            marker.addTo(this.bgLayer);
            this.allMarkers.set(b.id, marker);
        }

        this.statusEl.textContent = `Exploring ${this.allMarkers.size} geolocated battles (${battles.length} total)`;
        this.fitPreset("all");
    }

    getBattle(id) {
        return this.battlesById.get(id) || null;
    }

    hasCoords(id) {
        return this.allMarkers.has(id);
    }

    setShowOthers(visible) {
        this.showOthers = visible;
        if (this.activeHits) {
            this._syncBackgroundLayer();
        }
    }

    showResults(results) {
        this.activeHits = new Map(results.map((hit) => [hit.id, hit]));
        this.resultMarkers.clear();
        this.resultsLayer.clearLayers();

        let mapped = 0;
        const bounds = [];

        for (const hit of results) {
            const b = this.battlesById.get(hit.id);
            if (!b || b.lat == null || b.lon == null) continue;

            mapped += 1;
            bounds.push([b.lat, b.lon]);

            const icon = L.divIcon({
                className: "rank-marker",
                html: `${hit.rank}`,
                iconSize: [24, 24],
                iconAnchor: [12, 12],
                popupAnchor: [0, -12],
            });

            const marker = L.marker([b.lat, b.lon], {
                icon,
                zIndexOffset: 1000 - hit.rank,
            });
            marker.bindPopup(() => this._popupHtml(b, hit));
            marker.addTo(this.resultsLayer);
            this.resultMarkers.set(hit.id, marker);
        }

        this._syncBackgroundLayer();

        const missing = results.length - mapped;
        const missingNote = missing > 0 ? ` (${missing} without coordinates)` : "";
        this.statusEl.textContent = `Mapped ${mapped} of ${results.length} results${missingNote}`;
        this.fitResultsBtn.hidden = mapped === 0;

        if (bounds.length === 1) {
            this.map.setView(bounds[0], 8);
        } else if (bounds.length > 1) {
            this.map.fitBounds(bounds, { padding: [40, 40], maxZoom: 10 });
        }
    }

    clearResults() {
        this.activeHits = null;
        this.resultMarkers.clear();
        this.resultsLayer.clearLayers();
        this.fitResultsBtn.hidden = true;

        for (const marker of this.allMarkers.values()) {
            marker.setStyle(this._exploreStyle());
            if (!this.bgLayer.hasLayer(marker)) {
                marker.addTo(this.bgLayer);
            }
        }

        this.statusEl.textContent = `Exploring ${this.allMarkers.size} geolocated battles (${this.battlesById.size} total)`;
        this.fitPreset("all");
    }

    focusBattle(id) {
        const marker = this.resultMarkers.get(id) || this.allMarkers.get(id);
        if (!marker) return;
        const latLng = marker.getLatLng();
        this.map.setView(latLng, Math.max(this.map.getZoom(), 8), { animate: true });
        marker.openPopup();
    }

    fitPreset(preset) {
        if (preset === "pt") {
            this.map.setView([39.6, -8.1], 6);
        } else if (preset === "br") {
            this.map.setView([-14.2, -51.9], 4);
        } else if (preset === "results" && this.resultMarkers.size > 0) {
            const pts = [...this.resultMarkers.values()].map((m) => m.getLatLng());
            if (pts.length === 1) {
                this.map.setView(pts[0], 8);
            } else {
                this.map.fitBounds(pts, { padding: [40, 40], maxZoom: 10 });
            }
        } else {
            const pts = [...this.allMarkers.values()].map((m) => m.getLatLng());
            if (pts.length > 0) {
                this.map.fitBounds(pts, { padding: [25, 25] });
            }
        }
    }

    _syncBackgroundLayer() {
        for (const [id, marker] of this.allMarkers.entries()) {
            const isResult = this.activeHits?.has(id);
            const shouldShow = !isResult && this.showOthers;
            if (shouldShow) {
                marker.setStyle(this._dimStyle());
                if (!this.bgLayer.hasLayer(marker)) marker.addTo(this.bgLayer);
            } else if (this.bgLayer.hasLayer(marker)) {
                this.bgLayer.removeLayer(marker);
            }
        }
    }

    _exploreStyle() {
        return { radius: 6, color: "#fff", weight: 1.5, fillColor: "#2a78d6", fillOpacity: 0.85 };
    }

    _dimStyle() {
        return { radius: 4.5, color: "#fff", weight: 1, fillColor: "#9aa5b1", fillOpacity: 0.45 };
    }

    _escape(str) {
        const div = document.createElement("div");
        div.textContent = str ?? "";
        return div.innerHTML;
    }

    _popupHtml(battle, hit) {
        const parts = ['<div class="battle-popup">'];
        if (hit) {
            parts.push(`<div class="rank-badge">#${hit.rank} &middot; score ${hit.score.toFixed(4)}</div>`);
        }
        parts.push(`<h3>${this._escape(battle.name)}</h3>`);

        const year = battle.year_start
            ? battle.year_end && battle.year_end !== battle.year_start
                ? `${battle.year_start}–${battle.year_end}`
                : `${battle.year_start}`
            : battle.date_text || "";
        const place = [battle.location_name, battle.location_region, battle.location_country]
            .filter(Boolean)
            .join(", ");

        if (year) parts.push(`<p><strong>Date:</strong> ${this._escape(year)}</p>`);
        if (place) parts.push(`<p><strong>Location:</strong> ${this._escape(place)}</p>`);
        if (battle.commanders?.length) {
            const cmds = battle.commanders.slice(0, 4).join(", ") + (battle.commanders.length > 4 ? "…" : "");
            parts.push(`<p><strong>Commanders:</strong> ${this._escape(cmds)}</p>`);
        }
        if (battle.url) {
            parts.push(
                `<p><a href="${this._escape(battle.url)}" target="_blank" rel="noopener">Open Wikipedia article &rarr;</a></p>`
            );
        }
        parts.push("</div>");
        return parts.join("");
    }
}
