"use strict";

const $ = selector => document.querySelector(selector);
const app = $("#app");
const nav = $("#nav");
const modal = $("#modal");
const path = location.pathname;
const icons = {
  arrow: "M4 12h16m-7-7 7 7-7 7",
  check: "m4 12 5 5L20 6",
  play: "M9 5v14l11-7z",
  scan: "M3 8V5q0-2 2-2h3m8 0h3q2 0 2 2v3M3 16v3q0 2 2 2h3m8 0h3q2 0 2-2v-3M3 12h18M8 8h3m4 0h1M8 16h1m4 0h3",
  cut: "M9 6a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0M9 18a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0M8 8l13 13M8 16 21 3",
  bell: "M5 10a7 7 0 0 1 14 0c0 5 2 5 2 7H3c0-2 2-2 2-7m4 10q3 4 6 0",
  ticket: "M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4zM15 6v2m0 3v2m0 3v2",
  plus: "M12 5v14m-7-7h14",
  close: "M6 6l12 12M6 18 18 6",
  pause: "M8 5v14M16 5v14",
  external: "M14 4h6v6m0-6L10 14m-1-9H4v15h15v-5",
  pen: "M4 15 16 3l5 5L9 20l-6 1zM14 5l5 5",
};
function icon(name) {
  return `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" stroke="currentColor"
    stroke-width="2" stroke-linecap="round" stroke-linejoin="round"
    fill="${name === "play" ? "currentColor" : "none"}"><path d="${icons[name]}"/></svg>`;
}
function escapeHTML(value) {
  return String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}
const num = n => n ? "#" + String(n).padStart(3, "0") : "—";
const link = (href, label, style = "") => `<a href="${href}" class="${style}">${label}</a>`;
const button = (action, label, style = "", disabled = false) =>
  `<button type="button" data-action="${action}" class="btn ${style}" ${disabled ? "disabled" : ""}>${label}</button>`;
let timer;
function notify(message) {
  clearTimeout(timer);
  $("#toast").textContent = message;
  timer = setTimeout(() => { $("#toast").textContent = ""; }, 4800);
}

async function api(url, body) {
  const options = body ? {
    method: "POST", headers: {"Content-Type": "application/json", "X-Queue-Buddy": "1"},
    body: JSON.stringify(body),
  } : {};
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 12000);
  try {
    const res = await fetch(url, {...options, signal: controller.signal});
    const data = await res.json();
    if (!res.ok) throw Object.assign(new Error(data.error || "Something went wrong."), {status: res.status});
    return data;
  } catch (e) {
    if (!e.status) throw new Error("Connection lost. Check your network and try again.");
    throw e;
  } finally {
    clearTimeout(timeout);
  }
}

function home() {
  nav.innerHTML = `<a class="optional" href="#how">How it works</a>
    <a class="optional" href="#faq">FAQ</a><a href="/login">Staff login</a>
    <a class="btn primary small" href="/new">Create a queue ${icon("arrow")}</a>`;
  app.replaceChildren($("#home").content.cloneNode(true));
  app.querySelectorAll("[data-icon]").forEach(node => node.outerHTML = icon(node.dataset.icon));
  if (["#how", "#faq"].includes(location.hash)) $(location.hash).scrollIntoView();
}

function settingsFields(shop = {}) {
  return `<label>Business name<input name="name" autocomplete="organization" placeholder="Studio Cuts"
    maxlength="50" required value="${escapeHTML(shop.name || "")}"></label>
    <label>Minutes per customer<input name="minutes" type="number" min="1" max="240" required
    value="${shop.minutes || 15}"></label>`;
}
function auth(create) {
  document.title = (create ? "Create a queue" : "Staff login") + " • Queue Buddy";
  nav.innerHTML = link(create ? "/login" : "/new", create ? "Staff login" : "Create a queue", "btn small");
  app.innerHTML = `<section class="card narrow">
    <div class="tile lilac">${icon(create ? "ticket" : "cut")}</div>
    <h1>${create ? "Create a queue" : "Staff login"}</h1>
    <p>${create ? "Set up a waiting list and get your QR code." : "Manage your waiting list and call the next ticket."}</p>
    <form id="auth">
      ${create ? settingsFields() : ""}
      <label>Queue ID<input name="slug" placeholder="studio-cuts" autocomplete="username" required
        minlength="3" maxlength="40" pattern="[A-Za-z0-9][A-Za-z0-9\\-]{1,38}[A-Za-z0-9]">
        <small id="slugHint">Your queue link ends in /q/studio-cuts</small></label>
      <label>Staff password<input type="password" name="password" required minlength="10" maxlength="128"
        autocomplete="${create ? "new" : "current"}-password" placeholder="At least 10 characters"></label>
      ${create ? "<small>Save your ID and password. There’s no email recovery.</small>" : ""}
      <div class="error" role="alert"></div>
      <button class="btn primary">${create ? "Create a queue" : "Sign in"} ${icon("arrow")}</button>
    </form>
    <p class="center">${create ? "Already set up? " + link("/login", "Staff login") :
      "New here? " + link("/new", "Create a queue")}</p></section>`;
  const form = $("#auth");
  const id = form.elements.slug;
  const hint = () => { $("#slugHint").textContent = "Your queue link ends in /q/" + (id.value.toLowerCase() || "studio-cuts"); };
  id.oninput = () => { id.dataset.edited = "true"; hint(); };
  if (create) form.elements.name.oninput = e => {
    if (id.dataset.edited) return;
    id.value = e.target.value.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 40).replace(/^-|-$/g, "");
    hint();
  };
  form.onsubmit = async e => {
    e.preventDefault();
    const values = Object.fromEntries(new FormData(form));
    if (create) values.minutes = Number(values.minutes);
    form.querySelector("button").disabled = true;
    try {
      await api(create ? "/api/create" : "/api/login", values);
      location.replace("/staff");
    } catch (error) {
      $(".error").textContent = error.message;
      form.querySelector("button").disabled = false;
    }
  };
}

let endpoint, state, busy = false, generation = 0, polling = false;
const managing = path === "/staff" || path === "/demo";
const live = paused => `<span class="live ${paused ? "paused" : ""}"><span class="dot"></span>${paused ? "Joins paused" : "Live"}</span>`;
const demoBar = s => s.demo ? `<div class="demo">One-hour demo · Sample tickets included
  ${managing ? link("/new", "Create your own →") : path === "/sample" ? link("/demo", "Open demo controls →") : ""}</div>` : "";

function dashboard(s) {
  const line = s.line.map(row => `<li><b>${num(row.number)}</b>
      <span>${Math.max(0, Math.floor((s.time - row.joined) / 60))} min waiting</span>
      ${button("remove-" + row.number, "Remove", "text")}</li>`).join("");
  return `${demoBar(s)}<section class="wrap dashboard">
    <div class="heading">
      <div><div class="eyeline">Staff dashboard ${live(s.paused)}</div>
        <h1>${escapeHTML(s.name)}</h1><p>Queue ID · ${s.slug}</p></div>
      <div class="actions">
        ${button("settings", icon("pen") + " Edit", "small")}
        ${button(s.paused ? "resume" : "pause", s.paused ? "Resume joins" : icon("pause") + " Pause joins", "small")}
      </div>
    </div>
    <div class="columns">
      <div class="stack">
        <section class="card serving">
          <div class="eyeline">Now serving</div><strong>${num(s.serving)}</strong>
          <div class="actions">${button("next", (s.serving ? "Finish & call next" : "Call next") + icon("arrow"), "primary", !s.waiting)}
          ${s.serving ? button("finish", "Finish") : ""}</div>
        </section>
        <section class="card list">
          <div class="bar"><h2>Waiting (${s.waiting})</h2>
            ${button("walkin", icon("plus") + " Add walk-in", "small", s.paused)}</div>
          <p>${s.minutes} min per customer · ${s.wait} min estimated wait for new arrivals</p>
          ${line ? `<ol>${line}</ol>` : '<p class="empty">Your waiting list is empty.</p>'}
        </section>
      </div>
      <aside class="card share">
        <h2>Join by QR</h2>
        <img class="code" src="/qr/${s.slug}.png" alt="Join ${escapeHTML(s.name)}">
        ${button("qr", icon("scan") + " Show QR code", "full")}
        <a class="public" href="/q/${s.slug}" target="_blank" rel="noopener">Customer view ${icon("external")}</a>
        <input aria-label="Customer link" readonly value="${escapeHTML(s.link)}">
        ${button("copy", "Copy link", "text")}
        ${localWarning(s)}
      </aside>
    </div>
  </section>`;
}
function localWarning(s) {
  return ["localhost", "127.0.0.1", "0.0.0.0", "[::1]"].includes(new URL(s.link).hostname)
    ? '<p class="warning">Local link only. Open the dashboard using your LAN address or public URL before sharing or printing.</p>' : "";
}

function customer(s) {
  const t = s.ticket;
  const waiting = t?.state === "waiting";
  const serving = t?.state === "serving";
  const active = waiting || serving;
  const message = {done: "Your visit is complete.", left: "You left the line.", removed: "Staff removed this ticket."};
  const info = serving ? "Please head to the counter now." :
    waiting ? (s.ahead ? "Keep this page open to follow your turn." : "You’re next. Stay nearby!") :
    t ? message[t.state] : "Get a ticket and follow your turn here.";
  return `${demoBar(s)}<section class="card narrow customer">
    <div class="bar"><div class="tile lime">${icon("ticket")}</div>${live(s.paused)}</div>
    <h1>${escapeHTML(s.name)}</h1>
    <p>${info}</p>
    <div class="pass ${serving ? "called" : ""}">
      ${active ? `<small>${serving ? "It’s your turn!" : "Your ticket"}</small><strong>${num(t.number)}</strong>` :
        `<small>Now serving</small><strong>${num(s.serving)}</strong>`}
      ${serving ? "" : `<div class="tear"></div><div class="pair">
        <div><b>${waiting ? s.ahead : s.waiting}</b>${waiting ? "Waiting ahead" : "Waiting"}</div>
        <div><b>${s.wait} min</b>Est. wait</div></div>`}
    </div>
    ${active ? `<div class="current"><span class="dot"></span>Now serving <b>${num(s.serving)}</b></div>
      ${waiting ? button("leave", "Leave the line", "text") : ""}` :
      button("join", s.paused ? "New tickets paused" : "Join the line " + icon("arrow"), "primary full", s.paused)}
    <small>Updates every 4 seconds. Use this same browser to return. No text or background alerts.</small>
  </section>`;
}

function show(data) {
  const previous = state;
  state = data;
  const called = !managing && data.ticket?.state === "serving";
  document.title = (called ? "Your turn! • " : "") + data.name + " • Queue Buddy";
  if (called && previous?.ticket?.state === "waiting") notify("It’s your turn! Please head to the counter.");
  if (!previous || JSON.stringify({...previous, time: 0}) !== JSON.stringify({...data, time: 0})
      || (managing && Math.floor(previous.time / 60) !== Math.floor(data.time / 60))) {
    const focused = document.activeElement?.dataset.action;
    app.innerHTML = managing ? dashboard(data) : customer(data);
    if (focused && !modal.open) app.querySelector(`[data-action="${focused}"]`)?.focus({preventScroll: true});
  }
  document.body.classList.remove("offline");
}
function failure(e) {
  if (e.status === 401 && managing) return location.replace("/login");
  if (!state || e.status === 404) {
    endpoint = null;
    modal.close();
    app.innerHTML = `<section class="card narrow"><h1>Queue unavailable</h1><p>${escapeHTML(e.message)}</p>
      ${link(path, "Try again", "btn primary")}</section>`;
  } else {
    document.body.classList.add("offline");
    notify(e.message);
  }
}
async function refresh() {
  if (!endpoint || polling || busy || modal.open || document.hidden) return;
  polling = true;
  const version = generation;
  try {
    const data = await api(endpoint);
    if (version === generation && !modal.open) show(data);
  } catch (e) {
    if (version === generation && !modal.open) failure(e);
  } finally { polling = false; }
}

function dialog(title, body) {
  modal.innerHTML = `<div class="bar"><h2 id="dialogTitle">${title}</h2>
    <button aria-label="Close" data-action="close">${icon("close")}</button></div>${body}`;
  modal.showModal();
}
function poster() {
  dialog("Scan to join", `<div class="poster"><h3>${escapeHTML(state.name)}</h3>
    <img class="code" alt="Join this queue" src="/qr/${state.slug}.png">
    <p>${escapeHTML(state.link)}</p>${localWarning(state)}
    <div class="actions">${button("print", "Print sign", "primary")}
    <a class="btn" href="/qr/${state.slug}.png" download>Save PNG</a></div></div>`);
}

async function change(action, extra = {}) {
  if (busy) return;
  busy = true;
  generation++;
  modal.close();
  try {
    const data = await api(endpoint, {action, revision: state.revision, slug: state.slug, ...extra});
    show(data);
    if (action === "walkin") notify("Walk-in added. Ticket " + num(data.line.at(-1).number));
    if (action === "settings") notify("Settings saved.");
  } catch (e) {
    if (e.status === 401 || e.status === 404) return failure(e);
    notify(e.message);
    if (!e.status) document.body.classList.add("offline");
    setTimeout(refresh, 100);
  } finally { busy = false; }
}
document.addEventListener("click", async e => {
  const action = e.target.closest("[data-action]")?.dataset.action;
  if (!action || busy) return;
  if (action === "close") return modal.close();
  if (action === "qr") return poster();
  if (action === "print") return window.print();
  if (action === "logout") {
    generation++;
    try { await api("/api/logout", {}); location.replace("/"); }
    catch (err) { notify(err.message); }
    return;
  }
  if (action === "copy") {
    try { await navigator.clipboard.writeText(state.link); notify("Link copied."); }
    catch { $(".share input").select(); notify("Link selected. Use your device’s Copy command."); }
    return;
  }
  if (action === "settings") {
    dialog("Queue settings", `<form>${settingsFields(state)}<button class="btn primary">Save changes</button></form>`);
    modal.querySelector("form").onsubmit = event => {
      event.preventDefault();
      const {name, minutes} = Object.fromEntries(new FormData(event.target));
      change("settings", {name, minutes: Number(minutes)});
    };
    return;
  }
  if (action === "leave" || action.startsWith("remove-")) {
    const leave = action === "leave";
    const number = leave ? state.ticket.number : Number(action.split("-")[1]);
    dialog(leave ? "Leave the line?" : "Remove " + num(number) + "?",
      `<p>Ticket ${num(number)} will lose its place.</p><div class="actions">${button("close", "Cancel")}
      ${button("confirm", leave ? "Leave" : "Remove", "danger")}</div>`);
    modal.querySelector('[data-action="confirm"]').onclick = () => change(leave ? "leave" : "remove", {number});
    return;
  }
  if (action !== "confirm") change(action);
});

async function start() {
  if (path === "/") return home();
  if (path === "/new" || path === "/login") return auth(path === "/new");
  nav.innerHTML = path === "/staff" ? button("logout", "Sign out", "small") :
    path === "/demo" ? link("/new", "Create a queue", "btn small") : "";
  try {
    let slug = path.split("/")[2];
    if (path === "/demo" || path === "/sample") slug = (await api("/api/demo", {})).slug;
    endpoint = managing ? "/api/manage" + path : "/api/q/" + slug;
    await refresh();
    setInterval(refresh, 4000);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("online", refresh);
  } catch (e) { failure(e); }
}
start();
