const form = document.getElementById("search-form");
const queryEl = document.getElementById("query");
const retrieverEl = document.getElementById("retriever");
const topKEl = document.getElementById("top-k");
const submitBtn = document.getElementById("submit-btn");
const descEl = document.getElementById("retriever-desc");
const statusEl = document.getElementById("status");
const resultsEl = document.getElementById("results");

const descriptions = new Map();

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

retrieverEl.addEventListener("change", updateDescription);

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
    for (const hit of data.results) {
        const li = document.createElement("li");
        if (hit.url) {
        const a = document.createElement("a");
        a.href = hit.url;
        a.target = "_blank";
        a.rel = "noopener";
        a.textContent = hit.name;
        li.appendChild(a);
        } else {
        li.appendChild(document.createTextNode(hit.name));
        }
        const score = document.createElement("span");
        score.className = "score";
        score.textContent = `(${hit.score.toFixed(4)})`;
        li.appendChild(score);
        resultsEl.appendChild(li);
    }
    } catch (err) {
    statusEl.textContent = `Network error: ${err.message}`;
    } finally {
    submitBtn.disabled = false;
    }
});

loadRetrievers();
