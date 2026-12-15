
import csv
import json
import math
import statistics
from collections import defaultdict, deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
ACTUAL_CSV = BASE_DIR / "prototypedata.csv"
SIM_CSV = BASE_DIR / "5g6g_performance_log.csv"

HOST = "0.0.0.0"
PORT = 8000
TARGET_DIRECTIONS = {"NODE1_TO_NODE2", "NODE2_TO_NODE1"}
RECENT_EVENT_LIMIT = 50

SCENARIO_NAMES = [
    "5G_BF_Direct_LoS",
    "6G_RIS_VLoS_BF",
    "Blocked_No_RIS",
]

SCENARIO_LABELS = {
    "5G_BF_Direct_LoS": "5G Direct LoS",
    "6G_RIS_VLoS_BF": "6G RIS + BF",
    "Blocked_No_RIS": "Blocked / No RIS",
}


def read_csv_rows(path):
    """Read complete CSV rows; ignore a partially-written final row."""
    if not path.exists():
        return []

    rows = []
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            for row in reader:
                if not row or None in row:
                    continue
                rows.append(row)
    except (OSError, csv.Error, UnicodeDecodeError):
        return rows
    return rows


def safe_float(value, default=0.0):
    try:
        if value is None or str(value).strip() == "":
            return default
        number = float(value)
        return number if math.isfinite(number) else default
    except (TypeError, ValueError):
        return default


def parse_timestamp(value):
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d %H:%M:%S")
    except (ValueError, AttributeError):
        return None


def mean_or_zero(values):
    return statistics.mean(values) if values else 0.0


def mean_absolute_variation(values):
    if len(values) < 2:
        return 0.0
    return statistics.mean(
        abs(values[i] - values[i - 1])
        for i in range(1, len(values))
    )


def calculate_actual_metrics(rows):
    tx_count = 0
    rx_count = 0
    rx_bytes = 0
    rx_data_bytes = 0
    matched_count = 0
    latencies = []
    pending_tx = defaultdict(deque)
    pending_rx = defaultdict(deque)
    recent_events = []
    event_times = []

    for row in rows:
        direction = (row.get("Direction") or "").strip()
        event = (row.get("Event") or "").strip().upper()

        if event not in ("TX", "RX"):
            continue

        packet = row.get("Packet") or ""
        timestamp_text = row.get("Timestamp") or ""
        timestamp = parse_timestamp(timestamp_text)
        if timestamp:
            event_times.append(timestamp)

        # Packet fields identify the endpoints; COM-derived direction labels
        # can differ if the configured port-to-node mapping is wrong.
        key = packet

        latency_text = row.get("Latency_ms")
        if latency_text and str(latency_text).strip():
            latency = safe_float(latency_text, -1.0)
            if latency >= 0:
                latencies.append(latency)

        if event == "TX":
            tx_count += 1
            if direction in TARGET_DIRECTIONS and pending_rx[key]:
                pending_rx[key].popleft()
                matched_count += 1
            elif direction in TARGET_DIRECTIONS:
                pending_tx[key].append(timestamp_text)
        else:
            rx_count += 1
            rx_bytes += int(safe_float(row.get("Packet_Bytes")))
            rx_data_bytes += int(safe_float(row.get("DATA_Bytes")))
            if direction in TARGET_DIRECTIONS and pending_tx[key]:
                pending_tx[key].popleft()
                matched_count += 1
            elif direction in TARGET_DIRECTIONS:
                pending_rx[key].append(timestamp_text)

        recent_events.append({
            "timestamp": timestamp_text,
            "event": event,
            "direction": direction,
            "packet": packet,
            "packet_bytes": int(safe_float(row.get("Packet_Bytes"))),
            "data": row.get("DATA") or "",
        })

    elapsed = 0.0
    if event_times:
        elapsed = max(1.0, (max(event_times) - min(event_times)).total_seconds())

    pdr = matched_count / tx_count * 100.0 if tx_count else 0.0

    return {
        "tx_packets": tx_count,
        "rx_packets": rx_count,
        "matched_packets": matched_count,
        "unmatched_tx": max(0, tx_count - matched_count),
        "pdr_pct": pdr,
        "packet_loss_pct": max(0.0, 100.0 - pdr) if tx_count else 0.0,
        "throughput_kbps": rx_bytes * 8.0 / elapsed / 1000.0,
        "goodput_kbps": rx_data_bytes * 8.0 / elapsed / 1000.0,
        "rx_bytes": rx_bytes,
        "rx_data_bytes": rx_data_bytes,
        "avg_latency_ms": mean_or_zero(latencies),
        "min_latency_ms": min(latencies) if latencies else 0.0,
        "max_latency_ms": max(latencies) if latencies else 0.0,
        "jitter_ms": mean_absolute_variation(latencies),
        "latency_samples": len(latencies),
        "recent_events": list(reversed(recent_events[-RECENT_EVENT_LIMIT:])),
        "elapsed_seconds": elapsed,
    }


def calculate_simulated_metrics(rows):
    results = {}

    for mode in SCENARIO_NAMES:
        mode_rows = [
            row for row in rows
            if (row.get("Mode") or "").strip() == mode
        ]

        trials = len(mode_rows)
        successes = 0
        throughput_samples = []
        latency_samples = []
        snr_samples = []
        bler_samples = []
        path_loss_samples = []
        bf_gain_samples = []

        for row in mode_rows:
            simulated_rx = str(row.get("Simulated_RX", "")).strip() in (
                "1", "1.0", "True", "true"
            )
            if simulated_rx:
                successes += 1
                latency = safe_float(row.get("Simulated_Latency_ms"), -1.0)
                if latency >= 0:
                    latency_samples.append(latency)

            rate = safe_float(row.get("Simulated_Throughput_kbps"))
            throughput_samples.append(rate if simulated_rx else 0.0)
            snr_samples.append(safe_float(row.get("SNR_dB")))
            bler_samples.append(safe_float(row.get("BLER_pct")))
            path_loss_samples.append(safe_float(row.get("Path_Loss_dB")))
            bf_gain_samples.append(safe_float(row.get("Beamforming_Gain_dBi")))

        pdr = successes / trials * 100.0 if trials else 0.0
        results[mode] = {
            "label": SCENARIO_LABELS[mode],
            "trials": trials,
            "successes": successes,
            "pdr_pct": pdr,
            "packet_loss_pct": 100.0 - pdr if trials else 0.0,
            "throughput_kbps": mean_or_zero(throughput_samples),
            "avg_latency_ms": mean_or_zero(latency_samples),
            "jitter_ms": (
                statistics.stdev(latency_samples)
                if len(latency_samples) > 1 else 0.0
            ),
            "mean_snr_db": mean_or_zero(snr_samples),
            "mean_bler_pct": mean_or_zero(bler_samples),
            "path_loss_db": mean_or_zero(path_loss_samples),
            "beamforming_gain_dbi": mean_or_zero(bf_gain_samples),
            "latency_samples": len(latency_samples),
        }

    return results


def build_dashboard_data():
    actual_rows = read_csv_rows(ACTUAL_CSV)
    sim_rows = read_csv_rows(SIM_CSV)
    actual = calculate_actual_metrics(actual_rows)
    simulated = calculate_simulated_metrics(sim_rows)

    latest_timestamp = ""
    if actual["recent_events"]:
        latest_timestamp = actual["recent_events"][0]["timestamp"]

    return {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "latest_hardware_event": latest_timestamp,
        "files": {
            "actual_csv_found": ACTUAL_CSV.exists(),
            "simulation_csv_found": SIM_CSV.exists(),
            "actual_csv": ACTUAL_CSV.name,
            "simulation_csv": SIM_CSV.name,
        },
        "actual": actual,
        "simulated": simulated,
    }


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>HC-12 vs 5G/6G | Live Comparison</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
:root{--bg:#0b1020;--panel:#121a2d;--line:#26344f;--text:#edf3ff;--muted:#94a3bd;--blue:#55a6ff;--green:#37d6a0;--purple:#b18cff;--orange:#ffbd66}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(circle at top right,#172748 0,#0b1020 42%);color:var(--text);font-family:Segoe UI,Arial,sans-serif}
.wrap{max-width:1500px;margin:auto;padding:25px}
header{display:flex;justify-content:space-between;align-items:center;gap:18px;flex-wrap:wrap;margin-bottom:22px}
h1{font-size:25px;margin:0 0 7px}.sub{color:var(--muted);font-size:13px}
.status{color:var(--green);font-size:13px}#updated{color:var(--muted);font-size:12px;margin-top:6px;text-align:right}
.section{margin:25px 0 12px;font-size:14px;color:#cbd7ec;letter-spacing:1px;text-transform:uppercase}
.grid{display:grid;gap:13px}.kpis{grid-template-columns:repeat(4,minmax(0,1fr))}
.card{background:linear-gradient(145deg,#18233a,#111a2c);border:1px solid var(--line);border-radius:15px;padding:17px;box-shadow:0 10px 25px #0002}
.klabel{color:var(--muted);font-size:12px;margin-bottom:10px}.kvalue{font-size:27px;font-weight:700}.foot{color:var(--muted);font-size:11px;margin-top:7px}
.blue{color:var(--blue)}.green{color:var(--green)}.purple{color:var(--purple)}.orange{color:var(--orange)}
.scenarios{grid-template-columns:repeat(3,minmax(0,1fr))}.sname{font-size:13px;color:var(--muted);margin-bottom:13px}.spdr{font-size:28px;font-weight:700;margin-bottom:12px}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:11px}.sl{font-size:11px;color:var(--muted)}.sv{font-size:16px;margin-top:4px;font-weight:600}
.charts{grid-template-columns:repeat(2,minmax(0,1fr))}.chart-card{min-height:300px}.chart-title{font-size:14px;font-weight:600;margin-bottom:12px}.chart-area{height:235px;position:relative}
.table-wrap{overflow:auto}table{width:100%;border-collapse:collapse;font-size:12px;min-width:700px}th{text-align:left;color:var(--muted);font-weight:500;padding:11px 9px;border-bottom:1px solid var(--line)}td{padding:11px 9px;border-bottom:1px solid #26344f99;max-width:350px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tag{display:inline-block;padding:4px 8px;border-radius:20px;background:#203451;color:#a9d2ff;font-size:10px}.tag.rx{background:#153c35;color:#72e8bd}
.note{color:var(--muted);font-size:11px;line-height:1.7}
@media(max-width:1000px){.kpis{grid-template-columns:repeat(2,1fr)}.scenarios{grid-template-columns:1fr}}
@media(max-width:700px){.wrap{padding:14px}.charts{grid-template-columns:1fr}.kvalue{font-size:23px}}
</style>
</head>
<body><div class="wrap">
<header>
 <div><h1>HC-12 Hardware vs Proposed 5G/6G</h1>
 </div>
 <div><div class="status">● LIVE DASHBOARD</div><div id="updated">Waiting for data...</div></div>
</header>
<div class="section">Actual HC-12 hardware · live readings</div>
<div class="grid kpis">
 <div class="card"><div class="klabel">TX Packets</div><div class="kvalue blue" id="tx">0</div><div class="foot">Transmitted by either node</div></div>
 <div class="card"><div class="klabel">RX Packets</div><div class="kvalue green" id="rx">0</div><div class="foot">Received by either node</div></div>
 <div class="card"><div class="klabel">Actual Packet Delivery Ratio</div><div class="kvalue blue" id="actualPdr">0.00%</div><div class="foot">Matched packets / TX packets</div></div>
 <div class="card"><div class="klabel">Actual Throughput</div><div class="kvalue green" id="actualTput">0.00 kbps</div><div class="foot">Application throughput</div></div>
</div>
<div class="section">Proposed system · simulated 5G/6G readings</div>
<div class="grid scenarios" id="scenarioCards">
 <div class="card">5G Direct LoS · Waiting...</div><div class="card">6G RIS + BF · Waiting...</div><div class="card">Blocked / No RIS · Waiting...</div>
</div>
<div class="section">Live performance comparison graphs</div>
<div class="grid charts">
 <div class="card chart-card"><div class="chart-title">Packet Delivery Ratio (%)</div><div class="chart-area"><canvas id="pdrChart"></canvas></div></div>
 <div class="card chart-card"><div class="chart-title">Throughput (kbps)</div><div class="chart-area"><canvas id="throughputChart"></canvas></div></div>
 <div class="card chart-card"><div class="chart-title">Latency (ms)</div><div class="chart-area"><canvas id="latencyChart"></canvas></div></div>
 <div class="card chart-card"><div class="chart-title">Jitter / Delay Variation (ms)</div><div class="chart-area"><canvas id="jitterChart"></canvas></div></div>
 <div class="card chart-card"><div class="chart-title">Simulated SNR (dB)</div><div class="chart-area"><canvas id="snrChart"></canvas></div></div>
 <div class="card chart-card"><div class="chart-title">Simulated BLER (%)</div><div class="chart-area"><canvas id="blerChart"></canvas></div></div>
</div>
<div class="section">Latest actual serial messages</div>
<div class="card table-wrap"><table><thead><tr><th>Timestamp</th><th>Event</th><th>Direction</th><th>Packet</th><th>Bytes</th><th>DATA</th></tr></thead><tbody id="events"><tr><td colspan="6" class="note">Waiting for serial events...</td></tr></tbody></table></div>
</div>
<script>
const names=['Actual HC-12','5G Direct LoS','6G RIS + BF','Blocked / No RIS'];
const colors=['#55a6ff','#37d6a0','#b18cff','#ffbd66'];
const charts={};
function makeChart(id){
 const ctx=document.getElementById(id).getContext('2d');
 charts[id]=new Chart(ctx,{type:'line',data:{labels:['Waiting'],datasets:names.map((n,i)=>({label:n,data:[null],borderColor:colors[i],backgroundColor:colors[i],borderWidth:2,pointRadius:2,tension:.25,spanGaps:true}))},
 options:{responsive:true,maintainAspectRatio:false,animation:false,interaction:{mode:'index',intersect:false},
 plugins:{legend:{labels:{color:'#cbd7ec',boxWidth:10,font:{size:10}}}},
 scales:{x:{ticks:{color:'#8494b1',maxTicksLimit:7},grid:{color:'#7890aa18'}},y:{beginAtZero:true,ticks:{color:'#8494b1'},grid:{color:'#7890aa20'}}}}});
}
['pdrChart','throughputChart','latencyChart','jitterChart','snrChart','blerChart'].forEach(makeChart);
const history={labels:[],pdr:[[],[],[],[]],throughput:[[],[],[],[]],latency:[[],[],[],[]],jitter:[[],[],[],[]],snr:[[],[],[],[]],bler:[[],[],[],[]]};
const maxPoints=60;
const refreshIntervalMs=3000;
let lastChartSampleKey=null;
function fmt(v,d=2){return Number(v||0).toFixed(d);}
function safe(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function pushChartSample(values,sampleKey){
 if(sampleKey===lastChartSampleKey)return;
 lastChartSampleKey=sampleKey;
 history.labels.push(new Date().toLocaleTimeString());
 Object.keys(values).forEach(key=>{
  history[key].forEach((series,i)=>series.push(values[key][i]==null?null:Number(values[key][i])));
 });
 if(history.labels.length>maxPoints){
  history.labels.shift();
  Object.keys(values).forEach(key=>history[key].forEach(series=>series.shift()));
 }
 const chartIds={pdr:'pdrChart',throughput:'throughputChart',latency:'latencyChart',jitter:'jitterChart',snr:'snrChart',bler:'blerChart'};
 Object.keys(chartIds).forEach(key=>{
  const chart=charts[chartIds[key]];
  chart.data.labels=[...history.labels];
  chart.data.datasets.forEach((dataset,i)=>dataset.data=[...history[key][i]]);
  chart.update('none');
 });
}
function updateCards(sim){
 const order=['5G_BF_Direct_LoS','6G_RIS_VLoS_BF','Blocked_No_RIS'];
 document.getElementById('scenarioCards').innerHTML=order.map((k,i)=>{
 const s=sim[k]||{};
 return `<div class="card"><div class="sname">${safe(s.label||k)}</div>
 <div class="spdr" style="color:${colors[i+1]}">${s.trials?fmt(s.pdr_pct)+'%':'Waiting for packets'}</div>
 <div class="stats">
 <div><div class="sl">Throughput</div><div class="sv">${fmt(s.throughput_kbps)} kbps</div></div>
 <div><div class="sl">Latency</div><div class="sv">${fmt(s.avg_latency_ms,3)} ms</div></div>
 <div><div class="sl">Mean SNR</div><div class="sv">${fmt(s.mean_snr_db)} dB</div></div>
 <div><div class="sl">Packet loss</div><div class="sv">${fmt(s.packet_loss_pct)}%</div></div>
 </div><div class="foot">Trials: ${s.trials||0} · Successful: ${s.successes||0} · BLER: ${fmt(s.mean_bler_pct)}%</div></div>`;
 }).join('');
}
function updateEvents(events){
 const body=document.getElementById('events');
 if(!events||!events.length){body.innerHTML='<tr><td colspan="6" class="note">Waiting for serial events...</td></tr>';return;}
 body.innerHTML=events.map(e=>`<tr><td>${safe(e.timestamp)}</td><td><span class="tag ${e.event==='RX'?'rx':''}">${safe(e.event)}</span></td><td>${safe(e.direction)}</td><td title="${safe(e.packet)}">${safe(e.packet)}</td><td>${e.packet_bytes}</td><td title="${safe(e.data)}">${safe(e.data)}</td></tr>`).join('');
}
async function refresh(){
 try{
  const response=await fetch('/api/data?_='+Date.now(),{cache:'no-store'});
  const data=await response.json();
  if(data.error)throw new Error(data.error);
  if(!response.ok)throw new Error('HTTP '+response.status);
  if(!data.actual||!data.simulated)throw new Error('Invalid dashboard data');
  const a=data.actual,sim=data.simulated;
  document.getElementById('updated').textContent='Last update: '+data.updated_at;
  document.getElementById('tx').textContent=a.tx_packets;
  document.getElementById('rx').textContent=a.rx_packets;
  document.getElementById('actualPdr').textContent=fmt(a.pdr_pct)+'%';
  document.getElementById('actualTput').textContent=fmt(a.throughput_kbps)+' kbps';
  updateCards(sim);updateEvents(a.recent_events);
  const order=['5G_BF_Direct_LoS','6G_RIS_VLoS_BF','Blocked_No_RIS'];
  const vals=k=>order.map(n=>sim[n]&&sim[n].trials?sim[n][k]:null);
  const chartValues={
   pdr:[a.tx_packets?a.pdr_pct:null,...vals('pdr_pct')],
   throughput:[a.rx_packets?a.throughput_kbps:null,...vals('throughput_kbps')],
   latency:[a.latency_samples?a.avg_latency_ms:null,...vals('avg_latency_ms')],
   jitter:[a.latency_samples>1?a.jitter_ms:null,...vals('jitter_ms')],
   snr:[null,...vals('mean_snr_db')],
   bler:[null,...vals('mean_bler_pct')]
  };
  const sampleKey=JSON.stringify({
   actual:[a.tx_packets,a.rx_packets,data.latest_hardware_event,a.pdr_pct,a.throughput_kbps,a.avg_latency_ms,a.jitter_ms],
   simulated:order.map(k=>{
    const s=sim[k]||{};
    return [s.trials,s.pdr_pct,s.throughput_kbps,s.avg_latency_ms,s.jitter_ms,s.mean_snr_db,s.mean_bler_pct];
   })
  });
  pushChartSample(chartValues,sampleKey);
 }catch(err){document.getElementById('updated').textContent='Dashboard connection error: '+err.message;}
}
refresh();setInterval(refresh,refreshIntervalMs);
</script>
</body>
</html>"""


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path

        if path == "/":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/api/data":
            try:
                payload = json.dumps(
                    build_dashboard_data(),
                    ensure_ascii=False,
                    allow_nan=False
                ).encode("utf-8")
            except Exception as error:
                payload = json.dumps({
                    "error": str(error),
                    "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }).encode("utf-8")
                self.send_response(500)
            else:
                self.send_response(200)

            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
            return

        self.send_error(404, "Not found")

    def log_message(self, format_string, *args):
        return


def main():
    server = ThreadingHTTPServer((HOST, PORT), DashboardHandler)
    print("\\n" + "=" * 66)
    print("       HC-12 HARDWARE vs PROPOSED 5G/6G LIVE DASHBOARD")
    print("=" * 66)
    print(f"Dashboard URL : http://{HOST}:{PORT}")
    print("Keep Monitor.py and proposedsystem.py running.")
    print("Press CTRL+C to stop the dashboard server.")
    print("=" * 66 + "\\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\\nDashboard server stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
