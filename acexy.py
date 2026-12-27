#!/usr/bin/env python3
"""Lanzador Python para AceStream + Tailscale + DNS 1.1.1.1/WARP + server.js (Node.js) y panel.html."""
import argparse
import fcntl
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(ROOT, "logs")
LOG_FILE = os.path.join(LOGS, "ace.log")
MOTOR_LOG_FILE = os.path.join(LOGS, "motor.log")
PID_FILE = os.path.join(LOGS, "ace.pid")
SERVER_JS = os.path.join(ROOT, "server.js")
PANEL_HTML = os.path.join(ROOT, "panel.html")

DEFAULT_BASE = "https://URL.ts.net"

ENGINE_HOST = os.environ.get("ACE_ENGINE_HOST", "127.0.0.1")
ENGINE_PORT = int(os.environ.get("ACE_ENGINE_PORT", "6878"))
ENGINE_ORIGIN = f"http://{ENGINE_HOST}:{ENGINE_PORT}"
ENGINE_URL = os.environ.get("ACE_ENGINE_URL", f"{ENGINE_ORIGIN}/webui/api/service?method=get_version")

HTTP_BIND = os.environ.get("ACE_HTTP_BIND", "0.0.0.0")
HTTP_PORT = int(os.environ.get("ACE_HTTP_PORT", "8080"))

PROXY_TIMEOUT = int(float(os.environ.get("ACE_PROXY_TIMEOUT", "60")) * 1000)
PROXY_RETRIES = int(os.environ.get("ACE_PROXY_RETRIES", "3"))
GRACE_SECONDS = float(os.environ.get("ACE_GRACE_SECONDS", "20"))
DEFAULT_QUALITY = os.environ.get("ACE_DEFAULT_QUALITY", "baja").lower()

STOP = False
ACTIVE_BASE = DEFAULT_BASE
LOCK_HANDLE = None
NODE_PROC = None

# =====================================================================
# PANEL HTML EMBEBIDO (Blanco/Negro, lateral, hover amarillo, móvil)
# =====================================================================
PANEL_HTML_CONTENT = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AceStream Panel</title>
<style>
  :root {
    --bg: #ffffff;
    --sidebar-bg: #000000;
    --sidebar-text: #ffffff;
    --border: #000000;
    --border-soft: #d4d4d4;
    --text: #000000;
    --muted: #525252;
    --yellow: #facc15;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    display: flex;
    min-height: 100vh;
  }

  .sidebar {
    width: 240px;
    background: var(--sidebar-bg);
    color: var(--sidebar-text);
    display: flex;
    flex-direction: column;
    position: fixed;
    top: 0;
    left: 0;
    bottom: 0;
    z-index: 100;
    border-right: 2px solid var(--border);
    transition: transform .2s ease;
  }
  .brand {
    padding: 20px 18px;
    border-bottom: 1px solid #262626;
    font-weight: 800;
    font-size: 1.1rem;
    letter-spacing: 0.5px;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .brand span.dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: #ef4444;
    display: inline-block;
  }
  .brand span.dot.ok { background: var(--yellow); }

  nav {
    display: flex;
    flex-direction: column;
    padding: 12px 10px;
    gap: 6px;
    flex: 1;
  }
  .nav-btn {
    background: transparent;
    color: #ffffff;
    border: 1px solid transparent;
    padding: 11px 14px;
    text-align: left;
    font-size: 0.92rem;
    font-weight: 600;
    cursor: pointer;
    border-radius: 6px;
    transition: background .12s, color .12s;
  }
  .nav-btn:hover { background: var(--yellow); color: #000000; }
  .nav-btn.active { background: #ffffff; color: #000000; }
  .nav-btn.active:hover { background: var(--yellow); color: #000000; }

  .sidebar-footer {
    padding: 12px 10px;
    border-top: 1px solid #262626;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .btn-side {
    width: 100%;
    padding: 10px;
    font-weight: 700;
    font-size: 0.85rem;
    border-radius: 6px;
    cursor: pointer;
    border: 1px solid #ffffff;
    background: #000000;
    color: #ffffff;
    transition: background .12s, color .12s, border-color .12s;
  }
  .btn-side:hover { background: var(--yellow); color: #000000; border-color: var(--yellow); }

  .main {
    margin-left: 240px;
    flex: 1;
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 14px 22px;
    border-bottom: 2px solid var(--border);
    background: #ffffff;
    position: sticky;
    top: 0;
    z-index: 50;
  }
  .topbar-left { display: flex; align-items: center; gap: 12px; }
  .menu-toggle {
    display: none;
    background: #000000;
    color: #ffffff;
    border: none;
    padding: 7px 11px;
    font-weight: 800;
    border-radius: 6px;
    cursor: pointer;
  }
  .menu-toggle:hover { background: var(--yellow); color: #000000; }
  .status-pill {
    font-size: 0.8rem;
    font-weight: 700;
    padding: 4px 10px;
    border: 1px solid #000000;
    border-radius: 999px;
    background: #ffffff;
  }
  .status-pill.ok { background: var(--yellow); }

  .content { padding: 22px; max-width: 1150px; width: 100%; }
  .tab { display: none; }
  .tab.active { display: block; }

  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 14px;
    margin-bottom: 20px;
  }
  .card {
    background: #ffffff;
    border: 2px solid var(--border);
    border-radius: 8px;
    padding: 16px;
    transition: background .12s;
  }
  .card.hover-y:hover { background: var(--yellow); }
  .card-label {
    font-size: 0.78rem;
    font-weight: 700;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 6px;
  }
  .card.hover-y:hover .card-label,
  .card.hover-y:hover .card-sub { color: #000000; }
  .card-val { font-size: 1.7rem; font-weight: 800; }
  .card-sub { font-size: 0.82rem; color: var(--muted); margin-top: 4px; }
  .bar-bg {
    width: 100%;
    height: 10px;
    background: #e5e5e5;
    border: 1px solid #000000;
    margin-top: 10px;
  }
  .bar-fill { height: 100%; background: #000000; transition: width .35s ease; }

  h2 { font-size: 1.1rem; margin-bottom: 12px; font-weight: 800; }
  .table-wrap {
    overflow-x: auto;
    border: 2px solid #000000;
    border-radius: 8px;
    background: #ffffff;
  }
  table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
  th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border-soft); }
  th { background: #000000; color: #ffffff; font-size: 0.78rem; text-transform: uppercase; }
  tbody tr:hover { background: var(--yellow); }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.82rem; word-break: break-all; }
  .empty { text-align: center; padding: 20px; color: var(--muted); }

  .form-row { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
  input, select {
    flex: 1;
    min-width: 180px;
    padding: 10px 12px;
    border: 2px solid #000000;
    border-radius: 6px;
    font-size: 0.9rem;
    background: #ffffff;
    color: #000000;
  }
  .btn {
    padding: 10px 16px;
    border: 2px solid #000000;
    border-radius: 6px;
    background: #000000;
    color: #ffffff;
    font-weight: 700;
    cursor: pointer;
    transition: background .12s, color .12s;
  }
  .btn:hover { background: var(--yellow); color: #000000; }
  .btn.outline { background: #ffffff; color: #000000; }
  .btn.outline:hover { background: var(--yellow); }

  .log-box {
    background: #000000;
    color: #ffffff;
    border: 2px solid #000000;
    border-radius: 8px;
    padding: 14px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.78rem;
    max-height: 460px;
    overflow: auto;
    white-space: pre-wrap;
    word-break: break-all;
  }

  .overlay { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.45); z-index: 90; }
  #toast {
    position: fixed;
    bottom: 18px;
    right: 18px;
    background: #000000;
    color: var(--yellow);
    border: 2px solid var(--yellow);
    padding: 11px 16px;
    border-radius: 6px;
    font-weight: 700;
    display: none;
    z-index: 200;
  }

  @media (max-width: 768px) {
    .sidebar { transform: translateX(-100%); }
    .sidebar.open { transform: translateX(0); }
    .overlay.open { display: block; }
    .main { margin-left: 0; }
    .menu-toggle { display: inline-block; }
    .content { padding: 14px; }
    .card-val { font-size: 1.4rem; }
  }
</style>
</head>
<body>

<div class="overlay" id="overlay" onclick="toggleSidebar(false)"></div>

<aside class="sidebar" id="sidebar">
  <div class="brand">
    <span>ACE PROXY</span>
    <span class="dot" id="sideDot"></span>
  </div>
  <nav>
    <button class="nav-btn active" onclick="openTab('estado', this)">Estado y Red</button>
    <button class="nav-btn" onclick="openTab('clientes', this)">Clientes</button>
    <button class="nav-btn" onclick="openTab('canales', this)">Generador / Calidad</button>
    <button class="nav-btn" onclick="openTab('logs', this)">Logs</button>
  </nav>
  <div class="sidebar-footer">
    <button class="btn-side" onclick="reiniciarMotor()">Reiniciar Motor</button>
    <button class="btn-side" onclick="reiniciarPC()">Reiniciar PC</button>
  </div>
</aside>

<div class="main">
  <header class="topbar">
    <div class="topbar-left">
      <button class="menu-toggle" onclick="toggleSidebar()">☰</button>
      <strong id="pageTitle">Estado y Red</strong>
    </div>
    <span class="status-pill" id="motorPill">Comprobando...</span>
  </header>

  <main class="content">
    <section class="tab active" id="tab-estado">
      <div class="grid">
        <div class="card hover-y">
          <div class="card-label">CPU</div>
          <div class="card-val" id="cpuVal">--%</div>
          <div class="card-sub" id="cpuSub">-- núcleos</div>
          <div class="bar-bg"><div class="bar-fill" id="cpuBar" style="width:0%"></div></div>
        </div>
        <div class="card hover-y">
          <div class="card-label">RAM</div>
          <div class="card-val" id="ramVal">--%</div>
          <div class="card-sub" id="ramSub">-- / -- GB</div>
          <div class="bar-bg"><div class="bar-fill" id="ramBar" style="width:0%"></div></div>
        </div>
        <div class="card hover-y">
          <div class="card-label">Bajada (RX)</div>
          <div class="card-val" id="rxVal">0.00 Mbps</div>
          <div class="card-sub" id="ifaceSub">Red: --</div>
        </div>
        <div class="card hover-y">
          <div class="card-label">Subida (TX)</div>
          <div class="card-val" id="txVal">0.00 Mbps</div>
          <div class="card-sub" id="uptimeSub">Uptime: --</div>
        </div>
      </div>

      <div class="card">
        <h2>Resumen rápido</h2>
        <p class="card-sub">
          DNS: <strong id="quickDns">1.1.1.1 / 1.0.0.1</strong> |
          Clientes: <strong id="quickClients">0</strong> |
          Caché HLS: <strong id="quickCache">0</strong> |
          Calidad por defecto: <strong id="quickMode">baja</strong> (sin transcodificación).
        </p>
      </div>
    </section>

    <section class="tab" id="tab-clientes">
      <h2>Quién está conectado (1 canal por IP, motor compartido)</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>IP</th>
              <th>Canal / Sesión</th>
              <th>Calidad</th>
              <th>Inactivo</th>
              <th>Enviado</th>
            </tr>
          </thead>
          <tbody id="sessionsBody">
            <tr><td colspan="5" class="empty">No hay clientes conectados</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="tab" id="tab-canales">
      <div class="card" style="margin-bottom:16px;">
        <h2>Enlace rápido y calidad baja por defecto (sin transcodificar)</h2>
        <p class="card-sub" style="margin-bottom:12px;">
          Todos los canales arrancan en modo <strong>baja</strong> (si el canal ofrece varias calidades HLS, se elige automáticamente la de menor bitrate).
        </p>
        <div class="form-row">
          <input type="text" id="aceIdInput" placeholder="Pega el ID o hash AceStream...">
          <select id="qualitySelect">
            <option value="baja" selected>Baja (por defecto - poco internet)</option>
            <option value="auto">Auto (adaptativo)</option>
            <option value="alta">Alta (máxima disponible)</option>
          </select>
        </div>
        <div class="form-row">
          <button class="btn" onclick="generarEnlace()">Generar enlace</button>
          <button class="btn outline" onclick="copiarEnlace()">Copiar</button>
          <button class="btn outline" onclick="precalentarCanal()">Precalentar</button>
        </div>
        <input type="text" id="generatedUrl" readonly placeholder="Aquí aparecerá el enlace listo..." style="width:100%; margin-top:6px;">
      </div>

      <div class="card">
        <h2>URL Base actual</h2>
        <p class="mono" id="baseUrlText">--</p>
      </div>
    </section>

    <section class="tab" id="tab-logs">
      <div class="form-row" style="align-items:center;">
        <h2 style="margin:0; flex:1;">Registros del sistema</h2>
        <button class="btn outline" onclick="cargarLogs('ace')">ace.log</button>
        <button class="btn outline" onclick="cargarLogs('motor')">motor.log</button>
      </div>
      <div class="log-box" id="logBox">Pulsa un botón para ver los logs...</div>
    </section>
  </main>
</div>

<div id="toast"></div>

<script>
let activeBase = location.origin;

function toggleSidebar(force) {
  const s = document.getElementById("sidebar");
  const o = document.getElementById("overlay");
  const open = typeof force === "boolean" ? force : !s.classList.contains("open");
  s.classList.toggle("open", open);
  o.classList.toggle("open", open);
}

function openTab(id, btn) {
  document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
  document.querySelectorAll(".nav-btn").forEach(b => b.classList.remove("active"));
  document.getElementById("tab-" + id).classList.add("active");
  if (btn) btn.classList.add("active");
  document.getElementById("pageTitle").textContent = btn ? btn.textContent : id;
  toggleSidebar(false);
  if (id === "logs") cargarLogs("ace");
}

function showToast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.style.display = "block";
  setTimeout(() => { t.style.display = "none"; }, 3500);
}

function fmtMB(bytes) {
  return ((bytes || 0) / (1024 * 1024)).toFixed(2) + " MB";
}

function fmtUptime(sec) {
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  return (d > 0 ? d + "d " : "") + h + "h " + m + "m";
}

async function actualizar() {
  try {
    const res = await fetch("/api/stats", { cache: "no-store" });
    if (!res.ok) return;
    const d = await res.json();
    activeBase = d.baseUrl || location.origin;

    const pill = document.getElementById("motorPill");
    const dot = document.getElementById("sideDot");
    pill.textContent = d.motorOk ? "Motor OK" : "Motor caído";
    pill.className = "status-pill" + (d.motorOk ? " ok" : "");
    dot.className = "dot" + (d.motorOk ? " ok" : "");

    document.getElementById("cpuVal").textContent = d.cpuPercent.toFixed(1) + "%";
    document.getElementById("cpuSub").textContent = d.cpuCores + " núcleos";
    document.getElementById("cpuBar").style.width = Math.min(100, d.cpuPercent) + "%";

    document.getElementById("ramVal").textContent = d.ramPercent.toFixed(1) + "%";
    document.getElementById("ramSub").textContent = d.ramUsedGB.toFixed(2) + " / " + d.ramTotalGB.toFixed(2) + " GB";
    document.getElementById("ramBar").style.width = Math.min(100, d.ramPercent) + "%";

    document.getElementById("rxVal").textContent = d.netRxMbps.toFixed(2) + " Mbps";
    document.getElementById("txVal").textContent = d.netTxMbps.toFixed(2) + " Mbps";
    document.getElementById("ifaceSub").textContent = "Red: " + (d.netIface || "auto");
    document.getElementById("uptimeSub").textContent = "Uptime: " + fmtUptime(d.uptime || 0);

    document.getElementById("quickDns").textContent = (d.dnsServers || ["1.1.1.1", "1.0.0.1"]).join(" / ");
    document.getElementById("quickClients").textContent = d.sessions.length;
    document.getElementById("quickCache").textContent = d.cacheEntries || 0;
    document.getElementById("quickMode").textContent = d.defaultQuality || "baja";
    document.getElementById("baseUrlText").textContent = activeBase + "/ace/manifest.m3u8?id=<HASH>";

    const tbody = document.getElementById("sessionsBody");
    if (!d.sessions.length) {
      tbody.innerHTML = '<tr><td colspan="5" class="empty">No hay clientes conectados</td></tr>';
    } else {
      tbody.innerHTML = d.sessions.map(s => `
        <tr>
          <td class="mono">${s.ip || "-"}</td>
          <td class="mono">${s.key}</td>
          <td>${s.quality || "baja"}</td>
          <td>${s.idleSec.toFixed(1)}s</td>
          <td>${fmtMB(s.bytes)}</td>
        </tr>
      `).join("");
    }
  } catch {
    document.getElementById("motorPill").textContent = "Sin conexión";
    document.getElementById("motorPill").className = "status-pill";
    document.getElementById("sideDot").className = "dot";
  }
}

function generarEnlace() {
  const id = document.getElementById("aceIdInput").value.trim().replace(/^acestream:\/\//i, "");
  const q = document.getElementById("qualitySelect").value;
  if (!id) return showToast("Introduce un ID de AceStream");
  const url = `${activeBase}/ace/manifest.m3u8?id=${encodeURIComponent(id)}&q=${encodeURIComponent(q)}`;
  document.getElementById("generatedUrl").value = url;
  showToast("Enlace generado (" + q + ")");
}

async function copiarEnlace() {
  const val = document.getElementById("generatedUrl").value;
  if (!val) return showToast("Primero genera un enlace");
  try {
    await navigator.clipboard.writeText(val);
    showToast("Enlace copiado");
  } catch {
    showToast("No se pudo copiar");
  }
}

async function precalentarCanal() {
  const id = document.getElementById("aceIdInput").value.trim().replace(/^acestream:\/\//i, "");
  const q = document.getElementById("qualitySelect").value;
  if (!id) return showToast("Introduce un ID para precalentar");
  showToast("Precalentando canal...");
  try {
    const res = await fetch(`/api/warmup?id=${encodeURIComponent(id)}&q=${encodeURIComponent(q)}`);
    const data = await res.json();
    showToast(data.ok ? "Canal listo en caché" : "El motor no respondió aún");
  } catch {
    showToast("Error al precalentar");
  }
}

async function cargarLogs(tipo) {
  const box = document.getElementById("logBox");
  box.textContent = "Cargando " + tipo + ".log...";
  try {
    const res = await fetch(`/api/logs?type=${encodeURIComponent(tipo)}`, { cache: "no-store" });
    box.textContent = await res.text();
    box.scrollTop = box.scrollHeight;
  } catch {
    box.textContent = "No se pudieron cargar los logs.";
  }
}

async function reiniciarMotor() {
  if (!confirm("¿Reiniciar el motor AceStream?")) return;
  try {
    const res = await fetch("/api/restart-motor", { method: "POST" });
    const data = await res.json();
    showToast(data.message || "Reinicio solicitado");
  } catch {
    showToast("Error al reiniciar motor");
  }
}

async function reiniciarPC() {
  if (!confirm("¿Seguro que quieres reiniciar el PC ahora?")) return;
  try {
    const res = await fetch("/api/reboot", { method: "POST" });
    const data = await res.json();
    showToast(data.message || "Orden de reinicio enviada");
  } catch {
    showToast("Error enviando orden de reinicio");
  }
}

actualizar();
setInterval(actualizar, 2000);
</script>
</body>
</html>
"""

# =====================================================================
# SERVIDOR NODE.JS EMBEBIDO (1 canal/IP al instante + motor compartido)
# =====================================================================
SERVER_JS_CONTENT = r"""'use strict';

const http = require('http');
const fs = require('fs');
const path = require('path');
const os = require('os');
const dns = require('dns');
const crypto = require('crypto');
const { execFile } = require('child_process');

const DNS_SERVERS = ['1.1.1.1', '1.0.0.1'];
try {
  dns.setServers(DNS_SERVERS);
} catch {}

const ROOT = __dirname;
const PANEL_HTML = path.join(ROOT, 'panel.html');
const LOGS_DIR = path.join(ROOT, 'logs');

const ENGINE_HOST = process.env.ACE_ENGINE_HOST || '127.0.0.1';
const ENGINE_PORT = parseInt(process.env.ACE_ENGINE_PORT || '6878', 10);
const ENGINE_ORIGIN = `http://${ENGINE_HOST}:${ENGINE_PORT}`;
const ENGINE_URL = process.env.ACE_ENGINE_URL || `${ENGINE_ORIGIN}/webui/api/service?method=get_version`;

const HTTP_BIND = process.env.ACE_HTTP_BIND || '0.0.0.0';
const HTTP_PORT = parseInt(process.env.ACE_HTTP_PORT || '8080', 10);
const ACTIVE_BASE = process.env.ACE_BASE || `http://127.0.0.1:${HTTP_PORT}`;

const PROXY_TIMEOUT = parseInt(process.env.ACE_PROXY_TIMEOUT_MS || '60000', 10);
const PROXY_RETRIES = parseInt(process.env.ACE_PROXY_RETRIES || '3', 10);
const GRACE_MS = parseFloat(process.env.ACE_GRACE_SECONDS || '20') * 1000;
const DEFAULT_QUALITY = (process.env.ACE_DEFAULT_QUALITY || 'baja').toLowerCase();
const M3U8_CACHE_TTL = 1500;

const URI_RE = /URI="([^"]+)"/g;
const TRANSCODE_PARAM_RE = /(?:^|&)transcode_[^=&]*=[^&]*/g;

const engineAgent = new http.Agent({
  keepAlive: true,
  keepAliveMsecs: 15000,
  maxSockets: 128,
  maxFreeSockets: 32
});

// Clave: `${ip}|${canal}` -> sesión activa; al cambiar de canal en la misma IP se cierra todo lo anterior al instante
const ACTIVE_SESSIONS = new Map();
const M3U8_CACHE = new Map();

let prevCpu = readCpuTimes();
let cpuPercent = 0;
let prevNet = readNetBytes();
let netRxMbps = 0;
let netTxMbps = 0;
let netIface = prevNet.iface;
let motorOk = false;

function readCpuTimes() {
  const cpus = os.cpus();
  let idle = 0, total = 0;
  for (const c of cpus) {
    idle += c.times.idle;
    total += c.times.user + c.times.nice + c.times.sys + c.times.idle + c.times.irq;
  }
  return { idle, total };
}

function readNetBytes() {
  try {
    const raw = fs.readFileSync('/proc/net/dev', 'utf8');
    let rx = 0, tx = 0;
    const ifaces = [];
    for (const line of raw.split('\n').slice(2)) {
      const m = line.match(/^\s*([^:]+):\s*(.*)$/);
      if (!m) continue;
      const name = m[1].trim();
      if (name === 'lo') continue;
      const cols = m[2].trim().split(/\s+/).map(Number);
      if (cols.length >= 10) {
        rx += cols[0];
        tx += cols[8];
        ifaces.push(name);
      }
    }
    return { rx, tx, ts: Date.now(), iface: ifaces.join(', ') || 'lo' };
  } catch {
    return { rx: 0, tx: 0, ts: Date.now(), iface: 'n/a' };
  }
}

function checkMotor() {
  return new Promise((resolve) => {
    const req = http.get(ENGINE_URL, { agent: engineAgent, timeout: 2500 }, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => { req.destroy(); resolve(false); });
  });
}

setInterval(async () => {
  const nowCpu = readCpuTimes();
  const dTotal = nowCpu.total - prevCpu.total;
  const dIdle = nowCpu.idle - prevCpu.idle;
  if (dTotal > 0) cpuPercent = Math.max(0, Math.min(100, ((dTotal - dIdle) / dTotal) * 100));
  prevCpu = nowCpu;

  const nowNet = readNetBytes();
  const dt = (nowNet.ts - prevNet.ts) / 1000;
  if (dt > 0) {
    netRxMbps = Math.max(0, ((nowNet.rx - prevNet.rx) * 8) / (dt * 1e6));
    netTxMbps = Math.max(0, ((nowNet.tx - prevNet.tx) * 8) / (dt * 1e6));
    netIface = nowNet.iface;
  }
  prevNet = nowNet;

  motorOk = await checkMotor();
}, 2000);

setInterval(() => {
  const now = Date.now();
  for (const [k, v] of M3U8_CACHE.entries()) {
    if (now - v.ts > 10000) M3U8_CACHE.delete(k);
  }
  for (const [key, entry] of ACTIVE_SESSIONS.entries()) {
    const idle = now - entry.lastSeen;
    if (idle <= GRACE_MS) {
      if (entry.keepaliveUrl) {
        const kr = http.get(entry.keepaliveUrl, { agent: engineAgent, timeout: 2500 }, (res) => res.resume());
        kr.on('error', () => {});
        kr.on('timeout', () => kr.destroy());
      }
    } else {
      cerrarEntrada(entry);
      ACTIVE_SESSIONS.delete(key);
    }
  }
}, 2500);

function cerrarEntrada(entry) {
  if (!entry || !entry.streams) return;
  for (const st of entry.streams) {
    try {
      if (st.motorReq && !st.motorReq.destroyed) st.motorReq.destroy();
      if (st.motorRes && !st.motorRes.destroyed) st.motorRes.destroy();
      if (st.clientRes && !st.clientRes.writableEnded) st.clientRes.end();
    } catch {}
  }
  entry.streams.clear();
}

function getClientIp(req) {
  const xff = req.headers['x-forwarded-for'];
  if (xff) return String(xff).split(',')[0].trim();
  const addr = req.socket && req.socket.remoteAddress ? req.socket.remoteAddress : '';
  return addr.replace(/^::ffff:/, '');
}

function extraerCanal(pathname, query) {
  const params = new URLSearchParams(query);
  const canal = (params.get('id') || params.get('infohash') || '').toLowerCase();
  if (canal) return canal;
  const m = pathname.match(/\/(?:c|m)\/([^/]+)\//);
  return m ? m[1].toLowerCase() : pathname;
}

function imponerUnCanalPorIp(ip, canalNuevo, rutaNueva, keepaliveUrl, quality) {
  const targetIp = ip || 'unknown';
  const nuevaKey = `${targetIp}|${canalNuevo}`;

  // Cierra TODO lo anterior de esta IP que no sea el último canal abierto, al instante
  for (const [k, entry] of ACTIVE_SESSIONS.entries()) {
    if (entry.ip === targetIp && k !== nuevaKey) {
      cerrarEntrada(entry);
      ACTIVE_SESSIONS.delete(k);
    }
  }

  let entry = ACTIVE_SESSIONS.get(nuevaKey);
  const now = Date.now();
  if (!entry) {
    entry = {
      key: canalNuevo,
      ip: targetIp,
      ruta: rutaNueva,
      quality: quality || DEFAULT_QUALITY,
      lastSeen: now,
      keepaliveUrl: keepaliveUrl || null,
      bytes: 0,
      streams: new Set()
    };
    ACTIVE_SESSIONS.set(nuevaKey, entry);
  } else {
    entry.lastSeen = now;
    entry.ruta = rutaNueva;
    if (quality) entry.quality = quality;
    if (keepaliveUrl) entry.keepaliveUrl = keepaliveUrl;
  }
  return entry;
}

function limpiarTranscode(query) {
  if (!query) return '';
  return query.replace(TRANSCODE_PARAM_RE, '').replace(/&&+/g, '&').replace(/^&|&$/g, '');
}

// Motor compartido para todos los clientes del mismo canal (pid determinista por canal)
function ponerPidCompartido(pathname, query) {
  const params = new URLSearchParams(query);
  const canal = (params.get('id') || params.get('infohash') || '').toLowerCase();
  const pid = canal ? crypto.createHash('sha1').update(canal).digest('hex').slice(0, 16) : crypto.randomBytes(8).toString('hex');
  params.set('pid', pid);
  return params.toString();
}

function rutaProxy(rawUrl, origen) {
  try {
    const p = new URL(rawUrl, origen);
    const h = p.hostname;
    const port = p.port ? parseInt(p.port, 10) : (p.protocol === 'https:' ? 443 : 80);
    if (!['127.0.0.1', 'localhost', '0.0.0.0', ENGINE_HOST].includes(h) && port !== ENGINE_PORT) {
      return rawUrl;
    }
    return p.pathname + (p.search || '');
  } catch {
    return rawUrl;
  }
}

function filtrarCalidadMaster(texto, mode) {
  const target = mode || DEFAULT_QUALITY;
  if (target === 'auto' || !texto.includes('#EXT-X-STREAM-INF')) return texto;
  const lines = texto.split(/\r?\n/);
  const variants = [];
  const header = [];
  let inVariants = false;

  for (let i = 0; i < lines.length; i++) {
    const l = lines[i].trim();
    if (l.startsWith('#EXT-X-STREAM-INF')) {
      inVariants = true;
      const bwMatch = l.match(/BANDWIDTH=(\d+)/i);
      const bw = bwMatch ? parseInt(bwMatch[1], 10) : 0;
      const urlLine = (lines[i + 1] || '').trim();
      if (urlLine) {
        variants.push({ inf: l, url: urlLine, bw });
        i++;
      }
    } else if (!inVariants && l) {
      header.push(l);
    }
  }
  if (variants.length <= 1) return texto;
  variants.sort((a, b) => a.bw - b.bw);
  const chosen = target === 'baja' ? variants[0] : variants[variants.length - 1];
  return [...header, chosen.inf, chosen.url].join('\n') + '\n';
}

function reescribirHls(texto, origen, quality) {
  const reescrito = texto.split(/\r?\n/).map((line) => {
    const l = line.trim();
    if (l.startsWith('#')) {
      if (l.includes('URI="')) {
        return l.replace(URI_RE, (_, u) => `URI="${rutaProxy(u, origen)}"`);
      }
      return l;
    }
    return l ? rutaProxy(l, origen) : l;
  }).join('\n') + '\n';
  return filtrarCalidadMaster(reescrito, quality);
}

function sendCors(res, cacheControl = 'no-cache') {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Cache-Control', cacheControl);
}

function responder(res, status, body, contentType, headOnly, cacheControl = 'no-cache') {
  const buf = Buffer.isBuffer(body) ? body : Buffer.from(body, 'utf8');
  sendCors(res, cacheControl);
  res.writeHead(status, {
    'Content-Type': contentType,
    'Content-Length': buf.length
  });
  if (headOnly) res.end();
  else res.end(buf);
}

function abrirMotor(ruta, headers, esLista, tracker, intento = 1) {
  const retries = esLista ? 2 : PROXY_RETRIES;
  const timeout = esLista ? 15000 : PROXY_TIMEOUT;

  return new Promise((resolve, reject) => {
    const req = http.request({
      hostname: ENGINE_HOST,
      port: ENGINE_PORT,
      path: ruta,
      method: 'GET',
      headers,
      agent: engineAgent,
      timeout
    }, (motorRes) => {
      if (tracker) tracker.motorRes = motorRes;
      if ([502, 503, 504].includes(motorRes.statusCode) && intento < retries) {
        motorRes.resume();
        setTimeout(() => abrirMotor(ruta, headers, esLista, tracker, intento + 1).then(resolve, reject), 300 * intento);
        return;
      }
      resolve(motorRes);
    });

    if (tracker) tracker.motorReq = req;
    req.on('timeout', () => req.destroy(new Error('Timeout')));
    req.on('error', (err) => {
      if (intento < retries) {
        setTimeout(() => abrirMotor(ruta, headers, esLista, tracker, intento + 1).then(resolve, reject), 300 * intento);
      } else {
        reject(err);
      }
    });
    req.end();
  });
}

async function handleProxy(req, res, ruta, sessionEntry, quality, headOnly) {
  const pathname = ruta.split('?')[0];
  const esLista = pathname.endsWith('.m3u8');

  if (esLista) {
    const cacheKey = `${ruta}|${quality}`;
    const cached = M3U8_CACHE.get(cacheKey);
    if (cached && (Date.now() - cached.ts) < M3U8_CACHE_TTL) {
      sessionEntry.bytes += Buffer.byteLength(cached.body, 'utf8');
      responder(res, 200, cached.body, 'application/vnd.apple.mpegurl', headOnly, 'public, max-age=1');
      return;
    }
  }

  const fwdHeaders = { 'Connection': 'keep-alive' };
  if (!esLista) {
    if (req.headers.range) fwdHeaders['Range'] = req.headers.range;
    if (req.headers['user-agent']) fwdHeaders['User-Agent'] = req.headers['user-agent'];
  }

  const tracker = { motorReq: null, motorRes: null, clientRes: res };
  sessionEntry.streams.add(tracker);

  let motorRes;
  try {
    motorRes = await abrirMotor(ruta, fwdHeaders, esLista, tracker);
  } catch {
    sessionEntry.streams.delete(tracker);
    if (!res.headersSent) responder(res, 503, 'El motor AceStream no responde\n', 'text/plain', headOnly);
    return;
  }

  const contentType = motorRes.headers['content-type'] || 'application/octet-stream';
  if (esLista || contentType.toLowerCase().includes('mpegurl')) {
    const chunks = [];
    motorRes.on('data', (c) => chunks.push(c));
    motorRes.on('end', () => {
      sessionEntry.streams.delete(tracker);
      if (res.writableEnded) return;
      const texto = Buffer.concat(chunks).toString('utf8');
      const reescrito = reescribirHls(texto, ENGINE_ORIGIN + ruta, quality);
      if ((motorRes.statusCode || 200) === 200) {
        M3U8_CACHE.set(`${ruta}|${quality}`, { body: reescrito, ts: Date.now() });
      }
      sessionEntry.bytes += Buffer.byteLength(reescrito, 'utf8');
      responder(res, motorRes.statusCode || 200, reescrito, 'application/vnd.apple.mpegurl', headOnly, 'public, max-age=1');
    });
    motorRes.on('error', () => {
      sessionEntry.streams.delete(tracker);
      if (!res.headersSent) responder(res, 502, 'Error leyendo lista\n', 'text/plain', headOnly);
    });
    return;
  }

  sendCors(res, 'no-store');
  const outHeaders = { 'Content-Type': contentType, 'Connection': 'keep-alive' };
  for (const h of ['content-length', 'content-range', 'accept-ranges']) {
    if (motorRes.headers[h]) outHeaders[h] = motorRes.headers[h];
  }
  res.writeHead(motorRes.statusCode || 200, outHeaders);
  if (headOnly) {
    sessionEntry.streams.delete(tracker);
    motorRes.destroy();
    res.end();
    return;
  }

  motorRes.on('data', (chunk) => {
    sessionEntry.bytes += chunk.length;
    sessionEntry.lastSeen = Date.now();
  });
  const cleanup = () => {
    sessionEntry.streams.delete(tracker);
    try { motorRes.destroy(); } catch {}
  };
  req.on('close', cleanup);
  res.on('close', cleanup);
  motorRes.pipe(res);
}

const server = http.createServer(async (req, res) => {
  const headOnly = req.method === 'HEAD';
  if (req.method === 'OPTIONS') {
    sendCors(res);
    res.writeHead(204, {
      'Access-Control-Allow-Methods': 'GET, HEAD, POST, OPTIONS',
      'Access-Control-Allow-Headers': 'Range, Content-Type',
      'Content-Length': '0'
    });
    res.end();
    return;
  }

  let parsed;
  try {
    parsed = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  } catch {
    responder(res, 400, 'URL invalida\n', 'text/plain', headOnly);
    return;
  }
  const pathname = parsed.pathname;

  if (pathname === '/' || pathname === '/index.html' || pathname === '/panel.html') {
    try {
      const html = fs.readFileSync(PANEL_HTML);
      responder(res, 200, html, 'text/html; charset=utf-8', headOnly);
    } catch {
      responder(res, 500, 'No se pudo cargar panel.html\n', 'text/plain', headOnly);
    }
    return;
  }

  if (pathname === '/health') {
    const ok = await checkMotor();
    responder(res, ok ? 200 : 503, ok ? 'ok\n' : 'motor_down\n', 'text/plain', headOnly);
    return;
  }

  if (pathname === '/api/stats') {
    const totalMem = os.totalmem();
    const freeMem = os.freemem();
    const usedMem = totalMem - freeMem;
    const now = Date.now();
    const sessions = Array.from(ACTIVE_SESSIONS.values()).map((s) => ({
      key: s.key,
      ip: s.ip,
      ruta: s.ruta,
      quality: s.quality,
      idleSec: (now - s.lastSeen) / 1000,
      bytes: s.bytes
    }));
    const payload = {
      motorOk,
      uptime: os.uptime(),
      cpuPercent,
      cpuCores: os.cpus().length,
      ramUsedGB: usedMem / (1024 ** 3),
      ramTotalGB: totalMem / (1024 ** 3),
      ramPercent: (usedMem / totalMem) * 100,
      netRxMbps,
      netTxMbps,
      netIface,
      dnsServers: DNS_SERVERS,
      defaultQuality: DEFAULT_QUALITY,
      baseUrl: ACTIVE_BASE,
      cacheEntries: M3U8_CACHE.size,
      sessions
    };
    responder(res, 200, JSON.stringify(payload), 'application/json', headOnly);
    return;
  }

  if (pathname === '/api/logs') {
    const tipo = parsed.searchParams.get('type') === 'motor' ? 'motor.log' : 'ace.log';
    try {
      const data = fs.readFileSync(path.join(LOGS_DIR, tipo), 'utf8');
      const tail = data.split('\n').slice(-120).join('\n');
      responder(res, 200, tail || '(vacío)', 'text/plain; charset=utf-8', headOnly);
    } catch {
      responder(res, 200, 'No existe el log todavía.', 'text/plain; charset=utf-8', headOnly);
    }
    return;
  }

  if (pathname === '/api/warmup') {
    const id = (parsed.searchParams.get('id') || '').trim();
    const q = (parsed.searchParams.get('q') || DEFAULT_QUALITY).toLowerCase();
    if (!id) return responder(res, 400, JSON.stringify({ ok: false }), 'application/json', false);
    const query = ponerPidCompartido('/ace/manifest.m3u8', `id=${encodeURIComponent(id)}`);
    const ruta = `/ace/manifest.m3u8?${query}`;
    try {
      const motorRes = await abrirMotor(ruta, {}, true, null);
      const chunks = [];
      motorRes.on('data', (c) => chunks.push(c));
      motorRes.on('end', () => {
        const texto = Buffer.concat(chunks).toString('utf8');
        const reescrito = reescribirHls(texto, ENGINE_ORIGIN + ruta, q);
        M3U8_CACHE.set(`${ruta}|${q}`, { body: reescrito, ts: Date.now() });
        responder(res, 200, JSON.stringify({ ok: true }), 'application/json', false);
      });
    } catch {
      responder(res, 200, JSON.stringify({ ok: false }), 'application/json', false);
    }
    return;
  }

  if (pathname === '/api/restart-motor' && req.method === 'POST') {
    responder(res, 200, JSON.stringify({ ok: true, message: 'Reiniciando motor AceStream...' }), 'application/json', false);
    execFile('pkill', ['-f', 'acestream'], () => {});
    return;
  }

  if (pathname === '/api/reboot' && req.method === 'POST') {
    responder(res, 200, JSON.stringify({ ok: true, message: 'Reiniciando PC...' }), 'application/json', false);
    setTimeout(() => {
      execFile('sudo', ['reboot'], (err) => {
        if (err) {
          execFile('systemctl', ['reboot'], (err2) => {
            if (err2) execFile('reboot', () => {});
          });
        }
      });
    }, 800);
    return;
  }

  if (
    (pathname.startsWith('/ace/') ||
      pathname.startsWith('/content/') ||
      pathname.startsWith('/hls/c/') ||
      pathname.startsWith('/hls/m/')) &&
    !pathname.includes('..')
  ) {
    const quality = (parsed.searchParams.get('q') || DEFAULT_QUALITY).toLowerCase();
    parsed.searchParams.delete('q');
    let query = limpiarTranscode(parsed.searchParams.toString());
    if (pathname === '/ace/manifest.m3u8' || pathname === '/ace/getstream') {
      query = ponerPidCompartido(pathname, query);
    }
    const ruta = pathname + (query ? `?${query}` : '');
    const canal = extraerCanal(pathname, query);
    const keepalive = pathname === '/ace/manifest.m3u8' ? ENGINE_ORIGIN + ruta : null;
    const entry = imponerUnCanalPorIp(getClientIp(req), canal, ruta, keepalive, quality);
    await handleProxy(req, res, ruta, entry, quality, headOnly);
    return;
  }

  responder(res, 404, 'No encontrado\n', 'text/plain', headOnly);
});

server.listen(HTTP_PORT, HTTP_BIND, () => {
  console.log(`[NODE] Proxy (1 canal/IP, motor compartido, calidad: ${DEFAULT_QUALITY}, DNS: ${DNS_SERVERS.join(',')}) en http://${HTTP_BIND}:${HTTP_PORT}`);
});
"""


def log(nivel: str, msg: str) -> None:
    linea = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] [{nivel}] {msg}"
    print(linea, flush=True)
    try:
        os.makedirs(LOGS, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(linea + "\n")
    except OSError:
        pass


def asegurar_archivos_node() -> None:
    """Si borras server.js o panel.html, los regenera automáticamente."""
    if not os.path.isfile(PANEL_HTML) or os.path.getsize(PANEL_HTML) == 0:
        with open(PANEL_HTML, "w", encoding="utf-8") as f:
            f.write(PANEL_HTML_CONTENT)
        log("OK", f"Generado {PANEL_HTML}")
    if not os.path.isfile(SERVER_JS) or os.path.getsize(SERVER_JS) == 0:
        with open(SERVER_JS, "w", encoding="utf-8") as f:
            f.write(SERVER_JS_CONTENT)
        log("OK", f"Generado {SERVER_JS}")


def asegurar_cloudflare_warp() -> None:
    """Usa WARP si ya está instalado, o verifica conectividad DNS 1.1.1.1 sin descargar nada."""
    warp = shutil.which("warp-cli")
    if warp:
        try:
            subprocess.run([warp, "connect"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)
            log("OK", "Cloudflare WARP conectado (warp-cli)")
            return
        except Exception:
            pass
    try:
        with socket.create_connection(("1.1.1.1", 53), timeout=2):
            log("OK", "DNS Cloudflare 1.1.1.1 accesible (activo en server.js sin descargas)")
    except OSError:
        log("WARN", "1.1.1.1:53 no responde directo; server.js lo reintentará")


def handle_sig(_signum, _frame):
    global STOP
    STOP = True


def lock_path() -> str:
    uid = os.geteuid() if hasattr(os, "geteuid") else 0
    return f"/tmp/ace_single_{uid}.lock"


def pid_existe(pid: int) -> bool:
    if pid <= 0 or pid == os.getpid():
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def cmdline_de_pid(pid: int) -> str:
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            partes = [p.decode("utf-8", errors="replace") for p in f.read().split(b"\0") if p]
        return " ".join(partes)
    except OSError:
        return ""


def es_script_ace(pid: int) -> bool:
    cmd = cmdline_de_pid(pid)
    if not cmd:
        return False
    script_name = os.path.basename(os.path.abspath(__file__))
    return (
        ((script_name in cmd or "aces.py" in cmd) and "python" in cmd.lower())
        or ("server.js" in cmd and "node" in cmd.lower())
    )


def pids_en_puerto(port: int) -> list[int]:
    pids: set[int] = set()
    ss = shutil.which("ss")
    if ss:
        try:
            out = subprocess.check_output([ss, "-tlnp", f"sport = :{port}"], stderr=subprocess.DEVNULL, text=True)
            for m in re.finditer(r"pid=(\d+)", out):
                pid = int(m.group(1))
                if pid != os.getpid():
                    pids.add(pid)
        except Exception:
            pass
    if pids:
        return sorted(pids)
    fuser = shutil.which("fuser")
    if fuser:
        try:
            out = subprocess.check_output([fuser, f"{port}/tcp"], stderr=subprocess.DEVNULL, text=True)
            for tok in out.split():
                if tok.isdigit():
                    pid = int(tok)
                    if pid != os.getpid():
                        pids.add(pid)
        except Exception:
            pass
    return sorted(pids)


def puerto_libre(bind: str, port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((bind, port))
            return True
    except OSError:
        return False


def matar_pid_limpio(pid: int) -> bool:
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(30):
            if not pid_existe(pid):
                return True
            time.sleep(0.1)
        os.kill(pid, signal.SIGKILL)
        time.sleep(0.3)
        return not pid_existe(pid)
    except OSError:
        return not pid_existe(pid)


def liberar_puerto_si_procede(bind: str, port: int, kill_conflict: bool) -> bool:
    if puerto_libre(bind, port):
        return True
    for pid in pids_en_puerto(port):
        cmd = cmdline_de_pid(pid)
        if es_script_ace(pid) or kill_conflict:
            log("WARN", f"Liberando puerto {port} ocupado por PID {pid} ({cmd or 'proceso'})")
            matar_pid_limpio(pid)
    for _ in range(15):
        if puerto_libre(bind, port):
            return True
        time.sleep(0.2)
    return False


def ip_local() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
            sk.connect(("10.255.255.255", 1))
            return sk.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def check_motor() -> bool:
    try:
        with urllib.request.urlopen(ENGINE_URL, timeout=2.5) as r:
            return r.status == 200
    except Exception:
        return False


def preparar_conf_acestream() -> None:
    home = os.path.expanduser("~")
    ace_dir = os.path.join(home, "snap", "acestreamplayer", "18", ".ACEStream")
    bak_conf = os.path.join(home, "snap", "acestreamplayer", "18", ".ACEStream.bak", "acestream.conf")
    dst_conf = os.path.join(ace_dir, "acestream.conf")
    os.makedirs(ace_dir, exist_ok=True)
    if os.path.isfile(bak_conf):
        shutil.copy2(bak_conf, dst_conf)
        log("OK", f"Conf restaurada en {dst_conf}")
    else:
        log("WARN", f"No existe {bak_conf}; se continua con {ace_dir}")


def arrancar_motor() -> None:
    if check_motor():
        log("OK", f"Motor AceStream activo en {ENGINE_ORIGIN}")
        return
    try:
        with socket.create_connection((ENGINE_HOST, ENGINE_PORT), timeout=1):
            log("WARN", f"El puerto {ENGINE_PORT} esta ocupado pero no responde como AceStream")
            return
    except OSError:
        pass
    preparar_conf_acestream()
    if os.path.isdir("/snap/acestreamplayer"):
        cmd = ["snap", "run", "acestreamplayer.engine", "--client-console", "--bind-all", "--port", str(ENGINE_PORT)]
    elif shutil.which("acestreamplayer.engine"):
        cmd = ["acestreamplayer.engine", "--client-console", "--bind-all", "--port", str(ENGINE_PORT)]
    elif shutil.which("acestreamengine"):
        cmd = ["acestreamengine", "--client-console", "--bind-all", "--port", str(ENGINE_PORT)]
    else:
        log("WARN", "No encuentro el motor AceStream; arrancalo a mano")
        return
    os.makedirs(LOGS, exist_ok=True)
    with open(MOTOR_LOG_FILE, "a", encoding="utf-8") as salida:
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=salida,
            stderr=salida,
            start_new_session=True,
            close_fds=True,
        )
    log("INFO", "Arrancando motor AceStream (puede tardar 1 minuto)")
    for _ in range(90):
        if check_motor():
            log("OK", "Motor AceStream listo")
            return
        if STOP:
            return
        time.sleep(1)
    log("WARN", "El motor no responde, revisa logs/motor.log")


def asegurar_tailscale(base_override: str, port: int) -> str:
    global ACTIVE_BASE
    env_base = (base_override or os.environ.get("ACE_BASE", "")).strip().rstrip("/")
    if env_base:
        ACTIVE_BASE = env_base
        return env_base
    dns = ""
    try:
        out = subprocess.check_output(["tailscale", "status", "--json"], stderr=subprocess.DEVNULL, timeout=10)
        data = json.loads(out.decode("utf-8", errors="replace"))
        self_node = data.get("Self", {})
        dns = (self_node.get("DNSName") or self_node.get("DnsName") or "").rstrip(".")
    except Exception:
        pass
    base = f"https://{dns}" if dns else DEFAULT_BASE
    ACTIVE_BASE = base
    try:
        f_out = subprocess.check_output(["tailscale", "funnel", "status"], stderr=subprocess.DEVNULL, timeout=8).decode(
            "utf-8", errors="replace"
        )
        if f":{port}" not in f_out:
            subprocess.run(
                ["tailscale", "funnel", "--bg", str(port)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
    except Exception:
        pass
    return base


def daemonizar_si_hace_falta(args) -> None:
    if args.foreground or os.environ.get("ACE_BG_CHILD") == "1":
        return
    if os.path.isfile(PID_FILE):
        try:
            old_pid = int(open(PID_FILE, encoding="utf-8").read().strip())
            if pid_existe(old_pid) and es_script_ace(old_pid):
                matar_pid_limpio(old_pid)
        except Exception:
            pass
    if not liberar_puerto_si_procede(args.bind, args.port, args.kill_conflict):
        log("ERR", f"No se pudo arrancar: puerto {args.port} ocupado")
        sys.exit(1)
    os.makedirs(LOGS, exist_ok=True)
    env = os.environ.copy()
    env["ACE_BG_CHILD"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    cmd = [sys.executable, os.path.abspath(__file__), "--foreground", "--bind", args.bind, "--port", str(args.port)]
    if args.base:
        cmd.extend(["--base", args.base])
    if args.kill_conflict:
        cmd.append("--kill-conflict")
    with open(LOG_FILE, "a", encoding="utf-8") as log_fd:
        proc = subprocess.Popen(
            cmd,
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=log_fd,
            start_new_session=True,
            close_fds=True,
        )
    with open(PID_FILE, "w", encoding="utf-8") as f:
        f.write(str(proc.pid))
    log("OK", f"acexy.py iniciado en segundo plano (PID {proc.pid}, puerto {args.port})")
    sys.exit(0)


def main() -> None:
    global LOCK_HANDLE, NODE_PROC
    ap = argparse.ArgumentParser(description="Proxy AceStream con Node.js, DNS 1.1.1.1 y calidad baja por defecto")
    ap.add_argument("--foreground", action="store_true", help="no pasar a segundo plano")
    ap.add_argument("--bind", default=HTTP_BIND, help="IP de escucha")
    ap.add_argument("--port", type=int, default=HTTP_PORT, help="puerto HTTP")
    ap.add_argument("--base", default="", help="URL publica de los enlaces")
    ap.add_argument("--kill-conflict", action="store_true", help="cerrar proceso externo que ocupe el puerto")
    args = ap.parse_args()

    daemonizar_si_hace_falta(args)

    LOCK_HANDLE = open(lock_path(), "w", encoding="utf-8")
    try:
        fcntl.flock(LOCK_HANDLE, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("OK", "acexy.py ya está en ejecución")
        return

    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)

    node_bin = shutil.which("node")
    if not node_bin:
        log("ERR", "No se encuentra Node.js ('node'). Instálalo primero.")
        sys.exit(1)

    if not liberar_puerto_si_procede(args.bind, args.port, args.kill_conflict):
        sys.exit(1)

    asegurar_cloudflare_warp()
    asegurar_archivos_node()
    base = asegurar_tailscale(args.base, args.port)
    arrancar_motor()

    node_env = os.environ.copy()
    node_env["ACE_HTTP_BIND"] = args.bind
    node_env["ACE_HTTP_PORT"] = str(args.port)
    node_env["ACE_ENGINE_HOST"] = ENGINE_HOST
    node_env["ACE_ENGINE_PORT"] = str(ENGINE_PORT)
    node_env["ACE_ENGINE_URL"] = ENGINE_URL
    node_env["ACE_BASE"] = base
    node_env["ACE_PROXY_TIMEOUT_MS"] = str(PROXY_TIMEOUT)
    node_env["ACE_PROXY_RETRIES"] = str(PROXY_RETRIES)
    node_env["ACE_GRACE_SECONDS"] = str(GRACE_SECONDS)
    node_env["ACE_DEFAULT_QUALITY"] = DEFAULT_QUALITY

    NODE_PROC = subprocess.Popen([node_bin, SERVER_JS], cwd=ROOT, env=node_env)

    ip = ip_local()
    log("OK", f"Panel:     http://{ip}:{args.port}/  |  {base}/")
    log("OK", f"Canal:     {base}/ace/manifest.m3u8?id=<HASH>  (calidad por defecto: {DEFAULT_QUALITY})")
    log("OK", f"Health:    http://{ip}:{args.port}/health")

    while not STOP:
        asegurar_archivos_node()
        if not check_motor():
            arrancar_motor()
        if NODE_PROC.poll() is not None:
            log("WARN", "server.js se cerró, reiniciando...")
            NODE_PROC = subprocess.Popen([node_bin, SERVER_JS], cwd=ROOT, env=node_env)
        time.sleep(2)

    if NODE_PROC and NODE_PROC.poll() is None:
        NODE_PROC.terminate()
        try:
            NODE_PROC.wait(timeout=5)
        except subprocess.TimeoutExpired:
            NODE_PROC.kill()
    try:
        LOCK_HANDLE.close()
    except OSError:
        pass


if __name__ == "__main__":
    main()
