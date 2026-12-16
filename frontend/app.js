const form = document.getElementById("search-form");
const queryEl = document.getElementById("query");
const retrieverEl = document.getElementById("retriever");
const topKEl = document.getElementById("top-k");
const showOthersEl = document.getElementById("show-others");
const submitBtn = document.getElementById("submit-btn");
const clearBtn = document.getElementById("clear-btn");
const descEl = document.getElementById("retriever-desc");
const statusEl = document.getElementById("status");
const resultsEl = document.getElementById("results");
const mapStatusEl = document.getElementById("map-status");
const fitResultsBtn = document.getElementById("fit-results-btn");

const descriptions = new Map();
const battleMap = new BattleMap("map", mapStatusEl, fitResultsBtn);

function updateDescription() {
    descEl.textContent = descriptions.get(retrieverEl.value) || "";
}

async function loadRetrievers() {
    try {
        const res = await fetch("/api/retrievers");
        const data = await res.json();

        for (const r of data.retriever) {
            descriptions.set(r.id, r.description);
            const opt = document.createElement("option");
            opt.value = r.id;
            opt.textContent = r.label;
            if (r.id === "setup_b") opt.selected = true;
            retrieverEl.appendChild(opt);
        }
        updateDescription();
    } catch (err) {
        statusEl.textContent = `Failed to load retrievers: ${err.message}`;
    }
}

async function loadAllBattles() {
    try {
        const res = await fetch("/api/battles");
        const data = await res.json();
        if (!res.ok) {
            mapStatusEl.textContent = `Map error: ${data.detail || res.statusText}`;
            return;
        }
        battleMap.setBattles(data.battles);
    } catch (err) {
        mapStatusEl.textContent = `Failed to load battles for map: ${err.message}`;
    }
}

retrieverEl.addEventListener("change", updateDescription);
showOthersEl.addEventListener("change", () => battleMap.setShowOthers(showOthersEl.checked));

for (const btn of document.querySelectorAll(".chip[data-preset]")) {
    btn.addEventListener("click", () => battleMap.fitPreset(btn.dataset.preset));
}

clearBtn.addEventListener("click", () => {
    queryEl.value = "";
    resultsEl.innerHTML = "";
    clearBtn.hidden = true;
    statusEl.textContent = "Explore all battles on the map or enter a query above.";
    battleMap.clearResults();
    queryEl.focus();
});

form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = queryEl.value.trim();
    if (!q) return;

    const selectedLabel = retrieverEl.options[retrieverEl.selectedIndex]?.textContent || retrieverEl.value;
    statusEl.textContent = `Searching with ${selectedLabel}...`;
    resultsEl.innerHTML = "";
    submitBtn.disabled = true;

    const t0 = performance.now();
    try {
        const params = new URLSearchParams({ q, retriever: retrieverEl.value, top_k: topKEl.value });
        const res = await fetch(`/api/search?${params}`);
        const data = await res.json();
        const elapsed = ((performance.now() - t0) / 1000).toFixed(2);

        if (!res.ok) {
            statusEl.textContent = `Error: ${data.detail || res.statusText}`;
            return;
        }

        const shown = data.results.length;
        const total = Math.max(data.num_found, shown);
        if (shown === 0) {
            statusEl.textContent = `0 results (${selectedLabel}, ${elapsed}s)`;
        } else if (shown === total) {
            statusEl.textContent = `Showing all ${shown} results (${selectedLabel}, ${elapsed}s)`;
        } else {
            statusEl.textContent = `Showing ${shown} of ${total} results (${selectedLabel}, ${elapsed}s)`;
        }

        clearBtn.hidden = false;
        battleMap.showResults(data.results);

        for (const hit of data.results) {
            const battle = battleMap.getBattle(hit.id);
            const li = document.createElement("li");

            const head = document.createElement("div");
            head.className = "result-head";

            const titleWrap = document.createElement("span");
            if (hit.url) {
                const a = document.createElement("a");
                a.href = hit.url;
                a.target = "_blank";
                a.rel = "noopener";
                a.textContent = hit.name;
                titleWrap.appendChild(a);
            } else {
                titleWrap.appendChild(document.createTextNode(hit.name));
            }
            const score = document.createElement("span");
            score.className = "score";
            score.textContent = `(${hit.score.toFixed(4)})`;
            titleWrap.appendChild(score);
            head.appendChild(titleWrap);

            if (battleMap.hasCoords(hit.id)) {
                const pinBtn = document.createElement("button");
                pinBtn.type = "button";
                pinBtn.className = "pin-btn";
                pinBtn.textContent = "Map";
                pinBtn.title = "Locate on map";
                pinBtn.addEventListener("click", () => battleMap.focusBattle(hit.id));
                head.appendChild(pinBtn);
            }
            li.appendChild(head);

            if (battle) {
                const metaParts = [];
                if (battle.year_start) {
                    metaParts.push(
                        battle.year_end && battle.year_end !== battle.year_start
                            ? `${battle.year_start}–${battle.year_end}`
                            : `${battle.year_start}`
                    );
                }
                const place = [battle.location_name, battle.location_region, battle.location_country]
                    .filter(Boolean)
                    .join(", ");
                if (place) metaParts.push(place);
                if (metaParts.length) {
                    const meta = document.createElement("div");
                    meta.className = "result-meta";
                    meta.textContent = metaParts.join(" · ");
                    li.appendChild(meta);
                }
            }

            resultsEl.appendChild(li);
        }
    } catch (err) {
        statusEl.textContent = `Network error: ${err.message}`;
    } finally {
        submitBtn.disabled = false;
    }
});

loadRetrievers();
loadAllBattles();
