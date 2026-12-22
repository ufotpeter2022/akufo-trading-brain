const money = value =>
    Number(value || 0).toLocaleString("en-US", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });

function renderPositions(positions) {
    const table = document.getElementById("positions-table");

    if (!positions.length) {
        table.innerHTML = '<tr><td colspan="6">No open positions.</td></tr>';
        return;
    }

    table.innerHTML = positions.map(order => `
        <tr>
            <td>${order.symbol || "--"}</td>
            <td class="${String(order.side).toLowerCase()}">${order.side || "--"}</td>
            <td>${order.entry_price ?? "--"}</td>
            <td>${order.stop_loss ?? "--"}</td>
            <td>${order.take_profit ?? "--"}</td>
            <td>${order.leverage ?? "--"}x</td>
        </tr>
    `).join("");
}

const escapeHtml = value =>
    String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    }[char]));

function renderAgents(agents) {
    document.getElementById("agents-grid").innerHTML =
        agents.map(agent => {
            const name = escapeHtml(agent.name || "Unknown Agent");
            const status = ["IDLE", "WORKING", "COMPLETED", "ERROR"]
                .includes(agent.status) ? agent.status : "IDLE";
            const symbol = agent.symbol
                ? escapeHtml(agent.symbol)
                : "No active symbol";
            const activity = escapeHtml(
                agent.activity || "Waiting for activity."
            );

            const parsedTime = agent.last_updated
                ? new Date(agent.last_updated)
                : null;
            const updated = parsedTime && !Number.isNaN(parsedTime.getTime())
                ? parsedTime.toLocaleString()
                : "Time unavailable";

            return `
                <div class="agent">
                    <div class="agent-header">
                        <span class="agent-name">${name}</span>
                        <span class="agent-status status-${status.toLowerCase()}">
                            ${status}
                        </span>
                    </div>
                    <div class="agent-meta">${symbol}</div>
                    <div class="agent-activity">${activity}</div>
                    <div class="agent-time">Updated: ${escapeHtml(updated)}</div>
                </div>
            `;
        }).join("");
}

function renderActivity(events) {
    const list = document.getElementById("activity-list");

    if (!events.length) {
        list.textContent = "No saved activity yet.";
        return;
    }

    list.innerHTML = events.slice().reverse().map(event => {
        const timestamp = event.timestamp
            ? new Date(event.timestamp).toLocaleString()
            : "Time unavailable";

        return `
            <div class="activity">
                <strong>${event.event_type || "EVENT"}</strong>
                <small>${timestamp}</small>
            </div>
        `;
    }).join("");
}

function renderEngine(engine) {
    const button = document.getElementById("engine-toggle");
    const status = document.getElementById("engine-status");

    const running = engine.process_running === true || engine.running === true;
    const enabled = engine.entries_enabled === true;

    if (!running) {
        status.textContent = "Engine stopped. No new entries are running.";
        button.textContent = "START TRADING";
        button.className = "engine-button start";
    } else if (enabled) {
        status.textContent = `Engine running · New paper entries enabled · PID ${engine.pid || "--"}`;
        button.textContent = "STOP TRADING";
        button.className = "engine-button stop";
    } else {
        status.textContent = `Engine running · New entries paused · Existing positions are monitored · PID ${engine.pid || "--"}`;
        button.textContent = "START TRADING";
        button.className = "engine-button start";
    }

    button.disabled = false;
}

async function toggleEngine() {
    const button = document.getElementById("engine-toggle");
    button.disabled = true;
    button.textContent = "PLEASE WAIT...";

    try {
        const response = await fetch("/api/engine/toggle", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: "{}"
        });

        const result = await response.json();

        if (!response.ok || result.success !== true) {
            throw new Error(result.error || "Engine control failed.");
        }
    } catch (error) {
        console.error("Engine control error:", error);
        document.getElementById("engine-status").textContent = error.message;
    } finally {
        await refreshDashboard();
        button.disabled = false;
    }
}

document.getElementById("engine-toggle").addEventListener("click", toggleEngine);

let dashboardRefreshing = false;

async function refreshDashboard() {
    if (dashboardRefreshing) return;
    dashboardRefreshing = true;
    const connection = document.getElementById("connection");

    try {
        const response = await fetch("/api/dashboard", { cache: "no-store" });

        if (!response.ok) {
            throw new Error("Dashboard data unavailable");
        }

        const data = await response.json();
        const account = data.account || {};
        const system = data.system || {};
        const lockout = data.lockout || {};
        const rotation = data.rotation || {};
        const settings = data.settings || {};

        document.getElementById("equity").textContent =
            `${money(account.equity)} USDT`;

        document.getElementById("capital").textContent =
            `Initial capital: ${money(account.initial_capital)} USDT`;

        const pnl = Number(account.realized_pnl || 0);
        const pnlElement = document.getElementById("pnl");
        pnlElement.textContent = `${pnl >= 0 ? "+" : ""}${money(pnl)} USDT`;
        pnlElement.style.color = pnl >= 0 ? "var(--green)" : "var(--red)";

        document.getElementById("positions-count").textContent =
            `${data.open_position_count ?? 0} / ${data.max_open_positions ?? 10}`;

        document.getElementById("exchange").textContent = system.exchange || "--";
        document.getElementById("scanner-exchange").textContent = system.exchange || "--";
        document.getElementById("scanner-index").textContent =
            Number(rotation.next_index || 0);

        const locked = lockout.locked === true;
        document.getElementById("lockout-status").textContent =
            locked ? "TRADING LOCKED" : "No active lockout";

        document.getElementById("lockout-detail").textContent =
            locked ? "LOCKED" : "UNLOCKED";

        document.getElementById("lockout-detail").style.color =
            locked ? "var(--red)" : "var(--green)";

        document.getElementById("restart-mode").textContent =
            settings.lockout_restart_mode || "MIDNIGHT";

        renderSettings(settings);
        renderEngine(data.engine || {});
        renderPositions(data.open_positions || []);
        renderAgents(data.agents || []);
        renderActivity(data.recent_activity || []);

        connection.textContent = "● Connected";
        connection.style.color = "var(--green)";
    } catch (error) {
        connection.textContent = "● Connection error";
        connection.style.color = "var(--red)";
        console.error(error);
    }
}

refreshDashboard();
setInterval(refreshDashboard, 10000);

let settingsFormDirty = false;

function renderSettings(settings) {
    const form = document.getElementById("settings-form");
    if (!form) return;

    if (!settingsFormDirty) {
        for (const [key, value] of Object.entries(settings)) {
            const field = form.elements.namedItem(key);
            if (field) field.value = value;
        }
    }

    document.getElementById("max-positions-label").textContent =
        `Maximum ${settings.max_open_positions ?? 10} positions`;
    document.getElementById("daily-loss-value").textContent =
        `${settings.max_daily_loss_percent ?? 25}%`;
    document.getElementById("margin-mode-value").textContent =
        settings.margin_mode || "ISOLATED";
    document.getElementById("max-risk-value").textContent =
        `${settings.risk_percent ?? 3}%`;
    document.getElementById("max-leverage-value").textContent =
        `${settings.leverage ?? 15}x`;
}

const settingsForm = document.getElementById("settings-form");

if (settingsForm) {
    settingsForm.addEventListener("input", () => {
        settingsFormDirty = true;
    });

    settingsForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const button = document.getElementById("save-settings");
        const status = document.getElementById("settings-status");
        const formData = new FormData(settingsForm);
        const payload = Object.fromEntries(formData.entries());

        for (const key of [
            "max_open_positions",
            "leverage",
            "max_daily_loss_percent",
            "risk_percent",
            "minimum_risk_reward",
            "minimum_confidence"
        ]) {
            payload[key] = Number(payload[key]);
        }

        button.disabled = true;
        status.textContent = "Saving settings...";

        try {
            const response = await fetch("/api/settings", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });

            const result = await response.json();

            if (!response.ok || result.success !== true) {
                throw new Error(result.error || "Settings could not be saved.");
            }

            settingsFormDirty = false;
            renderSettings(result.settings || payload);
            status.textContent =
                "Saved. The engine will apply changes on its next reload, within about 5 minutes.";
            await refreshDashboard();
        } catch (error) {
            status.textContent = error.message;
        } finally {
            button.disabled = false;
        }
    });
}
