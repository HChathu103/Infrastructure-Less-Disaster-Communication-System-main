
import serial
import threading
import time
import csv
import re
from collections import defaultdict, deque
from pathlib import Path

# ==========================================
# CONFIGURATION
# ==========================================

NODE1_PORT = "COM6"
NODE2_PORT = "COM8"

BAUD_RATE = 115200
REPORT_INTERVAL = 2

CSV_FILENAME = Path(__file__).resolve().with_name("prototypedata.csv")

# ==========================================
# GLOBAL VARIABLES
# ==========================================

tx_count = 0
rx_count = 0
matched_count = 0

tx_bytes = 0
rx_bytes = 0

rx_data_bytes = 0

total_latency = 0.0
latencies = []

rx_interarrival_times = []
previous_rx_time = None

delay_variations = []
previous_delay = None

start_time = time.perf_counter()

lock = threading.Lock()
stop_event = threading.Event()

# Store unmatched packets for matching
pending_tx = defaultdict(deque)
pending_rx = defaultdict(deque)

# ==========================================
# CSV FILE
# ==========================================

csv_file = open(
    CSV_FILENAME,
    "w",
    newline="",
    encoding="utf-8"
)

writer = csv.writer(csv_file)

writer.writerow([
    "Timestamp",
    "Direction",
    "Event",
    "Packet",
    "Packet_Bytes",
    "DATA",
    "DATA_Bytes",
    "Latency_ms"
])

# ==========================================
# EXTRACT DATA FIELD
# ==========================================

def extract_data(packet):

    match = re.search(r"(?:^|\|)DATA:(.*)$", packet)

    if match:
        return match.group(1).strip()

    return ""


# ==========================================
# PACKET PROCESSING
# ==========================================

def process_packet(port_name, line):

    global tx_count, rx_count
    global matched_count
    global tx_bytes, rx_bytes
    global rx_data_bytes
    global total_latency
    global previous_rx_time
    global previous_delay

    now = time.perf_counter()

    timestamp = time.strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    # Identify TX and RX events

    if "TX -> " in line:

        event = "TX"
        packet = line.split("TX -> ", 1)[1].strip()

    elif "RX <- " in line:

        event = "RX"
        packet = line.split("RX <- ", 1)[1].strip()

    else:
        return

    # ======================================
    # DETERMINE COMMUNICATION DIRECTION
    # ======================================

    if port_name == "NODE1" and event == "TX":

        direction = "NODE1_TO_NODE2"

    elif port_name == "NODE2" and event == "RX":

        direction = "NODE1_TO_NODE2"

    elif port_name == "NODE2" and event == "TX":

        direction = "NODE2_TO_NODE1"

    elif port_name == "NODE1" and event == "RX":

        direction = "NODE2_TO_NODE1"

    else:
        return

    data = extract_data(packet)

    packet_size = len(packet.encode("utf-8"))
    data_size = len(data.encode("utf-8"))

    latency = ""

    # ======================================
    # UPDATE PERFORMANCE VALUES
    # ======================================

    with lock:

        if event == "TX":

            tx_count += 1
            tx_bytes += packet_size

            # The packet contains its own FROM/TO fields. Use it as the
            # identity so a COM-port direction label cannot prevent a match.
            key = packet

            if pending_rx[key]:

                rx_time = pending_rx[key].popleft()

                matched_count += 1

                # Negative values indicate that the
                # host observed RX before TX.
                # Such values are not valid latency estimates.

                delay = (rx_time - now) * 1000

                if delay >= 0:

                    latency = delay
                    latencies.append(delay)

                    total_latency += delay

                    if previous_delay is not None:

                        variation = abs(
                            delay - previous_delay
                        )

                        delay_variations.append(variation)

                    previous_delay = delay

            else:

                pending_tx[key].append(now)

        else:

            rx_count += 1
            rx_bytes += packet_size
            rx_data_bytes += data_size

            # RX inter-arrival time

            if previous_rx_time is not None:

                interval = (now - previous_rx_time) * 1000

                rx_interarrival_times.append(interval)

            previous_rx_time = now

            key = packet

            if pending_tx[key]:

                tx_time = pending_tx[key].popleft()

                matched_count += 1

                delay = (now - tx_time) * 1000

                if delay >= 0:

                    latency = delay
                    latencies.append(delay)

                    total_latency += delay

                    # Mean delay variation (jitter estimate)

                    if previous_delay is not None:

                        variation = abs(
                            delay - previous_delay
                        )

                        delay_variations.append(variation)

                    previous_delay = delay

            else:

                pending_rx[key].append(now)

        # ==================================
        # SAVE EVENT TO CSV
        # ==================================

        writer.writerow([
            timestamp,
            direction,
            event,
            packet,
            packet_size,
            data,
            data_size,
            latency
        ])

        csv_file.flush()

        print(
            f"[{event}] {direction} | "
            f"TX: {tx_count} | "
            f"RX: {rx_count} | "
            f"Matched: {matched_count}"
        )


# ==========================================
# SERIAL MONITORING THREAD
# ==========================================

def monitor_serial(port, name):

    ser = None

    try:

        ser = serial.Serial(
            port,
            BAUD_RATE,
            timeout=0.2
        )

        print(f"{name} connected on {port}")

        # Allow ESP32 time to restart after serial opening

        time.sleep(2)

        while not stop_event.is_set():

            raw = ser.readline()

            if raw:

                line = raw.decode(
                    "utf-8",
                    errors="replace"
                ).strip()

                if line:

                    process_packet(name, line)

    except serial.SerialException as error:

        print(f"{name} connection error: {error}")

    except Exception as error:

        print(f"{name} monitoring error: {error}")

    finally:

        if ser and ser.is_open:
            ser.close()


# ==========================================
# LIVE PERFORMANCE REPORT
# ==========================================

def show_statistics():

    while not stop_event.is_set():

        time.sleep(REPORT_INTERVAL)

        with lock:

            elapsed = time.perf_counter() - start_time

            # Approximate packet delivery ratio

            pdr = (
                matched_count / tx_count * 100
                if tx_count else 0
            )

            # Approximate unmatched TX packets

            unmatched_tx = max(
                0,
                tx_count - matched_count
            )

            # Average host-observed delay

            avg_latency = (
                total_latency / len(latencies)
                if latencies else 0
            )

            minimum_latency = (
                min(latencies) if latencies else 0
            )

            maximum_latency = (
                max(latencies) if latencies else 0
            )

            # Application throughput:
            # Complete received packet bytes per second

            throughput = (
                rx_bytes / elapsed
                if elapsed > 0 else 0
            )

            # Application goodput:
            # DATA payload bytes per second

            goodput = (
                rx_data_bytes / elapsed
                if elapsed > 0 else 0
            )

            # RX packet rate

            rx_packet_rate = (
                rx_count / elapsed
                if elapsed > 0 else 0
            )

            # Mean delay variation (jitter estimate)

            mean_jitter = (
                sum(delay_variations) / len(delay_variations)
                if delay_variations else 0
            )

            # Average RX inter-arrival time

            avg_interarrival = (
                sum(rx_interarrival_times) /
                len(rx_interarrival_times)
                if rx_interarrival_times else 0
            )

            print("\n" + "=" * 58)
            print("          HC-12 COMMUNICATION MONITOR")
            print("=" * 58)

            print(f"Elapsed time                 : {elapsed:.2f} s")

            print("-" * 58)
            print("PACKET STATISTICS")

            print(f"TX packets                   : {tx_count}")
            print(f"RX accepted application pkts : {rx_count}")
            print(f"Matched TX/RX packets        : {matched_count}")
            print(f"Approx. unmatched TX packets : {unmatched_tx}")

            print("-" * 58)
            print("PACKET DELIVERY")

            print(f"Approx. packet delivery ratio: {pdr:.2f} %")
            print(f"RX packet rate               : {rx_packet_rate:.2f} packets/s")

            print("-" * 58)
            print("THROUGHPUT AND GOODPUT")

            print(f"Application throughput       : {throughput:.2f} bytes/s")
            print(f"Application goodput (DATA)   : {goodput:.2f} bytes/s")

            print(f"Received packet bytes        : {rx_bytes} bytes")
            print(f"Received DATA bytes          : {rx_data_bytes} bytes")

            print("-" * 58)
            print("DELAY AND TIMING")

            print(f"Host-observed mean delay     : {avg_latency:.3f} ms")
            print(f"Minimum delay                : {minimum_latency:.3f} ms")
            print(f"Maximum delay                : {maximum_latency:.3f} ms")

            print(f"Mean delay variation (jitter): {mean_jitter:.3f} ms")
            print(f"RX inter-arrival time        : {avg_interarrival:.3f} ms")

            print("=" * 58)


# ==========================================
# MAIN PROGRAM
# ==========================================

thread1 = threading.Thread(
    target=monitor_serial,
    args=(NODE1_PORT, "NODE1"),
    daemon=True
)

thread2 = threading.Thread(
    target=monitor_serial,
    args=(NODE2_PORT, "NODE2"),
    daemon=True
)

stats_thread = threading.Thread(
    target=show_statistics,
    daemon=True
)

thread1.start()
thread2.start()
stats_thread.start()

print("\nHC-12 monitoring started.")
print("Press CTRL+C to stop.\n")

try:

    while True:
        time.sleep(1)

except KeyboardInterrupt:

    print("\nMonitoring stopped.")

    stop_event.set()

    time.sleep(0.5)

    with lock:
        csv_file.flush()
        csv_file.close()

    print(f"Communication data saved to {CSV_FILENAME}")
