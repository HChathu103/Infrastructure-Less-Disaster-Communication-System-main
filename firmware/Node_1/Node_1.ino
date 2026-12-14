#include <WiFi.h>
#include <WebServer.h>

// ================= NODE & UART CONFIG =================
#define MY_NODE_ID "NODE_01"   // Change to NODE_02, NODE_03, etc. on other boards
#define RX_PIN 19              // Connects to HC-12 TXD
#define TX_PIN 18              // Connects to HC-12 RXD

const char* AP_SSID = "Mesh_Node01";
const char* AP_PASS = "12345678";

WebServer server(80);

struct ChatMsg {
  unsigned long id;
  String from;
  String to;
  String type;
  String payload;
};

const int MAX_MSGS = 40;
ChatMsg msgLog[MAX_MSGS];
int msgCount = 0;
unsigned long nextMsgId = 1;

void addMessage(const String& from, const String& to, const String& type, const String& payload) {
  if (msgCount < MAX_MSGS) {
    msgLog[msgCount++] = {nextMsgId++, from, to, type, payload};
  } else {
    for (int i = 1; i < MAX_MSGS; i++) msgLog[i - 1] = msgLog[i];
    msgLog[MAX_MSGS - 1] = {nextMsgId++, from, to, type, payload};
  }
}

String jsonEscape(const String& s) {
  String out = "";
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (c == '\"') out += "\\\"";
    else if (c == '\\') out += "\\\\";
    else if (c == '\n') out += "\\n";
    else if (c == '\r') out += "";
    else out += c;
  }
  return out;
}

// ================= EMBEDDED WEB APP =================
const char INDEX_HTML[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>HC-12 Mesh Control Center</title>
<style>
  :root {
    --bg: #0b1120;
    --panel: #111827;
    --panel-2: #1e293b;
    --accent: #38bdf8;
    --accent-2: #22c55e;
    --warn: #f59e0b;
    --danger: #ef4444;
    --text: #f8fafc;
    --muted: #94a3b8;
    --border: #334155;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; font-family: system-ui, -apple-system, sans-serif; }
  body { background: var(--bg); color: var(--text); height: 100vh; display: flex; flex-direction: column; overflow: hidden; }

  header {
    background: var(--panel); padding: 12px 20px; border-bottom: 1px solid var(--border);
    display: flex; justify-content: space-between; align-items: center;
  }
  .brand { font-weight: 700; font-size: 1.05rem; display: flex; align-items: center; gap: 8px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--accent-2); box-shadow: 0 0 8px var(--accent-2); }
  .badge { background: var(--panel-2); border: 1px solid var(--border); padding: 4px 12px; border-radius: 999px; font-size: 0.8rem; color: var(--accent); }

  .layout { display: grid; grid-template-columns: 260px 1fr; flex: 1; overflow: hidden; }
  @media (max-width: 760px) {
    .layout { grid-template-columns: 1fr; grid-template-rows: 155px 1fr; }
  }

  /* Left Sidebar: 50-Node Scrollable List */
  .sidebar { background: var(--panel); border-right: 1px solid var(--border); display: flex; flex-direction: column; overflow: hidden; }
  .search-box { padding: 10px; border-bottom: 1px solid var(--border); }
  .search-box input {
    width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--border);
    background: var(--bg); color: var(--text); outline: none; font-size: 0.86rem;
  }
  .node-list { flex: 1; overflow-y: auto; padding: 6px; }
  .node-list::-webkit-scrollbar { width: 6px; }
  .node-list::-webkit-scrollbar-thumb { background: var(--border); border-radius: 4px; }
  .node-item {
    padding: 9px 12px; border-radius: 8px; cursor: pointer; display: flex;
    justify-content: space-between; align-items: center; margin-bottom: 4px; transition: 0.15s;
  }
  .node-item:hover { background: var(--panel-2); }
  .node-item.active { background: rgba(56, 189, 248, 0.16); border: 1px solid var(--accent); color: var(--accent); font-weight: 600; }
  .node-sub { font-size: 0.72rem; color: var(--muted); }
  .unread-pill {
    background: var(--accent-2); color: #052e16; font-weight: 700;
    font-size: 0.7rem; padding: 2px 7px; border-radius: 999px; margin-right: 6px;
  }

  /* Center Workspace */
  .center-stage {
    display: flex; flex-direction: column; align-items: center; justify-content: flex-start;
    padding: 18px; gap: 14px; overflow-y: auto;
    background: radial-gradient(circle at top, #132238 0%, var(--bg) 65%);
  }

  .card {
    width: 100%; max-width: 680px; background: var(--panel);
    border: 1px solid var(--border); border-radius: 14px; padding: 16px 18px;
    box-shadow: 0 10px 25px rgba(0,0,0,0.35);
  }

  .target-banner {
    display: flex; justify-content: space-between; align-items: center;
    padding-bottom: 12px; margin-bottom: 14px; border-bottom: 1px solid var(--border);
    font-size: 0.9rem;
  }

  /* Centered Preference Option Cards */
  .option-grid {
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 16px;
  }
  @media (max-width: 520px) { .option-grid { grid-template-columns: 1fr; } }

  .opt-card {
    background: var(--bg); border: 1px solid var(--border); border-radius: 12px;
    padding: 14px 10px; text-align: center; cursor: pointer; transition: 0.18s;
  }
  .opt-card:hover { border-color: var(--accent); transform: translateY(-1px); }
  .opt-card.selected {
    background: rgba(56, 189, 248, 0.14); border: 2px solid var(--accent);
    box-shadow: 0 0 14px rgba(56, 189, 248, 0.2);
  }
  .opt-icon { font-size: 1.5rem; margin-bottom: 6px; }
  .opt-title { font-weight: 700; font-size: 0.92rem; }
  .opt-desc { font-size: 0.74rem; color: var(--muted); margin-top: 3px; }

  /* Mode Panels */
  .mode-panel { display: none; flex-direction: column; gap: 10px; align-items: center; text-align: center; }
  .mode-panel.active { display: flex; }

  .txt-input {
    width: 100%; padding: 11px 14px; border-radius: 10px; border: 1px solid var(--border);
    background: var(--bg); color: var(--text); outline: none; font-size: 0.95rem;
  }
  .txt-input:focus { border-color: var(--accent); }

  .action-btn {
    padding: 10px 22px; border: none; border-radius: 10px; font-weight: 700; cursor: pointer;
    font-size: 0.9rem; transition: 0.15s; display: inline-flex; align-items: center; gap: 8px;
  }
  .btn-primary { background: var(--accent); color: #082f49; }
  .btn-primary:hover { filter: brightness(1.1); }
  .btn-voice { background: var(--panel-2); color: var(--text); border: 1px solid var(--border); }
  .btn-voice.recording { background: var(--danger); color: #fff; animation: pulse 1s infinite; }
  .btn-video { background: var(--panel-2); color: var(--warn); border: 1px solid var(--border); cursor: pointer; }

  .status-line {
    width: 100%; margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--border);
    display: flex; justify-content: space-between; font-size: 0.78rem; color: var(--muted);
  }

  /* Per-Node Conversation Card */
  .log-card { flex: 1; min-height: 210px; display: flex; flex-direction: column; overflow: hidden; }
  .log-header {
    display: flex; justify-content: space-between; align-items: center;
    margin-bottom: 10px;
  }
  .log-title { font-size: 0.84rem; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .clear-btn {
    background: var(--panel-2); color: var(--muted); border: 1px solid var(--border);
    padding: 4px 10px; border-radius: 6px; font-size: 0.72rem; cursor: pointer;
  }
  .clear-btn:hover { color: var(--text); }

  .messages { flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; padding-right: 4px; }
  .empty-chat { margin: auto; color: var(--muted); font-size: 0.86rem; text-align: center; }
  .msg { max-width: 82%; padding: 9px 13px; border-radius: 11px; font-size: 0.9rem; line-height: 1.4; word-break: break-word; }
  .msg.sent { align-self: flex-end; background: #0369a1; border-bottom-right-radius: 3px; }
  .msg.recv { align-self: flex-start; background: var(--panel-2); border: 1px solid var(--border); border-bottom-left-radius: 3px; }
  .msg-meta { font-size: 0.7rem; color: #cbd5e1; margin-bottom: 3px; }
  .msg-tag { display: inline-block; padding: 1px 6px; border-radius: 4px; font-size: 0.66rem; font-weight: 700; margin-right: 5px; background: rgba(0,0,0,0.35); }

  @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.6; } }
</style>
</head>
<body>

<header>
  <div class="brand"><span class="dot"></span> HC-12 RF Mesh Center</div>
  <div class="badge" id="myIdBadge">Self: --</div>
</header>

<div class="layout">
  <!-- Scrollable 50-Node Directory -->
  <aside class="sidebar">
    <div class="search-box">
      <input type="text" id="nodeSearch" placeholder="Search 50 nodes (e.g. NODE_15)..." oninput="renderNodes()">
    </div>
    <div class="node-list" id="nodeList"></div>
  </aside>

  <!-- Centered Feature Selector & Workspace -->
  <main class="center-stage">
    <div class="card">
      <div class="target-banner">
        <div>Selected Target: <strong id="targetLabel" style="color:var(--accent)">NODE_02</strong></div>
        <div style="font-size:0.78rem; color:var(--muted)">433.4 MHz • 9600 bps UART</div>
      </div>

      <!-- User Preference Feature Selector -->
      <div class="option-grid">
        <div class="opt-card selected" id="opt-text" onclick="selectMode('text')">
          <div class="opt-icon">💬</div>
          <div class="opt-title">Text Message</div>
          <div class="opt-desc">Fast instant packets</div>
        </div>
        <div class="opt-card" id="opt-voice" onclick="selectMode('voice')">
          <div class="opt-icon">🎙️</div>
          <div class="opt-title">Voice Clip</div>
          <div class="opt-desc">Short chunked audio</div>
        </div>
        <div class="opt-card" id="opt-video" onclick="selectMode('video')">
          <div class="opt-icon">🎬</div>
          <div class="opt-title">Video / File</div>
          <div class="opt-desc">Preview & metadata</div>
        </div>
      </div>

      <!-- Mode 1: Text Messaging -->
      <div class="mode-panel active" id="panel-text">
        <input type="text" class="txt-input" id="msgInput" placeholder="Write a message for the selected node..." onkeydown="if(event.key==='Enter') sendText()">
        <button class="action-btn btn-primary" onclick="sendText()">Send Text Packet ➤</button>
      </div>

      <!-- Mode 2: Voice Messaging -->
      <div class="mode-panel" id="panel-voice">
        <p style="font-size:0.84rem; color:var(--muted);">Record up to 3.5 seconds of low-bitrate audio to transmit in chunks over HC-12.</p>
        <button class="action-btn btn-voice" id="voiceBtn" onclick="toggleVoice()">🎙️ Start Recording (Max 3.5s)</button>
      </div>

      <!-- Mode 3: Video Option -->
      <div class="mode-panel" id="panel-video">
        <p style="font-size:0.84rem; color:var(--muted);">Select a video file to preview locally, calculate HC-12 airtime, and send a notification packet.</p>
        <label class="action-btn btn-video">
          📂 Choose Video File
          <input type="file" id="videoInput" accept="video/*" style="display:none" onchange="handleVideo(this)">
        </label>
      </div>

      <div class="status-line">
        <span id="statusText">Choose a node and your preferred messaging mode above.</span>
        <span>Throughput: ~960 B/s</span>
      </div>
    </div>

    <!-- Separate Conversation Window for the Selected Node -->
    <div class="card log-card">
      <div class="log-header">
        <div class="log-title" id="chatWindowTitle">Conversation: NODE_02</div>
        <button class="clear-btn" onclick="clearCurrentChat()">Clear Chat</button>
      </div>
      <div class="messages" id="chatBox"></div>
    </div>
  </main>
</div>

<script>
  let myId = "NODE_01";
  let selectedNode = "NODE_02";
  let currentMode = "text";
  let lastSeenId = 0;
  let mediaRecorder = null;
  let audioChunks = [];
  let isRecording = false;

  // Separate conversation store per node ID (e.g., conversations["NODE_02"] = [...])
  const conversations = { ALL: [] };
  const unreadCounts = { ALL: 0 };

  const nodes = [{ id: "ALL", label: "ALL NODES (Broadcast)" }];
  for (let i = 1; i <= 50; i++) {
    const id = "NODE_" + String(i).padStart(2, "0");
    nodes.push({ id, label: "Node " + String(i).padStart(2, "0") });
    conversations[id] = [];
    unreadCounts[id] = 0;
  }

  function ensureThread(peerId) {
    if (!conversations[peerId]) conversations[peerId] = [];
    if (!unreadCounts[peerId]) unreadCounts[peerId] = 0;
  }

  function storeMessage(peerId, dir, meta, type, contentHtml, countUnread = false) {
    ensureThread(peerId);
    conversations[peerId].push({ dir, meta, type, contentHtml });
    if (countUnread && peerId !== selectedNode) {
      unreadCounts[peerId] += 1;
    }
    if (peerId === selectedNode) {
      renderChatBox();
    }
    renderNodes();
  }

  function selectNode(nodeId) {
    selectedNode = nodeId;
    ensureThread(nodeId);
    unreadCounts[nodeId] = 0;
    document.getElementById("targetLabel").innerText = selectedNode;
    document.getElementById("chatWindowTitle").innerText = `Conversation: ${selectedNode}`;
    renderNodes();
    renderChatBox();
  }

  function clearCurrentChat() {
    ensureThread(selectedNode);
    conversations[selectedNode] = [];
    renderChatBox();
    renderNodes();
  }

  function selectMode(mode) {
    currentMode = mode;
    ["text", "voice", "video"].forEach(m => {
      document.getElementById("opt-" + m).classList.toggle("selected", m === mode);
      document.getElementById("panel-" + m).classList.toggle("active", m === mode);
    });
    const labels = {
      text: "Text mode active — ready for instant messaging.",
      voice: "Voice mode active — keep clips short for 9600 bps RF.",
      video: "Video mode active — sends metadata & airtime estimate."
    };
    document.getElementById("statusText").innerText = labels[mode];
  }

  function renderNodes() {
    const q = document.getElementById("nodeSearch").value.toUpperCase();
    const list = document.getElementById("nodeList");
    list.innerHTML = "";
    nodes.filter(n => n.id.includes(q) || n.label.toUpperCase().includes(q)).forEach(n => {
      if (n.id === myId) return;
      const count = (conversations[n.id] || []).length;
      const unread = unreadCounts[n.id] || 0;
      const div = document.createElement("div");
      div.className = "node-item" + (n.id === selectedNode ? " active" : "");
      div.innerHTML = `
        <div>
          <div>${n.id}</div>
          <div class="node-sub">${count ? count + " msg" + (count === 1 ? "" : "s") : n.label}</div>
        </div>
        <div style="display:flex;align-items:center;">
          ${unread > 0 ? `<span class="unread-pill">+${unread}</span>` : ""}
          <span>›</span>
        </div>`;
      div.onclick = () => selectNode(n.id);
      list.appendChild(div);
    });
  }

  function renderChatBox() {
    const box = document.getElementById("chatBox");
    const thread = conversations[selectedNode] || [];
    box.innerHTML = "";

    if (thread.length === 0) {
      box.innerHTML = `<div class="empty-chat">No messages in the <strong>${selectedNode}</strong> conversation yet.</div>`;
      return;
    }

    thread.forEach(item => {
      const div = document.createElement("div");
      div.className = "msg " + item.dir;
      div.innerHTML = `<div class="msg-meta"><span class="msg-tag">${item.type}</span>${item.meta}</div><div>${item.contentHtml}</div>`;
      box.appendChild(div);
    });
    box.scrollTop = box.scrollHeight;
  }

  async function transmitPacket(targetId, type, data) {
    document.getElementById("statusText").innerText = `Transmitting ${type} to ${targetId}...`;
    const body = new URLSearchParams({ to: targetId, type, data });
    const res = await fetch("/send", { method: "POST", body });
    document.getElementById("statusText").innerText = res.ok
      ? `Sent ${type} to ${targetId} via HC-12.`
      : `Transmission error.`;
    return res.ok;
  }

  async function sendText() {
    const input = document.getElementById("msgInput");
    const txt = input.value.trim();
    if (!txt) return;
    const targetSnap = selectedNode;
    input.value = "";
    storeMessage(targetSnap, "sent", `To ${targetSnap}`, "TEXT", escapeHtml(txt), false);
    await transmitPacket(targetSnap, "TXT", txt);
  }

  async function toggleVoice() {
    const btn = document.getElementById("voiceBtn");
    if (!isRecording) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaRecorder = new MediaRecorder(stream, { audioBitsPerSecond: 8000 });
        audioChunks = [];
        mediaRecorder.ondataavailable = e => { if (e.data.size > 0) audioChunks.push(e.data); };
        mediaRecorder.onstop = async () => {
          stream.getTracks().forEach(t => t.stop());
          const targetSnap = selectedNode;
          const blob = new Blob(audioChunks, { type: "audio/webm" });
          const url = URL.createObjectURL(blob);
          const estSec = Math.ceil(blob.size / 700);
          storeMessage(
            targetSnap,
            "sent",
            `To ${targetSnap} (${blob.size} B, ~${estSec}s RF)`,
            "VOICE",
            `<audio controls src="${url}" style="max-width:220px;height:32px;"></audio>`,
            false
          );

          const reader = new FileReader();
          reader.onloadend = async () => {
            const b64 = reader.result.split(",")[1];
            const chunkSize = 120;
            const total = Math.ceil(b64.length / chunkSize);
            for (let i = 0; i < total; i++) {
              const part = b64.slice(i * chunkSize, (i + 1) * chunkSize);
              document.getElementById("statusText").innerText = `Sending voice chunk ${i + 1}/${total} to ${targetSnap}...`;
              await transmitPacket(targetSnap, "AUD", `${i + 1}/${total}:${part}`);
              await new Promise(r => setTimeout(r, 180));
            }
            document.getElementById("statusText").innerText = `Voice clip (${total} packets) transmitted to ${targetSnap}.`;
          };
          reader.readAsDataURL(blob);
        };
        mediaRecorder.start();
        isRecording = true;
        btn.classList.add("recording");
        btn.innerText = "⏹️ Stop & Send Voice";
        setTimeout(() => { if (isRecording) toggleVoice(); }, 3500);
      } catch (err) {
        alert("Microphone blocked on plain HTTP. Use Text mode or enable insecure origin in browser flags for http://192.168.4.1.");
      }
    } else {
      mediaRecorder.stop();
      isRecording = false;
      btn.classList.remove("recording");
      btn.innerText = "🎙️ Start Recording (Max 3.5s)";
    }
  }

  async function handleVideo(input) {
    const file = input.files[0];
    if (!file) return;
    const targetSnap = selectedNode;
    const kb = (file.size / 1024).toFixed(1);
    const mins = ((file.size / 960) / 60).toFixed(1);
    const url = URL.createObjectURL(file);

    storeMessage(
      targetSnap,
      "sent",
      `To ${targetSnap} • ${file.name} (${kb} KB)`,
      "VIDEO",
      `<video src="${url}" controls style="max-width:230px;border-radius:6px;"></video>
       <div style="font-size:0.75rem;color:#fde68a;margin-top:4px;">
         ⚠️ Raw video (${kb} KB) requires ~${mins} min over 9600 bps HC-12. Sent video alert packet.
       </div>`,
      false
    );

    await transmitPacket(targetSnap, "VID_META", `${file.name} (${kb} KB)`);
    input.value = "";
  }

  function escapeHtml(str) {
    return String(str).replace(/[&<>"']/g, m => ({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[m]));
  }

  async function pollMessages() {
    try {
      const res = await fetch("/messages?since=" + lastSeenId);
      const data = await res.json();
      if (data.myId) {
        myId = data.myId;
        document.getElementById("myIdBadge").innerText = "Self: " + myId;
      }
      data.messages.forEach(m => {
        lastSeenId = Math.max(lastSeenId, m.id);
        const threadKey = (m.to === "ALL") ? "ALL" : m.from;
        storeMessage(threadKey, "recv", `From ${m.from} → ${m.to}`, m.type, escapeHtml(m.payload), true);
      });
    } catch (e) {}
    setTimeout(pollMessages, 1000);
  }

  selectNode(selectedNode);
  pollMessages();
</script>
</body>
</html>
)rawliteral";

// ================= HTTP HANDLERS =================
void handleRoot() {
  server.send_P(200, "text/html", INDEX_HTML);
}

void handleSend() {
  if (!server.hasArg("to") || !server.hasArg("type") || !server.hasArg("data")) {
    server.send(400, "text/plain", "Missing fields");
    return;
  }
  String to = server.arg("to");
  String type = server.arg("type");
  String data = server.arg("data");

  String packet = "TO:" + to + "|FROM:" + String(MY_NODE_ID) + "|TYPE:" + type + "|DATA:" + data;
  Serial1.println(packet);
  Serial.println("TX -> " + packet);

  server.send(200, "text/plain", "OK");
}

void handleMessages() {
  unsigned long since = server.hasArg("since") ? server.arg("since").toInt() : 0;
  String json = "{\"myId\":\"" + String(MY_NODE_ID) + "\",\"messages\":[";
  bool first = true;
  for (int i = 0; i < msgCount; i++) {
    if (msgLog[i].id > since) {
      if (!first) json += ",";
      first = false;
      json += "{\"id\":" + String(msgLog[i].id) +
              ",\"from\":\"" + jsonEscape(msgLog[i].from) + "\"" +
              ",\"to\":\"" + jsonEscape(msgLog[i].to) + "\"" +
              ",\"type\":\"" + jsonEscape(msgLog[i].type) + "\"" +
              ",\"payload\":\"" + jsonEscape(msgLog[i].payload) + "\"}";
    }
  }
  json += "]}";
  server.send(200, "application/json", json);
}

void parseIncomingHC12(String line) {
  line.trim();
  if (!line.startsWith("TO:")) return;

  int p1 = line.indexOf("|FROM:");
  int p2 = line.indexOf("|TYPE:");
  int p3 = line.indexOf("|DATA:");
  if (p1 == -1 || p2 == -1 || p3 == -1) return;

  String to = line.substring(3, p1);
  String from = line.substring(p1 + 6, p2);
  String type = line.substring(p2 + 6, p3);
  String payload = line.substring(p3 + 6);

  if (to == MY_NODE_ID || to == "ALL") {
    Serial.println("RX <- " + line);
    addMessage(from, to, type, payload);
  }
}

void setup() {
  Serial.begin(115200);
  Serial1.begin(9600, SERIAL_8N1, RX_PIN, TX_PIN);

  WiFi.mode(WIFI_AP);
  WiFi.softAP(AP_SSID, AP_PASS);
  Serial.print("AP Started. Connect to Wi-Fi '");
  Serial.print(AP_SSID);
  Serial.print("' and open http://");
  Serial.println(WiFi.softAPIP());

  server.on("/", HTTP_GET, handleRoot);
  server.on("/send", HTTP_POST, handleSend);
  server.on("/messages", HTTP_GET, handleMessages);
  server.begin();
}

void loop() {
  server.handleClient();

  if (Serial1.available()) {
    String incoming = Serial1.readStringUntil('\n');
    parseIncomingHC12(incoming);
  }
}