const DEFAULT_EVENTS = [
  "push",
  "pull_request",
  "issues",
  "release",
  "workflow_run",
  "deployment_status",
];

const VIEWS = {
  overview: { eyebrow: "Operations", title: "Overview" },
  config: { eyebrow: "Runtime", title: "Configuration" },
  github: { eyebrow: "Integration", title: "GitHub" },
  activity: { eyebrow: "Event log", title: "Activity" },
};

const TYPE_LABELS = {
  push: "Push",
  pull_request: "Pull request",
  issues: "Issue",
  release: "Release",
  workflow_run: "Workflow run",
  deployment_status: "Deployment",
  "repository.connected": "Repository connected",
};

const ICONS = {
  "git-branch":
    '<circle cx="6" cy="5" r="2.5"/><circle cx="6" cy="19" r="2.5"/><circle cx="18" cy="8" r="2.5"/><path d="M6 7.5v9M18 10.5c0 4-4 3.5-6 5.5-1.2 1.2-2.5 1.5-4 1.5"/>',
  activity: '<path d="M3 12h4l2.5-7 5 14 2.5-7h4"/>',
  refresh:
    '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 5v6h-6"/>',
  discord:
    '<path d="M8 12h.01M16 12h.01"/><path d="M7.5 5.5A16 16 0 0 1 12 5a16 16 0 0 1 4.5.5C18.5 8 19 10.5 19 13c0 2-.5 3.5-1.5 5-1 .5-2 .8-3 .9l-.7-1.4a12 12 0 0 1-3.6 0L9.5 19c-1-.1-2-.4-3-.9C5.5 16.5 5 15 5 13c0-2.5.5-5 2.5-7.5Z"/>',
  bot: '<rect x="4" y="8" width="16" height="12" rx="2"/><path d="M12 4v4M9 13h.01M15 13h.01M9 17h6"/>',
  server:
    '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
  repo: '<path d="M4 5a2 2 0 0 1 2-2h12v18H6a2 2 0 0 1-2-2V5Z"/><path d="M8 3v18M12 8h4"/>',
  push: '<path d="M12 19V5"/><path d="m6 11 6-6 6 6"/>',
  issues:
    '<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16h.01"/>',
  release:
    '<path d="M20.6 13.4 11 23l-9-9V3h11l7.6 7.6a2 2 0 0 1 0 2.8Z"/><circle cx="7.5" cy="8.5" r="1.5"/>',
  workflow_run:
    '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  deployment_status:
    '<path d="M12 3v12"/><path d="m8 7 4-4 4 4"/><path d="M5 15v4h14v-4"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  alert: '<path d="M12 4 3 20h18L12 4Z"/><path d="M12 10v4M12 17h.01"/>',
  external: '<path d="M7 17 17 7M8 7h9v9"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  users:
    '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9"/>',
};

const state = {
  view: "overview",
  token: localStorage.getItem("khawhom.token") || "",
  loading: false,
  loadId: 0,
  activity: { guild: "", repository: "", limit: "50" },
};

const $ = (selector) => document.querySelector(selector);

function icon(name, className = "") {
  const body = ICONS[name] || ICONS.activity;
  return `<svg class="${className}" viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`;
}

function esc(value) {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (char) =>
      ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      })[char],
  );
}

function plural(count, singular, pluralForm = `${singular}s`) {
  return Number(count) === 1 ? singular : pluralForm;
}

function formatNumber(value) {
  return new Intl.NumberFormat().format(Number(value) || 0);
}

function formatDuration(seconds) {
  const total = Math.max(0, Math.floor(Number(seconds) || 0));
  const days = Math.floor(total / 86400);
  const hours = Math.floor((total % 86400) / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (days) return `${days}d ${hours}h`;
  if (hours) return `${hours}h ${minutes}m`;
  if (minutes) return `${minutes}m`;
  return `${total}s`;
}

function timeAgo(value) {
  if (!value) return "—";
  const then = new Date(value).getTime();
  if (Number.isNaN(then)) return "—";
  const minutes = Math.floor(Math.max(0, Date.now() - then) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(then).toLocaleDateString();
}

function prettyType(type) {
  return (
    TYPE_LABELS[type] ||
    String(type || "unknown")
      .replace(/_/g, " ")
      .replace(/\b\w/g, (char) => char.toUpperCase())
  );
}

function prettyAuth(mode) {
  return { token: "Token auth", app: "GitHub App", none: "Not configured" }[mode] || mode;
}

function prettyDelivery(mode) {
  return { webhook: "Webhook", polling: "Polling", off: "Off" }[mode] || mode;
}

function eventIcon(type) {
  return (
    {
      push: "push",
      pull_request: "git-branch",
      issues: "issues",
      release: "release",
      workflow_run: "workflow_run",
      deployment_status: "deployment_status",
    }[type] || "activity"
  );
}

function initials(name) {
  return String(name || "?")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
}

class AuthError extends Error {}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.token) headers.set("Authorization", `Bearer ${state.token}`);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...options, headers });
  if (response.status === 401) {
    showAuth();
    throw new AuthError("Dashboard token required.");
  }
  const text = await response.text();
  let payload = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = text;
    }
  }
  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && payload.detail
        ? payload.detail
        : `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return payload;
}

function toast(message, isError = false) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.toggle("is-error", isError);
  element.classList.add("is-visible");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => element.classList.remove("is-visible"), 3200);
}

function showAuth(message = "") {
  $("#auth").hidden = false;
  $("#auth-error").textContent = message;
  setTimeout(() => $("#auth-token").focus(), 30);
}

function hideAuth() {
  $("#auth").hidden = true;
  $("#auth-error").textContent = "";
}

function currentView() {
  const hash = location.hash.replace("#", "");
  return VIEWS[hash] ? hash : "overview";
}

function setChrome(view) {
  const config = VIEWS[view];
  $("#page-title").textContent = config.title;
  $("#page-eyebrow").textContent = config.eyebrow;
  document.title = `${config.title} · Khawhom`;
  document.querySelectorAll(".nav-item").forEach((item) => {
    item.classList.toggle("is-active", item.dataset.view === view);
  });
}

function updatedNow() {
  $("#updated").textContent = `Updated ${new Date().toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  })}`;
}

function setConnection(online, meta) {
  const dot = $("#side-status");
  dot.classList.toggle("is-online", Boolean(online));
  dot.classList.toggle("is-offline", !online);
  $("#side-status-text").textContent = online ? "Connected" : "Offline";
  if (meta) $("#side-meta").textContent = meta;
}

function loadingState() {
  return '<div class="loading">Reading bot state</div>';
}

function errorState(message) {
  return `<div class="card pad"><div class="empty"><strong>Could not load this view</strong><span>${esc(
    message,
  )}</span></div></div>`;
}

function kvRow(label, valueHtml) {
  return `<dt>${esc(label)}</dt><dd>${valueHtml}</dd>`;
}

function mono(value) {
  return `<span class="mono">${esc(value)}</span>`;
}

function booleanValue(value, enabledLabel = "Enabled", disabledLabel = "Disabled") {
  return value
    ? `<span class="value-ok">${esc(enabledLabel)}</span>`
    : `<span class="value-muted">${esc(disabledLabel)}</span>`;
}

function secretValue(value) {
  return value
    ? '<span class="value-ok">Configured</span>'
    : '<span class="value-muted">Not set</span>';
}

function listValue(values, useMono = false) {
  const items = Array.isArray(values) ? values : [];
  if (!items.length) return '<span class="value-muted">None</span>';
  return `<span class="chips">${items
    .map(
      (item) =>
        `<span class="chip ${useMono ? "chip-mono" : ""}">${esc(item)}</span>`,
    )
    .join("")}</span>`;
}

function optional(value, fallback = "Not set") {
  return value !== null && value !== undefined && value !== ""
    ? esc(value)
    : `<span class="value-muted">${esc(fallback)}</span>`;
}

function routePanel(bot, github) {
  const githubMeta = github.available
    ? `${github.repositories.length} ${plural(
        github.repositories.length,
        "repository",
        "repositories",
      )} · ${prettyAuth(github.auth_mode)}`
    : "Module not loaded";
  const delivery = github.available ? prettyDelivery(github.delivery) : "Off";
  return `
    <div class="route">
      <div class="route-head"><span>Signal path</span><span>${esc(delivery)}</span></div>
      <div class="route-node">
        <span class="route-icon">${icon("discord")}</span>
        <div>
          <div class="route-name">Discord</div>
          <div class="route-meta">${formatNumber(bot.guild_count)} ${plural(
            bot.guild_count,
            "server",
            "servers",
          )}</div>
        </div>
        <span class="status-dot ${bot.online ? "is-online" : "is-offline"}"></span>
      </div>
      <div class="route-node is-core">
        <span class="route-icon">${icon("bot")}</span>
        <div>
          <div class="route-name">${esc(bot.name)}</div>
          <div class="route-meta">${formatNumber(bot.latency_ms)} ms · ${bot.extensions.length} ${plural(
            bot.extensions.length,
            "module",
            "modules",
          )}</div>
        </div>
        <span class="status-dot ${bot.online ? "is-online" : "is-offline"}"></span>
      </div>
      <div class="route-node">
        <span class="route-icon">${icon("git-branch")}</span>
        <div>
          <div class="route-name">GitHub</div>
          <div class="route-meta">${esc(githubMeta)}</div>
        </div>
        <span class="status-dot ${
          github.available && github.configured ? "is-online" : "is-offline"
        }"></span>
      </div>
    </div>`;
}

function chartCard(series) {
  const total = series.reduce((sum, day) => sum + day.count, 0);
  const peak = Math.max(...series.map((day) => day.count), 0);
  const head = `<div class="card-head"><div><h4 class="card-title">Event volume</h4><p class="card-meta">${formatNumber(
    total,
  )} ${plural(total, "event", "events")} recorded</p></div>${
    peak ? `<span class="chart-peak">Peak ${formatNumber(peak)}</span>` : ""
  }</div>`;
  if (!total) {
    return `<div class="card chart-card">${head}<div class="chart-body"><div class="empty"><strong>No activity yet</strong><span>Webhook deliveries and polled changes appear here.</span></div></div></div>`;
  }
  const today = new Date().toISOString().slice(0, 10);
  const bars = series
    .map((day) => {
      const height = peak ? Math.max(2, Math.round((day.count / peak) * 100)) : 2;
      const isToday = day.date === today;
      return `<div class="bar-wrap"><div class="bar ${isToday ? "is-today" : ""}" style="height:${height}%" title="${esc(
        day.date,
      )} · ${formatNumber(day.count)}"></div></div>`;
    })
    .join("");
  const labels = series
    .map(
      (day) =>
        `<span class="${day.date === today ? "is-today" : ""}">${esc(day.label)}</span>`,
    )
    .join("");
  return `<div class="card chart-card">${head}<div class="chart-body"><div class="chart-plot">${bars}</div><div class="chart-labels">${labels}</div></div></div>`;
}

function typesCard(types) {
  const total = types.reduce((sum, item) => sum + item.count, 0);
  const peak = Math.max(...types.map((item) => item.count), 0);
  const head = `<div class="card-head"><div><h4 class="card-title">Event types</h4><p class="card-meta">${formatNumber(
    total,
  )} total</p></div></div>`;
  if (!types.length) {
    return `<div class="card types-card">${head}<div class="empty"><strong>Nothing recorded</strong><span>Event types appear after the first delivery.</span></div></div>`;
  }
  const rows = types
    .map((item) => {
      const width = peak ? Math.max(4, Math.round((item.count / peak) * 100)) : 0;
      return `<div class="rank-row"><div class="rank-line"><span class="rank-name"><span class="type-dot" data-type="${esc(
        item.type,
      )}"></span><span>${esc(prettyType(item.type))}</span></span><span class="rank-count">${formatNumber(
        item.count,
      )}</span></div><div class="rank-bar"><i style="width:${width}%"></i></div></div>`;
    })
    .join("");
  return `<div class="card types-card">${head}<div class="rank-list">${rows}</div></div>`;
}

function eventRow(event) {
  const message = event.message || `${prettyType(event.event_type)} in ${event.repository}`;
  const title = event.url
    ? `<a href="${esc(event.url)}" target="_blank" rel="noreferrer">${esc(message)}</a>`
    : esc(message);
  return `<div class="list-row">
    <span class="event-icon">${icon(eventIcon(event.event_type))}</span>
    <div class="event-main">
      <div class="event-title"><span class="type-dot" data-type="${esc(
        event.event_type,
      )}"></span>${title}</div>
      <div class="event-sub">${esc(event.repository)} · ${esc(event.guild_name)} · ${esc(
        prettyType(event.event_type),
      )}</div>
    </div>
    <span class="event-time" title="${esc(event.timestamp || "")}">${timeAgo(
      event.timestamp,
    )}</span>
  </div>`;
}

function eventsList(events, emptyDescription) {
  if (!events.length) {
    return `<div class="empty"><strong>No activity</strong><span>${esc(
      emptyDescription,
    )}</span></div>`;
  }
  return `<div class="list">${events.map(eventRow).join("")}</div>`;
}

function renderOverview(data) {
  const bot = data.bot;
  const github = data.github || { available: false, repositories: [] };
  const activity = data.activity || { series: [], events: [], types: [] };
  setConnection(
    bot.online,
    `${formatNumber(bot.guild_count)} ${plural(
      bot.guild_count,
      "server",
      "servers",
    )} · ${formatNumber(bot.repository_count)} ${plural(
      bot.repository_count,
      "repository",
      "repositories",
    )}`,
  );
  return `
    <section class="hero">
      <div class="hero-copy">
        <div>
          <div class="hero-status"><span class="status-dot ${
            bot.online ? "is-online" : "is-offline"
          }"></span><span>${bot.online ? "Gateway connected" : "Gateway offline"}</span></div>
          <h2>${esc(bot.name)} ${bot.online ? "is online" : "is offline"}</h2>
          <p class="lede">A modular Discord bot that mirrors GitHub activity into your servers.</p>
        </div>
        <div class="hero-stats">
          <div class="stat"><div class="stat-label">Servers</div><div class="stat-value">${formatNumber(
            bot.guild_count,
          )}</div></div>
          <div class="stat"><div class="stat-label">Repositories</div><div class="stat-value">${formatNumber(
            bot.repository_count,
          )}</div></div>
          <div class="stat"><div class="stat-label">Latency</div><div class="stat-value">${formatNumber(
            bot.latency_ms,
          )}<small> ms</small></div></div>
          <div class="stat"><div class="stat-label">Uptime</div><div class="stat-value">${esc(
            formatDuration(bot.uptime_seconds),
          )}</div></div>
        </div>
      </div>
      ${routePanel(bot, github)}
    </section>

    <section class="section">
      <div class="section-head"><h3 class="section-title">Signal</h3><span class="section-meta">Last 7 days</span></div>
      <div class="grid-main">
        ${chartCard(activity.series || [])}
        ${typesCard(activity.types || [])}
      </div>
    </section>

    <section class="section">
      <div class="section-head"><h3 class="section-title">Recent activity</h3><a class="section-meta" href="#activity">View event log</a></div>
      <div class="card pad">${eventsList(
        activity.events || [],
        "Connect a repository to start the stream.",
      )}</div>
    </section>`;
}

function renderConfig(data) {
  const core = data.core;
  const github = data.github;
  const dashboard = data.dashboard;
  return `
    <div class="stack">
      <section class="panel">
        <div class="panel-head"><div><h3 class="panel-title">Discord</h3><p class="panel-desc">Read from the environment at startup. Restart the bot after editing <code>.env</code>.</p></div></div>
        <dl class="kv">
          ${kvRow("Token", secretValue(core.discord_token))}
          ${kvRow("Command prefix", mono(core.command_prefix))}
          ${kvRow("Activity", optional(core.activity_name, "Listening to khawhom"))}
          ${kvRow("Message content", booleanValue(core.enable_message_content))}
          ${kvRow("Log level", mono(core.log_level))}
          ${kvRow("Log file", optional(core.log_file))}
        </dl>
      </section>

      <section class="panel">
        <div class="panel-head"><div><h3 class="panel-title">Access and modules</h3><p class="panel-desc">Who can run privileged commands, and what loads when the bot starts.</p></div></div>
        <dl class="kv">
          ${kvRow("Owner IDs", listValue(core.owner_ids, true))}
          ${kvRow("Developer IDs", listValue(core.developer_ids, true))}
          ${kvRow("Sync guild IDs", listValue(core.sync_guild_ids, true))}
          ${kvRow("Initial extensions", listValue(core.initial_extensions, true))}
        </dl>
      </section>

      ${
        github
          ? `<section class="panel">
        <div class="panel-head"><div><h3 class="panel-title">GitHub</h3><p class="panel-desc">Credentials, delivery mode, and the database used by the integration.</p></div><span class="chip">${esc(
          prettyAuth(github.auth_mode),
        )}</span></div>
        <dl class="kv">
          ${kvRow("Integration", booleanValue(github.enabled))}
          ${kvRow("Token", secretValue(github.token))}
          ${kvRow("App ID", optional(github.app_id || null))}
          ${kvRow("Private key", secretValue(github.private_key))}
          ${kvRow("Private key path", optional(github.private_key_path))}
          ${kvRow("Webhook secret", secretValue(github.webhook_secret))}
          ${kvRow("Webhook path", mono(github.webhook_path))}
          ${kvRow(
            "Webhook address",
            mono(`${github.webhook_host}:${github.webhook_port}`),
          )}
          ${kvRow("Poll interval", `${formatNumber(github.poll_interval)} s`)}
          ${kvRow("Default channel", optional(github.default_channel_id))}
          ${kvRow(
            "Installation map",
            Object.keys(github.installation_guilds || {}).length
              ? `<span class="chips">${Object.entries(github.installation_guilds)
                  .map(
                    ([installation, guild]) =>
                      `<span class="chip chip-mono">${esc(installation)} → ${esc(
                        guild,
                      )}</span>`,
                  )
                  .join("")}</span>`
              : '<span class="value-muted">None</span>',
          )}
          ${kvRow("Database URL", optional(github.database_url))}
        </dl>
      </section>`
          : ""
      }

      <section class="panel">
        <div class="panel-head"><div><h3 class="panel-title">Dashboard</h3><p class="panel-desc">This console. Bind it to loopback unless you put it behind a proxy.</p></div></div>
        <dl class="kv">
          ${kvRow("Dashboard", booleanValue(dashboard.enabled))}
          ${kvRow("Address", mono(`${dashboard.host}:${dashboard.port}`))}
          ${kvRow("Access token", dashboard.auth_required ? '<span class="value-ok">Required</span>' : '<span class="value-warn">Not required</span>')}
          ${kvRow("Environment prefix", mono(data.environment_prefix))}
        </dl>
      </section>
    </div>`;
}

function guildCard(guild) {
  const events = guild.notifications.enabled_events || [];
  return `<article class="guild-card">
    <div class="guild-head">
      <span class="avatar">${
        guild.icon
          ? `<img src="${esc(guild.icon)}" alt="">`
          : esc(initials(guild.name))
      }</span>
      <div>
        <div class="guild-name">${esc(guild.name)}</div>
        <div class="guild-meta">${formatNumber(guild.member_count)} ${plural(
          guild.member_count,
          "member",
          "members",
        )} · ${formatNumber(guild.repository_count)} ${plural(
          guild.repository_count,
          "repository",
          "repositories",
        )}</div>
      </div>
    </div>
    <div class="guild-events">${
      events.length
        ? events
            .map((type) => `<span class="chip">${esc(prettyType(type))}</span>`)
            .join("")
        : '<span class="chip">No events enabled</span>'
    }</div>
    <div class="guild-meta">Channel ${
      guild.notifications.channel_id
        ? `<span class="mono">${esc(guild.notifications.channel_id)}</span>`
        : "not set"
    } · ${
      guild.notifications.mention_role_id ? "role mention on" : "no role mention"
    }</div>
    <div><button class="btn btn-secondary" type="button" data-edit-notifications data-guild="${esc(
      guild.id,
    )}">Edit notifications</button></div>
  </article>`;
}

function renderGithub(data) {
  const github = data.github;
  const guilds = data.guilds;
  const repos = data.repositories;
  const repoRows = repos.length
    ? repos
        .map(
          (repo) => `<tr>
        <td><a class="cell-main" href="${esc(repo.html_url)}" target="_blank" rel="noreferrer">${esc(
          repo.slug,
        )}</a><div class="event-sub">${esc(repo.description || "No description")}</div></td>
        <td>${esc(repo.guild_name)}</td>
        <td class="cell-mono">${esc(repo.installation_id || "—")}</td>
        <td>${repo.private ? "Private" : "Public"}</td>
        <td class="table-actions"><button class="btn btn-danger" type="button" data-disconnect data-guild="${esc(
          repo.guild_id,
        )}" data-owner="${esc(repo.owner)}" data-name="${esc(
          repo.name,
        )}">Disconnect</button></td>
      </tr>`,
        )
        .join("")
    : `<tr><td colspan="5"><div class="empty"><strong>No repositories connected</strong><span>Add one above to start receiving activity.</span></div></td></tr>`;

  const guildOptions = guilds
    .map(
      (guild) =>
        `<option value="${esc(guild.id)}">${esc(guild.name)}</option>`,
    )
    .join("");

  return `
    <div class="stack">
      <section class="panel">
        <div class="panel-head"><div><h3 class="panel-title">Delivery</h3><p class="panel-desc">Activity reaches Discord through signed webhooks or the GitHub polling loop.</p></div><span class="chip">${esc(
          prettyAuth(github.auth_mode),
        )}</span></div>
        <dl class="kv">
          ${kvRow("Integration", booleanValue(github.enabled))}
          ${kvRow("Delivery mode", esc(prettyDelivery(github.delivery)))}
          ${kvRow("Webhook server", booleanValue(github.webhook.running, "Running", "Stopped"))}
          ${kvRow("Polling loop", booleanValue(github.polling.running, "Running", "Stopped"))}
          ${kvRow("Storage", mono(github.storage))}
          ${kvRow("Default channel", optional(github.default_channel_id))}
        </dl>
      </section>

      <section class="panel">
        <div class="panel-head"><div><h3 class="panel-title">Repositories</h3><p class="panel-desc">Connect <span class="mono">owner/name</span>. The bot fetches repository metadata from GitHub.</p></div></div>
        <form id="connect-form" class="toolbar">
          <label class="field grow"><span>Server</span><select class="select" id="connect-guild" required>${
            guildOptions || '<option value="">No servers available</option>'
          }</select></label>
          <label class="field grow"><span>Repository</span><input class="input" id="connect-repo" placeholder="owner/name" required></label>
          <label class="field"><span>Installation</span><input class="input" id="connect-installation" inputmode="numeric" placeholder="Optional"></label>
          <button class="btn btn-primary" type="submit">${icon("plus")}<span>Connect</span></button>
        </form>
        <div class="table-wrap" style="margin-top:16px">
          <table>
            <thead><tr><th>Repository</th><th>Server</th><th>Installation</th><th>Visibility</th><th class="table-actions">Action</th></tr></thead>
            <tbody>${repoRows}</tbody>
          </table>
        </div>
      </section>

      <section class="section">
        <div class="section-head"><h3 class="section-title">Notification settings</h3><span class="section-meta">Per server</span></div>
        <div class="guild-grid">${
          guilds.length
            ? guilds.map(guildCard).join("")
            : '<div class="card pad"><div class="empty"><strong>No servers yet</strong><span>The bot has not joined a server.</span></div></div>'
        }</div>
      </section>
    </div>

    <dialog id="notifications-dialog">
      <div class="dialog-body">
        <form id="notifications-form">
          <div class="dialog-head">
            <div><h3 class="dialog-title" id="dialog-title">Notification settings</h3><p class="dialog-sub" id="dialog-sub"></p></div>
            <button class="icon-btn" type="button" data-close-dialog aria-label="Close">${icon(
              "x",
            )}</button>
          </div>
          <input type="hidden" id="dialog-guild">
          <div class="form-grid">
            <label class="field"><span>Channel ID</span><input class="input" id="field-channel" inputmode="numeric" placeholder="123456789012345678"></label>
            <label class="field"><span>Mention role ID</span><input class="input" id="field-role" inputmode="numeric" placeholder="Optional"></label>
          </div>
          <div class="field" style="margin-top:16px"><span>Events</span>
            <div class="check-grid">${DEFAULT_EVENTS.map(
              (type) =>
                `<label class="check"><input type="checkbox" name="events" value="${esc(
                  type,
                )}">${esc(prettyType(type))}</label>`,
            ).join("")}</div>
          </div>
          <div class="form-grid" style="margin-top:16px">
            <label class="field"><span>Mention user IDs</span><input class="input" id="field-users" placeholder="Comma separated"></label>
            <label class="field"><span>Format</span><select class="select" id="field-format"><option value="embed">Embed</option><option value="text">Text</option></select></label>
          </div>
          <div class="dialog-actions">
            <button class="btn btn-quiet" type="button" data-close-dialog>Cancel</button>
            <button class="btn btn-primary" type="submit">Save settings</button>
          </div>
        </form>
      </div>
    </dialog>`;
}

function renderActivity(data) {
  const guildOptions = [
    '<option value="">All servers</option>',
    ...data.guilds.map(
      (guild) =>
        `<option value="${esc(guild.id)}" ${
          state.activity.guild === guild.id ? "selected" : ""
        }>${esc(guild.name)}</option>`,
    ),
  ].join("");
  const repoOptions = [
    '<option value="">All repositories</option>',
    ...data.repositories.map(
      (repo) =>
        `<option value="${esc(repo.slug)}" ${
          state.activity.repository === repo.slug ? "selected" : ""
        }>${esc(repo.slug)}</option>`,
    ),
  ].join("");
  const limitOptions = ["25", "50", "100"]
    .map(
      (value) =>
        `<option value="${value}" ${
          state.activity.limit === value ? "selected" : ""
        }>${value} events</option>`,
    )
    .join("");
  return `
    <div class="stack">
      <section class="panel">
        <div class="toolbar">
          <label class="field grow"><span>Server</span><select class="select" id="filter-guild">${guildOptions}</select></label>
          <label class="field grow"><span>Repository</span><select class="select" id="filter-repository">${repoOptions}</select></label>
          <label class="field"><span>Limit</span><select class="select" id="filter-limit">${limitOptions}</select></label>
        </div>
      </section>
      <section class="card pad">
        <div class="card-head"><div><h4 class="card-title">Event log</h4><p class="card-meta">${formatNumber(
          data.events.length,
        )} ${plural(data.events.length, "event", "events")} in view</p></div></div>
        <div style="margin-top:12px">${eventsList(
          data.events,
          "No events match these filters.",
        )}</div>
      </section>
    </div>`;
}

async function loadOverview() {
  const data = await api("/api/overview");
  $("#content").innerHTML = renderOverview(data);
}

async function loadConfig() {
  const data = await api("/api/config");
  $("#content").innerHTML = renderConfig(data);
}

async function loadGithub() {
  const [github, guilds, repositories] = await Promise.all([
    api("/api/github"),
    api("/api/guilds"),
    api("/api/repositories"),
  ]);
  $("#content").innerHTML = renderGithub({ github, guilds, repositories });
  bindGithub(guilds);
}

async function loadActivity() {
  const [guilds, repositories] = await Promise.all([
    api("/api/guilds"),
    api("/api/repositories"),
  ]);
  const params = new URLSearchParams({ limit: state.activity.limit });
  if (state.activity.guild) params.set("guild_id", state.activity.guild);
  if (state.activity.repository) params.set("repository", state.activity.repository);
  const events = await api(`/api/events?${params.toString()}`);
  $("#content").innerHTML = renderActivity({ guilds, repositories, events });
  bindActivity();
}

async function refreshStatus() {
  try {
    const status = await api("/api/status");
    setConnection(
      status.online,
      `${formatNumber(status.guild_count)} ${plural(
        status.guild_count,
        "server",
        "servers",
      )} · ${formatNumber(status.repository_count)} ${plural(
        status.repository_count,
        "repository",
        "repositories",
      )}`,
    );
  } catch (error) {
    if (!(error instanceof AuthError)) {
      // Keep the last known state; the view itself already reports failures.
    }
  }
}

async function loadView() {
  const view = state.view;
  const loadId = ++state.loadId;
  state.loading = true;
  $("#refresh").disabled = true;
  if (!$("#content").innerHTML.trim()) $("#content").innerHTML = loadingState();
  try {
    if (view === "overview") await loadOverview();
    else if (view === "config") await loadConfig();
    else if (view === "github") await loadGithub();
    else if (view === "activity") await loadActivity();
    if (loadId !== state.loadId) return;
    updatedNow();
    if (view !== "overview") refreshStatus();
  } catch (error) {
    if (error instanceof AuthError) {
      if (!$("#content").innerHTML.trim()) $("#content").innerHTML = "";
      return;
    }
    if (loadId === state.loadId) {
      $("#content").innerHTML = errorState(error.message);
    }
    toast(error.message, true);
  } finally {
    if (loadId === state.loadId) {
      state.loading = false;
      $("#refresh").disabled = false;
    }
  }
}

function bindGithub(guilds) {
  const byId = new Map(guilds.map((guild) => [String(guild.id), guild]));

  const connectForm = $("#connect-form");
  if (connectForm) {
    connectForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = connectForm.querySelector('button[type="submit"]');
      const guildId = $("#connect-guild").value;
      const repository = $("#connect-repo").value.trim();
      const installation = $("#connect-installation").value.trim();
      if (!guildId || !repository) return;
      button.disabled = true;
      try {
        const payload = { repository };
        if (installation) payload.installation_id = installation;
        await api(`/api/guilds/${encodeURIComponent(guildId)}/repositories`, {
          method: "POST",
          body: JSON.stringify(payload),
        });
        toast(`Connected ${repository}`);
        await loadView();
      } catch (error) {
        toast(error.message, true);
        button.disabled = false;
      }
    });
  }

  document.querySelectorAll("[data-disconnect]").forEach((button) => {
    button.addEventListener("click", async () => {
      const guildId = button.dataset.guild;
      const owner = button.dataset.owner;
      const name = button.dataset.name;
      button.disabled = true;
      try {
        await api(
          `/api/guilds/${encodeURIComponent(guildId)}/repositories/${encodeURIComponent(
            owner,
          )}/${encodeURIComponent(name)}`,
          { method: "DELETE" },
        );
        toast(`Disconnected ${owner}/${name}`);
        await loadView();
      } catch (error) {
        toast(error.message, true);
        button.disabled = false;
      }
    });
  });

  const dialog = $("#notifications-dialog");
  const form = $("#notifications-form");

  document.querySelectorAll("[data-edit-notifications]").forEach((button) => {
    button.addEventListener("click", () => {
      const guild = byId.get(String(button.dataset.guild));
      if (!guild) return;
      const notification = guild.notifications;
      $("#dialog-guild").value = guild.id;
      $("#dialog-title").textContent = guild.name;
      $("#dialog-sub").textContent = `${formatNumber(
        guild.member_count,
      )} members · ${formatNumber(guild.repository_count)} repositories`;
      $("#field-channel").value = notification.channel_id || "";
      $("#field-role").value = notification.mention_role_id || "";
      $("#field-users").value = (notification.mention_user_ids || []).join(", ");
      $("#field-format").value = notification.format || "embed";
      form.querySelectorAll('input[name="events"]').forEach((input) => {
        input.checked = (notification.enabled_events || []).includes(input.value);
      });
      dialog.showModal();
    });
  });

  document.querySelectorAll("[data-close-dialog]").forEach((button) => {
    button.addEventListener("click", () => dialog.close());
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const guildId = $("#dialog-guild").value;
    const channel = $("#field-channel").value.trim();
    const role = $("#field-role").value.trim();
    const users = $("#field-users")
      .value.split(",")
      .map((value) => value.trim())
      .filter(Boolean);
    const events = Array.from(
      form.querySelectorAll('input[name="events"]:checked'),
      (input) => input.value,
    );
    const submit = form.querySelector('button[type="submit"]');
    submit.disabled = true;
    try {
      await api(`/api/guilds/${encodeURIComponent(guildId)}/notifications`, {
        method: "PUT",
        body: JSON.stringify({
          channel_id: channel || null,
          enabled_events: events,
          mention_role_id: role || null,
          mention_user_ids: users,
          format: $("#field-format").value,
        }),
      });
      dialog.close();
      toast("Notification settings saved");
      await loadView();
    } catch (error) {
      toast(error.message, true);
      submit.disabled = false;
    }
  });
}

function bindActivity() {
  const apply = () => {
    state.activity.guild = $("#filter-guild").value;
    state.activity.repository = $("#filter-repository").value;
    state.activity.limit = $("#filter-limit").value;
    loadView();
  };
  $("#filter-guild").addEventListener("change", apply);
  $("#filter-repository").addEventListener("change", apply);
  $("#filter-limit").addEventListener("change", apply);
}

function render() {
  state.view = currentView();
  setChrome(state.view);
  $("#content").innerHTML = "";
  loadView();
}

function setupAuth() {
  $("#auth-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const token = $("#auth-token").value.trim();
    if (!token) return;
    state.token = token;
    localStorage.setItem("khawhom.token", token);
    hideAuth();
    loadView();
  });
}

document.addEventListener("DOMContentLoaded", () => {
  setupAuth();
  $("#refresh").addEventListener("click", () => loadView());
  window.addEventListener("hashchange", render);
  if (state.token) hideAuth();
  render();
  setInterval(() => {
    if (
      document.visibilityState === "visible" &&
      !state.loading &&
      !document.querySelector("dialog[open]") &&
      $("#auth").hidden
    ) {
      loadView();
    }
  }, 20000);
});
