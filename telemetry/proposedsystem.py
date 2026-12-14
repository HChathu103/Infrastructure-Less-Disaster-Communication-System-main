
import csv
import math
import random
import statistics
import time
from collections import defaultdict, deque
from pathlib import Path

# ==========================================================
# CONFIGURATION
# ==========================================================

BASE_DIR = Path(__file__).resolve().parent
INPUT_CSV = BASE_DIR / "prototypedata.csv"
OUTPUT_CSV = BASE_DIR / "5g6g_performance_log.csv"

REPORT_INTERVAL = 2.0

# Select the scenario distance to compare against the same messages.
DISTANCE_M = 600

CARRIER_FREQ_HZ = 3.5e9
TX_POWER_DBM = 23.0
RX_ANT_GAIN_DBI = 6.0
NOISE_FLOOR_DBM = -94.0
SIDELINK_BW_MHZ = 20.0
MAX_BF_GAIN_DBI = 32.0
LMS_PHASE_ERR_RAD = 0.06
RIS_GAIN_DB = 24.0
RIS_PHASE_LOSS_DB = 2.5
BASE_SIDELINK_LATENCY_MS = 71.0

# Reproducible simulation. Change this value to generate a different
# deterministic sequence of simulated fading/packet outcomes.
RANDOM_SEED = 101

TARGET_DIRECTIONS = {"NODE1_TO_NODE2", "NODE2_TO_NODE1"}

SCENARIOS = [
    {"blocked": False, "use_ris": False, "mode": "5G_BF_Direct_LoS"},
    {"blocked": True,  "use_ris": True,  "mode": "6G_RIS_VLoS_BF"},
    {"blocked": True,  "use_ris": False, "mode": "Blocked_No_RIS"},
]

# ==========================================================
# WIRELESS MODEL (based on the supplied 5G/6G simulation)
# ==========================================================

def fspl_db(distance_m: float, freq_hz: float) -> float:
    c = 3e8
    d = max(float(distance_m), 1.0)
    return 20.0 * math.log10(4.0 * math.pi * d * freq_hz / c)


def hybrid_bf_gain_dbi(
    num_elements: int = 256,
    max_gain_dbi: float = 32.0,
    phase_err_rad: float = 0.06
) -> float:
    ideal_gain = 10.0 * math.log10(max(num_elements, 1))
    lms_loss_db = 4.343 * (phase_err_rad ** 2)
    return min(max(0.0, ideal_gain - lms_loss_db), max_gain_dbi)


def calculate_scenario(distance_m: float, blocked: bool, use_ris: bool):
    bf_gain = hybrid_bf_gain_dbi(
        256, MAX_BF_GAIN_DBI, LMS_PHASE_ERR_RAD
    )

    if not blocked:
        mode = "5G_BF_Direct_LoS"
        path_loss = fspl_db(distance_m, CARRIER_FREQ_HZ) + 4.0
        fading_sigma = 2.0
    elif use_ris:
        mode = "6G_RIS_VLoS_BF"
        d1 = max(distance_m * 0.55, 10.0)
        d2 = max(distance_m * 0.55, 10.0)
        path_loss = (
            fspl_db(d1, CARRIER_FREQ_HZ)
            + fspl_db(d2, CARRIER_FREQ_HZ)
            - RIS_GAIN_DB
            + RIS_PHASE_LOSS_DB
        )
        fading_sigma = 2.6
    else:
        mode = "Blocked_No_RIS"
        path_loss = fspl_db(distance_m, CARRIER_FREQ_HZ) + 28.0
        fading_sigma = 5.5

    return {
        "mode": mode,
        "path_loss_db": path_loss,
        "bf_gain_dbi": bf_gain,
        "fading_sigma": fading_sigma,
    }


def simulate_one_packet(distance_m, scenario, rng):
    """Simulate one packet trial for one wireless scenario."""
    snr_db = (
        TX_POWER_DBM
        + scenario["bf_gain_dbi"]
        + RX_ANT_GAIN_DBI
        - scenario["path_loss_db"]
        - NOISE_FLOOR_DBM
        + rng.gauss(0.0, scenario["fading_sigma"])
    )

    snr_linear = 10.0 ** (snr_db / 10.0)
    spectral_efficiency = 0.65 * math.log2(1.0 + max(snr_linear, 0.0))

    # Retains the normalized packet-level rate model from the supplied code.
    rate_kbps = max(
        0.0,
        spectral_efficiency * SIDELINK_BW_MHZ * 1000.0 * 0.05
    )

    exponent = max(-60.0, min(60.0, (snr_db - 4.0) / 2.5))
    bler = 1.0 / (1.0 + math.exp(exponent))

    simulated_rx = rng.random() > bler

    simulated_latency_ms = None
    if simulated_rx:
        harq_extra_ms = (
            max(0.0, (8.0 - snr_db) * 0.85)
            if snr_db < 8.0 else 0.0
        )
        jitter_sample = abs(rng.gauss(0.0, 1.3))
        simulated_latency_ms = (
            BASE_SIDELINK_LATENCY_MS
            + harq_extra_ms
            + jitter_sample
        )

    return {
        "snr_db": snr_db,
        "bler_pct": bler * 100.0,
        "rate_kbps": rate_kbps,
        "simulated_rx": simulated_rx,
        "latency_ms": simulated_latency_ms,
    }


# ==========================================================
# MONITOR STATE
# ==========================================================

rng = random.Random(RANDOM_SEED)
scenario_models = {
    item["mode"]: calculate_scenario(
        DISTANCE_M, item["blocked"], item["use_ris"]
    )
    for item in SCENARIOS
}

tx_count = 0
rx_count = 0
actual_matched = 0
actual_tx_bytes = 0
actual_rx_bytes = 0
actual_data_bytes = 0
actual_latencies = []

sim_stats = {
    item["mode"]: {
        "trials": 0,
        "successes": 0,
        "throughput_samples": [],
        "latencies": [],
        "snr_samples": [],
        "bler_samples": [],
    }
    for item in SCENARIOS
}

# Match actual serial TX/RX events by exact direction and packet text.
pending_actual_tx = defaultdict(deque)
pending_actual_rx = defaultdict(deque)

# Keep each simulated packet outcome until its corresponding real RX event.
pending_simulation = {
    item["mode"]: defaultdict(deque)
    for item in SCENARIOS
}

start_time = time.perf_counter()
last_report = start_time
output_file = None
output_writer = None


def open_output():
    global output_file, output_writer
    output_file = open(
        OUTPUT_CSV, "w", newline="", encoding="utf-8"
    )
    output_writer = csv.DictWriter(
        output_file,
        fieldnames=[
            "Host_Timestamp", "Direction", "Packet",
            "Mode", "Distance_m", "Path_Loss_dB",
            "Beamforming_Gain_dBi", "SNR_dB", "BLER_pct",
            "Simulated_RX", "Simulated_Throughput_kbps",
            "Simulated_Latency_ms", "Actual_RX_Matched"
        ]
    )
    output_writer.writeheader()
    output_file.flush()


def record_simulation_for_tx(timestamp, direction, packet):
    """Run all configured 5G/6G scenarios for this same TX packet."""
    global tx_count, actual_tx_bytes

    tx_count += 1
    actual_tx_bytes += len(packet.encode("utf-8"))

    for item in SCENARIOS:
        mode = item["mode"]
        model = scenario_models[mode]
        result = simulate_one_packet(DISTANCE_M, model, rng)

        stats = sim_stats[mode]
        stats["trials"] += 1
        stats["successes"] += int(result["simulated_rx"])
        stats["snr_samples"].append(result["snr_db"])
        stats["bler_samples"].append(result["bler_pct"])

        # As in the original simulation, unsuccessful packets contribute 0
        # to the average throughput across all transmitted packet trials.
        stats["throughput_samples"].append(
            result["rate_kbps"] if result["simulated_rx"] else 0.0
        )

        if result["simulated_rx"]:
            stats["latencies"].append(result["latency_ms"])

        pending_simulation[mode][(direction, packet)].append(result)

        output_writer.writerow({
            "Host_Timestamp": timestamp,
            "Direction": direction,
            "Packet": packet,
            "Mode": mode,
            "Distance_m": DISTANCE_M,
            "Path_Loss_dB": round(model["path_loss_db"], 3),
            "Beamforming_Gain_dBi": round(model["bf_gain_dbi"], 3),
            "SNR_dB": round(result["snr_db"], 3),
            "BLER_pct": round(result["bler_pct"], 3),
            "Simulated_RX": int(result["simulated_rx"]),
            "Simulated_Throughput_kbps": round(result["rate_kbps"], 3),
            "Simulated_Latency_ms": (
                round(result["latency_ms"], 3)
                if result["latency_ms"] is not None else ""
            ),
            "Actual_RX_Matched": ""
        })

    output_file.flush()


def process_csv_event(row):
    global rx_count, actual_rx_bytes, actual_data_bytes
    global actual_matched

    direction = row.get("Direction", "").strip()
    event = row.get("Event", "").strip().upper()
    packet = row.get("Packet", "")
    timestamp = row.get("Timestamp", "")

    if direction not in TARGET_DIRECTIONS or event not in ("TX", "RX"):
        return

    packet_size = int(float(row.get("Packet_Bytes") or 0))
    data_size = int(float(row.get("DATA_Bytes") or 0))

    # Monitor.py records latency on whichever event completes its match.
    latency_text = row.get("Latency_ms", "").strip()
    if latency_text:
        try:
            latency = float(latency_text)
            if latency >= 0:
                actual_latencies.append(latency)
        except ValueError:
            pass

    key = (direction, packet)

    if event == "TX":
        # Handle the uncommon case where the host logger observed RX
        # before TX. Monitor.py itself also supports this ordering.
        rx_was_pending = bool(pending_actual_rx[key])
        if rx_was_pending:
            pending_actual_rx[key].popleft()
            actual_matched += 1
        else:
            pending_actual_tx[key].append(timestamp)

        record_simulation_for_tx(timestamp, direction, packet)

        # If the RX event was already observed, associate it with the
        # simulation trial just created for this TX packet.
        if rx_was_pending:
            for item in SCENARIOS:
                mode = item["mode"]
                if pending_simulation[mode][key]:
                    pending_simulation[mode][key].popleft()

    elif event == "RX":
        rx_count += 1
        actual_rx_bytes += packet_size
        actual_data_bytes += data_size

        if pending_actual_tx[key]:
            pending_actual_tx[key].popleft()
            actual_matched += 1
            actual_match = 1

            # Associate this actual RX with the simulated outcomes
            # generated for the corresponding TX packet.
            for item in SCENARIOS:
                mode = item["mode"]
                if pending_simulation[mode][key]:
                    pending_simulation[mode][key].popleft()
        else:
            pending_actual_rx[key].append(timestamp)
            actual_match = 0

        # Append an actual RX observation to the comparison log.
        # This row does not overwrite the per-TX simulated trial.
        output_writer.writerow({
            "Host_Timestamp": timestamp,
            "Direction": direction,
            "Packet": packet,
            "Mode": "ACTUAL_HC12_RX",
            "Distance_m": "",
            "Path_Loss_dB": "",
            "Beamforming_Gain_dBi": "",
            "SNR_dB": "",
            "BLER_pct": "",
            "Simulated_RX": "",
            "Simulated_Throughput_kbps": "",
            "Simulated_Latency_ms": "",
            "Actual_RX_Matched": actual_match
        })
        output_file.flush()


def show_report():
    elapsed = max(time.perf_counter() - start_time, 1e-9)
    actual_pdr = (
        actual_matched / tx_count * 100.0 if tx_count else 0.0
    )
    actual_throughput = actual_rx_bytes / elapsed
    actual_goodput = actual_data_bytes / elapsed
    actual_latency = (
        statistics.mean(actual_latencies) if actual_latencies else 0.0
    )
    actual_jitter = (
        statistics.mean(
            abs(actual_latencies[i] - actual_latencies[i - 1])
            for i in range(1, len(actual_latencies))
        )
        if len(actual_latencies) > 1 else 0.0
    )

    print("\n" + "=" * 100)
    print("                 HARDWARE HC-12 vs PROPOSED 5G/6G MONITOR")
    print("=" * 100)
    print("Monitoring directions      : NODE1_TO_NODE2, NODE2_TO_NODE1")
    print(f"Simulation distance        : {DISTANCE_M} m")
    print(f"Elapsed time               : {elapsed:.2f} s")
    print("-" * 100)
    print("ACTUAL HC-12 SERIAL RESULTS")
    print(f"TX packets                 : {tx_count}")
    print(f"RX packets                 : {rx_count}")
    print(f"Matched TX/RX packets      : {actual_matched}")
    print(f"Actual PDR                 : {actual_pdr:.2f} %")
    print(f"Actual throughput          : {actual_throughput:.2f} bytes/s")
    print(f"Actual goodput             : {actual_goodput:.2f} bytes/s")
    print(f"Host-observed mean latency : {actual_latency:.3f} ms")
    print(f"Mean delay variation       : {actual_jitter:.3f} ms")
    print("-" * 100)
    print("SIMULATED RESULTS FOR THE SAME TRANSMITTED MESSAGES")
    print(
        f"{'Mode':<22} {'Sim PDR':>10} {'Loss':>10} "
        f"{'Tput kbps':>12} {'Latency ms':>12} {'Jitter ms':>12} {'Mean SNR':>10}"
    )

    for item in SCENARIOS:
        mode = item["mode"]
        stats = sim_stats[mode]
        trials = stats["trials"]
        pdr = stats["successes"] / trials * 100.0 if trials else 0.0
        loss = 100.0 - pdr
        throughput = (
            statistics.mean(stats["throughput_samples"])
            if stats["throughput_samples"] else 0.0
        )
        latency = (
            statistics.mean(stats["latencies"])
            if stats["latencies"] else 0.0
        )
        jitter = (
            statistics.stdev(stats["latencies"])
            if len(stats["latencies"]) > 1 else 0.0
        )
        mean_snr = (
            statistics.mean(stats["snr_samples"])
            if stats["snr_samples"] else 0.0
        )

        print(
            f"{mode:<22} {pdr:>9.2f}% {loss:>9.2f}% "
            f"{throughput:>12.2f} {latency:>12.3f} "
            f"{jitter:>12.3f} {mean_snr:>9.2f}"
        )

    print("=" * 100)
    print("Note: HC-12 values are host-observed hardware measurements.")
    print("5G/6G values are mathematical model predictions, not real 5G/6G measurements.")
    print(f"Detailed simulation log: {OUTPUT_CSV}")


def tail_monitor_csv():
    """Live-tail Monitor.py's CSV while Monitor.py is still running."""
    print("Waiting for Monitor.py output:", INPUT_CSV.resolve())

    while not INPUT_CSV.exists():
        time.sleep(0.3)

    fieldnames = None
    pos = 0
    partial_buf = ""

    print("Connected to Monitor.py CSV stream (live mode).")
    print("Send messages between NODE 1 (COM6) and NODE 2 (COM8) in either direction.")
    print("Press CTRL+C to stop.\n")

    while True:
        try:
            current_size = INPUT_CSV.stat().st_size
        except OSError:
            time.sleep(0.2)
            continue

        # If Monitor.py was restarted and truncated the file, reset reader state
        if current_size < pos:
            pos = 0
            fieldnames = None
            partial_buf = ""

        if current_size > pos:
            with open(INPUT_CSV, "r", newline="", encoding="utf-8") as source:
                source.seek(pos)
                chunk = source.read()
                pos = source.tell()

            if chunk:
                text = partial_buf + chunk
                lines = text.splitlines(keepends=True)

                # Keep incomplete trailing line (without newline) for next poll
                if lines and not lines[-1].endswith(("\n", "\r")):
                    partial_buf = lines.pop()
                else:
                    partial_buf = ""

                for raw_line in lines:
                    clean_line = raw_line.strip()
                    if not clean_line:
                        continue

                    try:
                        parsed = next(csv.reader([clean_line]))
                    except csv.Error:
                        continue

                    if fieldnames is None:
                        fieldnames = parsed
                        continue

                    if len(parsed) != len(fieldnames):
                        continue

                    row = dict(zip(fieldnames, parsed))
                    process_csv_event(row)

        now = time.perf_counter()
        if now - globals()["last_report"] >= REPORT_INTERVAL:
            show_report()
            globals()["last_report"] = now

        time.sleep(0.1)

def main():
    open_output()
    try:
        print("\n5G/6G proposed-system monitor started.")
        print(f"It reads {INPUT_CSV.name}; it does not open serial ports.")
        print(f"Configured distance: {DISTANCE_M} m")
        tail_monitor_csv()
    except KeyboardInterrupt:
        print("\nProposed-system monitoring stopped.")
    finally:
        if output_file and not output_file.closed:
            output_file.flush()
            output_file.close()


if __name__ == "__main__":
    main()
