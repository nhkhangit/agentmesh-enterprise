"""Self-contained interactive Enterprise Console UI (zero external CDN dependencies)."""

from __future__ import annotations

CONSOLE_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AgentMesh Enterprise — A2A v1.0 · MCP · Voice AI Console</title>
  <style>
    :root {
      --bg: #0b111b;
      --surface: #111827;
      --surface2: #0f172a;
      --border: #263244;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --amber: #f59e0b;
      --green: #22c55e;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 14px;
      line-height: 1.5;
      padding: 20px 28px;
    }
    .header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid var(--border);
      padding-bottom: 14px;
      margin-bottom: 18px;
    }
    .brand h1 { font-size: 20px; font-weight: 800; letter-spacing: 0.4px; }
    .brand p { color: var(--muted); font-size: 12.5px; }
    .pill-row { display: flex; gap: 8px; flex-wrap: wrap; }
    .pill {
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 11.5px;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--accent);
    }
    .pill.live { color: var(--green); border-color: rgba(34,197,94,0.4); }
    .grid {
      display: grid;
      grid-template-columns: 1.35fr 1fr;
      gap: 18px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .card h2 {
      font-size: 14.5px;
      font-weight: 700;
      color: var(--accent);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .presets { display: flex; flex-wrap: wrap; gap: 8px; }
    button {
      cursor: pointer;
      border: 1px solid var(--border);
      background: var(--surface2);
      color: var(--text);
      border-radius: 6px;
      padding: 6px 11px;
      font-size: 12px;
      font-weight: 600;
    }
    button:hover { border-color: var(--accent); }
    button.primary {
      background: #0284c7;
      border-color: #0284c7;
      color: #ffffff;
    }
    button.warn {
      background: #b45309;
      border-color: #d97706;
      color: #ffffff;
    }
    textarea, input {
      width: 100%;
      background: var(--bg);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 9px 11px;
      font-family: inherit;
      font-size: 13px;
    }
    .output {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 11px;
      font-size: 12.5px;
      white-space: pre-wrap;
      min-height: 110px;
      max-height: 240px;
      overflow-y: auto;
    }
    .kpis {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 10px;
    }
    .kpi {
      background: var(--surface2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 12px;
    }
    .kpi-label { color: var(--muted); font-size: 11px; text-transform: uppercase; }
    .kpi-val { font-size: 18px; font-weight: 800; margin-top: 2px; color: var(--text); }
    .hop {
      border-left: 3px solid var(--amber);
      padding: 6px 10px;
      background: var(--surface2);
      border-radius: 4px;
      font-size: 12px;
      margin-bottom: 6px;
    }
    .audit-row {
      display: flex;
      justify-content: space-between;
      border-bottom: 1px solid var(--border);
      padding: 5px 0;
      font-size: 11.5px;
      font-family: ui-monospace, monospace;
    }
  </style>
</head>
<body>
  <header class="header">
    <div class="brand">
      <h1>AgentMesh Enterprise — Integration Fabric Console</h1>
      <p>A2A v1.0 Multi-Agent Orchestrator · MCP 2025-03-26 · Full-Duplex Voice AI · Governance</p>
    </div>
    <div class="pill-row">
      <span class="pill live">● Fabric Online</span>
      <span class="pill">A2A v1.0</span>
      <span class="pill">MCP JSON-RPC</span>
      <span class="pill">Voice Barge-In</span>
    </div>
  </header>

  <section class="kpis" style="margin-bottom:18px;">
    <div class="kpi"><div class="kpi-label">Business Value</div><div class="kpi-val" id="kpi-val">$0.00</div></div>
    <div class="kpi"><div class="kpi-label">LLM Spend</div><div class="kpi-val" id="kpi-cost">$0.0000</div></div>
    <div class="kpi"><div class="kpi-label">Hours Saved</div><div class="kpi-val" id="kpi-hrs">0.0 h</div></div>
    <div class="kpi"><div class="kpi-label">Net ROI</div><div class="kpi-val" id="kpi-roi" style="color:var(--green);">0%</div></div>
  </section>

  <div class="grid">
    <div class="card">
      <h2>
        <span>1. A2A v1.0 Multi-Agent Orchestrator</span>
        <span style="font-size:11px;color:var(--muted);">POST /a2a/jsonrpc (message/send)</span>
      </h2>
      <div class="presets">
        <button onclick="setPrompt('Check order ORD-1001 status, research SLA policy, and recommend an Enterprise plan upgrade.')">Multi-Agent Fan-Out</button>
        <button onclick="setPrompt('Check order ORD-1001 and open a support ticket if delayed.')">Customer Care</button>
        <button onclick="setPrompt('Research our A2A + MCP integration architecture and SLA.')">Deep Research</button>
        <button onclick="setPrompt('Qualify Nova Retail Group for Enterprise consulting upgrade.')">Sales Advisory</button>
      </div>
      <textarea id="a2a-prompt" rows="2">Check order ORD-1001 status, research SLA policy, and recommend an Enterprise plan upgrade.</textarea>
      <div style="display:flex;gap:8px;">
        <button class="primary" onclick="sendA2A()">Dispatch A2A Task</button>
        <button onclick="refreshPanels()">Refresh Telemetry</button>
      </div>
      <div class="output" id="a2a-output">Ready — click "Dispatch A2A Task" to run live A2A delegation + MCP tools.</div>
      <div id="trace-box"></div>
    </div>

    <div class="card">
      <h2>
        <span>2. Full-Duplex Voice AI &amp; Barge-In Simulator</span>
        <span style="font-size:11px;color:var(--muted);" id="voice-state">State: IDLE</span>
      </h2>
      <input id="voice-text" value="Hello, check order ORD-1001 and explain Enterprise upgrade SLA." />
      <div style="display:flex;gap:8px;">
        <button class="primary" onclick="runVoiceTurn(false)">Simulate Voice Turn</button>
        <button class="warn" onclick="runVoiceTurn(true)">Simulate Barge-In</button>
      </div>
      <div class="output" id="voice-output">Ready — simulates VAD -> STT -> A2A Supervisor -> Chunked TTS + Barge-In.</div>
      <h2 style="margin-top:4px;"><span>3. Governance Audit Ledger (SQLite)</span></h2>
      <div id="audit-box" style="max-height:150px;overflow-y:auto;"></div>
    </div>
  </div>

  <script>
    function escapeHtml(s) {
      return String(s)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
    }
    function renderMd(s) {
      return escapeHtml(s)
        .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
        .replace(/`([^`]+)`/g, '<code style="color:var(--accent);">$1</code>');
    }
    function setPrompt(txt) { document.getElementById('a2a-prompt').value = txt; }

    async function sendA2A() {
      const text = document.getElementById('a2a-prompt').value;
      const resp = await fetch('/a2a/jsonrpc', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          jsonrpc: '2.0',
          id: Date.now(),
          method: 'message/send',
          params: { message: { role: 'ROLE_USER', parts: [{ text }] } }
        })
      });
      const data = await resp.json();
      const res = data.result || {};
      const reply = (res.history && res.history[1] && res.history[1].parts[0].text) || JSON.stringify(data);
      document.getElementById('a2a-output').innerHTML = renderMd(reply);
      const trace = (res.metadata && res.metadata.delegationTrace) || [];
      document.getElementById('trace-box').innerHTML = trace.map(h =>
        `<div class="hop"><strong>${h.fromAgent} → ${h.toAgent}</strong> (${h.skillId}) · MCP: <code>${h.mcpToolsUsed.join(', ')}</code></div>`
      ).join('');
      await refreshPanels();
    }

    async function runVoiceTurn(bargeIn) {
      const transcript = document.getElementById('voice-text').value;
      const resp = await fetch('/api/v1/voice/turn', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          sessionId: 'console-voice-1',
          transcript,
          bargeInAfterChunks: bargeIn ? 1 : null
        })
      });
      const data = await resp.json();
      document.getElementById('voice-state').textContent = `State: ${data.state} (interrupted=${data.metrics.interrupted})`;
      document.getElementById('voice-output').innerHTML =
        `<strong>Transcript:</strong> ${escapeHtml(data.transcript)}<br/>` +
        `<span style="color:var(--muted);">Latency: STT ${data.metrics.sttLatencyMs}ms · A2A ${data.metrics.agentLatencyMs}ms · TTS Chunks ${data.metrics.audioChunksEmitted}</span><br/>` +
        renderMd(data.reply);
      await refreshPanels();
    }

    async function refreshPanels() {
      const roi = await (await fetch('/api/v1/roi/summary')).json();
      document.getElementById('kpi-val').textContent = '$' + Number(roi.total_value_usd || 0).toFixed(2);
      document.getElementById('kpi-cost').textContent = '$' + Number(roi.total_llm_cost_usd || 0).toFixed(4);
      document.getElementById('kpi-hrs').textContent = Number(roi.total_hours_saved || 0).toFixed(2) + ' h';
      const roiPct = Number(roi.net_roi_percent || 0);
      document.getElementById('kpi-roi').textContent = roiPct >= 10000
        ? (roiPct / 100).toFixed(0) + 'x'
        : roiPct.toFixed(0) + '%';

      const audit = await (await fetch('/api/v1/audit/recent')).json();
      document.getElementById('audit-box').innerHTML = (audit.events || []).slice(0, 5).map(e =>
        `<div class="audit-row"><span>${e.role} → ${e.target}</span><span>${e.outcome} (PII masked: ${e.pii_redactions})</span></div>`
      ).join('');
    }
    refreshPanels();
    if (window.location.search.includes('demo=1')) {
      sendA2A().then(() => runVoiceTurn(false));
    }
  </script>
</body>
</html>
"""
