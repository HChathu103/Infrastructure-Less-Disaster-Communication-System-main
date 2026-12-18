# Infrastructure-Less Disaster Communication System: 5G/6G Conceptual Architecture & ESP32 Hardware Prototype

A two-part project combining a **proposed 5G/6G disaster-resilient communication architecture** (3.5 GHz hybrid beamforming, 6G RIS metasurface Virtual Line-of-Sight, and 5G NR-Sidelink PC5 D2D) with a **practical ESP32 + HC-12 (433.4 MHz) hardware demonstration prototype** and a **separate Python telemetry analyzer** for reporting host-observed TX-to-RX message delay (not round-trip time), delay variation, packet delivery, and application throughput/goodput.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Proposed Solution: 5G/6G Disaster Communication Architecture](#proposed-solution-5g6g-disaster-communication-architecture)
- [Implemented Hardware Demonstration & Telemetry System](#implemented-hardware-demonstration--telemetry-system)
- [Architecture Diagrams](#architecture-diagrams)
  - [1. Proposed 5G/6G System Architecture](#1-proposed-5g6g-system-architecture)
  - [2. Implemented ESP32 + HC-12 & Python Telemetry Architecture](#2-implemented-esp32--hc-12--python-telemetry-architecture)
- [Proposed vs. Implemented System Comparison](#proposed-vs-implemented-system-comparison)
- [Repository Structure](#repository-structure)
- [Hardware Setup & Wiring](#hardware-setup--wiring)
- [Workflow: Arduino IDE Flashing & VS Code Python Monitoring](#workflow-arduino-ide-flashing--vs-code-python-monitoring)
- [Measured Communication Characteristics](#measured-communication-characteristics)
- [Key Engineering Notes & Limitations](#key-engineering-notes--limitations)
- [Live Dashboard](#live-dashboard)


---

## Project Overview

During natural disasters or emergencies, cellular base stations and backhaul/internet links can fail or become unavailable. Without centralized infrastructure, standard omnidirectional transmissions suffer severe attenuation over long distances and obstacles.

This repository presents:
1. **Proposed Solution (Conceptual):** A long-range, infrastructure-less disaster communication framework using **5G Digital & Geometrical Hybrid Beamforming** at **3.5 GHz (Sub-6 GHz)**, **6G Reconfigurable Intelligent Surfaces (RIS)** to bypass terrain/building blockages via **Virtual Line-of-Sight (V-LoS)**, and **5G NR-Sidelink (PC5)** for direct **Device-to-Device (D2D)** exchange of text messages and voice clips.
2. **Implemented Prototype (Bench / Field Demonstration):** A low-cost **ESP32 + HC-12 (433.4 MHz, 9600 bps UART)** prototype with an **embedded HTTP Web UI** (`192.168.4.1`) supporting per-node conversation threads, text messages, chunked voice clips, and video/file metadata, paired with Python serial telemetry and comparison tools.

---

## Proposed Solution: 5G/6G Disaster Communication Architecture

Conventional omnidirectional radios radiate energy equally in all directions, resulting in high **Free Space Path Loss (FSPL)** and rapid signal drop-off over distance or around obstructions. The proposed architecture addresses these challenges across three layers:

### 1. 5G Digital & Geometrical Hybrid Beamforming (3.5 GHz Sub-6 GHz)
- Operates in the **3.5 GHz Sub-6 GHz** band using a **Non-Linear Dipole Antenna Array**.
- Combines digital and geometrical beamforming techniques and adapts antenna element **phase delays** using a **Least Mean Squares (LMS) algorithm**.
- Focuses RF energy into a narrow, high-gain **directional beam** (conceptual target gain range of **+10 dBi to +32 dBi**) toward the intended receiver rather than wasting power across non-target directions, extending communication range in disaster zones.

### 2. 6G Reconfigurable Intelligent Surface — RIS (Overcoming Obstacles)
- Terrain ridges, hills, or collapsed/tall buildings can block a direct directional link (**Line-of-Sight / LoS blockage**).
- A **6G RIS Metasurface** deployed at an elevated vantage point dynamically adjusts the **phase shift** of incident elements to reflect and steer the incoming beam around the obstacle, establishing a **Virtual Line-of-Sight (V-LoS)** path to the receiver.

### 3. 5G NR-Sidelink (PC5 Interface) — Device-to-Device (D2D)
- Instead of routing traffic through cellular towers or a core network, **5G NR-Sidelink (PC5)** enables direct **node-to-node (D2D)** communication between user/rescue devices.
- Supports direct exchange of text messages and voice clips without centralized network infrastructure, targeting low-latency direct links (conceptual reference around **~70 ms – 74 ms** under sidelink operation).

---

## Implemented Hardware Demonstration & Telemetry System

Because full 3.5 GHz hybrid beamforming arrays, active 6G RIS metasurfaces, and 5G PC5 hardware are outside a standard bench-top build, an **ESP32 + HC-12 (433.4 MHz)** prototype demonstrates the **end-to-end messaging workflow and quantitative link telemetry** at low cost:

- **Embedded Web UI & Wi-Fi AP:** Each ESP32 hosts a local Wi-Fi Access Point (`192.168.4.1`) serving a browser UI with a searchable node directory, separate per-node conversation threads, unread badges, text messaging, short chunked voice recording, and video/file preview with RF airtime estimation and metadata notifications.
- **HC-12 RF Packet Layer:** Outgoing packets follow the ASCII frame `TO:<node>|FROM:<node>|TYPE:<type>|DATA:<payload>` sent over `Serial1` (`9600 bps`) through HC-12 transceivers on **433.4 MHz** (GFSK). Because HC-12 operates on a single shared channel, the RF link is **half-duplex (bi-directional)**.
- **Decoupled Telemetry & Measurement:** The ESP32 firmware emits `TX -> <packet>` and `RX <- <packet>` lines over USB `Serial` (`115200` baud). [`telemetry/Monitor.py`](telemetry/Monitor.py) reads two configured COM ports, matches TX/RX events by exact packet text, and writes host-observed delay, packet delivery, throughput, and goodput data to [`telemetry/prototypedata.csv`](telemetry/prototypedata.csv). Direction labels are based on the configured COM-port-to-node mapping; the measured delay is host-observed TX-to-RX time, not an RF-only or round-trip measurement.
- **Tooling Separation:**
  - **Arduino IDE** is used to compile and flash firmware to the ESP32 boards.
  - **VS Code** runs [`telemetry/Monitor.py`](telemetry/Monitor.py) to collect telemetry, [`telemetry/proposedsystem.py`](telemetry/proposedsystem.py) to generate the 5G/6G comparison model, and [`telemetry/livedashboard.py`](telemetry/livedashboard.py) to visualize both datasets.

---

## Architecture Diagrams

### 1. Proposed 5G/6G System Architecture

```text
+-----------------------------------------------------------------------------+
|                    PROPOSED 5G / 6G DISASTER ARCHITECTURE                  |
+-----------------------------------------------------------------------------+

  [Disaster Field Node A]                              [Disaster Field Node B]
  (Text / Voice Clips)                                 (Text / Voice Clips)
           |                                                      ^
           v                                                      |
  +------------------+                                   +------------------+
  | 5G NR-Sidelink   |                                   | 5G NR-Sidelink   |
  | (PC5 D2D Link)   |                                   | (PC5 D2D Link)   |
  +------------------+                                   +------------------+
           |                                                      ^
           v                                                      |
  +------------------+                                   +------------------+
  | 3.5 GHz Hybrid   |                                   | Directional      |
  | Beamforming TX   |                                   | Receiver         |
  | (Non-Linear      |                                   |                  |
  | Dipole Array +   |                                   |                  |
  | LMS Phase Ctrl,  |                                   |                  |
  | +10 to +32 dBi)  |                                   |                  |
  +------------------+                                   +------------------+
           |                                                      ^
           |  Directional Beam (Blocked by LoS Obstacle)          | Reflected Beam
           v                                                      | (V-LoS Path)
    ~~ [ Ridge / Building ] ~~                        +-----------------------+
           |                                           | 6G RIS Metasurface    |
           +--------( Incident Beam )----------------->| (Elevated Reflector,  |
                                                       |  Dynamic Phase Shift) |
                                                       +-----------------------+
```
### 2. Implemented & Python Telemetry Architecture
```
+-----------------------------------------------------------------------------+
|               IMPLEMENTED HARDWARE & TELEMETRY ARCHITECTURE                 |
+-----------------------------------------------------------------------------+

  [Phone / Laptop Browser]                       [Phone / Laptop Browser]
  http://192.168.4.1 (AP)                       http://192.168.4.1 (AP)
           ^  |                                            ^  |
           |  | HTTP (/send, /messages)                    |  | HTTP
           v  |                                            v  |
  +--------------------+                         +--------------------+
  |      ESP32 A       |                         |      ESP32 B       |
  |  (e.g. NODE_01)    |                         |  (e.g. NODE_02)    |
  |  WebServer + UI    |                         |  WebServer + UI    |
  +--------------------+                         +--------------------+
       |            ^                                 |            ^
       | Serial1    | Serial1                         | Serial1    | Serial1
       | (9600 bps) | (9600 bps)                      | (9600 bps) | (9600 bps)
       v            |                                 v            |
  +--------------------+  433.4 MHz GFSK RF        +--------------------+
  |    HC-12 (Node A)  | <===(Half-Duplex)=====> |    HC-12 (Node B)  |
  +--------------------+                         +--------------------+
       |
       | USB Serial (115200 baud)
       | TX -> packet / RX <- packet
       v
  COM6 (Node 1) -------------------- COM8 (Node 2)
                         |
                         v
  +--------------------------------------+
  | telemetry/Monitor.py                  |
  | - Matches exact TX/RX packet text     |
  | - Writes prototypedata.csv            |
  | - Reports delay, jitter, PDR, loss    |
  +--------------------------------------+
                         |
                         v
  +--------------------------------------+      +---------------------------------+
  | telemetry/proposedsystem.py           |      | telemetry/livedashboard.py      |
  | - Reads prototypedata.csv             |      | - Reads both CSV data sources   |
  | - Writes 5g6g_performance_log.csv     |      | - Serves comparison charts      |
  +--------------------------------------+      +---------------------------------+
```
## PROPOSED VS. IMPLEMENTED SYSTEM COMPARISON
| Aspect | Proposed 5G / 6G Architecture | Implemented Hardware Prototype |
| :--- | :--- | :--- |
| **Frequency & PHY** | 3.5 GHz Sub-6 GHz Hybrid Beamforming + 6G RIS | 433.4 MHz HC-12 (Narrowband GFSK, 9600 bps UART) |
| **Antenna / Propagation** | Non-linear dipole array (+10 to +32 dBi), LMS phase control, RIS V-LoS reflection | Whip/spring antenna on HC-12; half-duplex point-to-point / multi-node RF |
| **Link / Network Model** | 5G NR-Sidelink (PC5) direct D2D without towers/core | ESP32 soft-AP Web UI + `TO:/FROM:/TYPE:/DATA:` framing |
| **Payload Types** | Text messages and voice clips | Text (`TXT`), chunked base64 audio (`AUD`), and video/file metadata (`VID_META`) |
| **Practical Data Rate** | High-capacity sidelink / beamforming link | ~960 B/s raw UART ceiling (~700–960 B/s practical with framing & pacing) |
| **Purpose** | Conceptual disaster-response network architecture | Low-cost functional demonstration & empirical latency/loss/throughput measurement |

## REPOSITORY STRUCTURE
```
├── README.md
├── firmware/
│   ├── Node_1/
│   │   └── Node_1.ino         # Node 1 Arduino code with UI
│   └── Node_2/
│       └── Node_2.ino         # Node 2 Arduino code with UI
├── telemetry/
│   ├── Monitor.py              # Two-port HC-12 serial monitor
│   ├── proposedsystem.py       # 5G/6G comparison simulation
│   ├── livedashboard.py        # Local web dashboard
│   ├── prototypedata.csv       # Hardware telemetry generated by Monitor.py
│   └── 5g6g_performance_log.csv # 5G/6G simulation log
└── Images/
```
## HARDWARE SETUP & WIRING

ESP32 to HC-12 Connections:
- HC-12 VCC: 3.3V or 5V .
- HC-12 GND: Common GND with ESP32.
- HC-12 TXD: ESP32 RX_PIN (e.g., GPIO 19 in the reference config).
- HC-12 RXD: ESP32 TX_PIN (e.g., GPIO 18 in the reference config).
![Hardware Diagram](Image/Hardware_Diagram.png)
Node Configuration in Firmware:
Set a unique node identity and Wi-Fi SSID per ESP32 board before flashing:
- MY_NODE_ID (e.g., "NODE_01", "NODE_02")
- AP_SSID (e.g., "Mesh_Node01", "Mesh_Node02")
- AP_PASS (e.g., "12345678")

Hardware Diagram : (Image/Hardware_Diagram.png)

## WORKFLOW: ARDUINO IDE FLASHING & VS CODE PYTHON MONITORING

1. Flash Firmware via Arduino IDE:
   - Open the ESP32 .ino sketch in Arduino IDE.
   - Set MY_NODE_ID and AP_SSID for the target board, select the board and COM port, and click Upload.
   - Repeat for the second ESP32 node with its own MY_NODE_ID and AP_SSID.

2. Connect to the Web UI:
   - Join the ESP32 Wi-Fi AP (e.g. Mesh_Node01) and open http://192.168.4.1.

3. Avoid COM Port Conflicts:
   - Close the Arduino IDE Serial Monitors before starting [`telemetry/Monitor.py`](telemetry/Monitor.py). Only one application can own each COM port.
   - The monitor prints each port connection attempt and retries failed connections every 2 seconds. If a node does not connect, verify its COM-port assignment and close any other app using that port.

4. Run the Telemetry Analyzer:
   - Install the serial dependency:
     ```powershell
     py -m pip install pyserial
     ```
   - Edit `NODE1_PORT` and `NODE2_PORT` in [`telemetry/Monitor.py`](telemetry/Monitor.py) to match the two ESP32 USB COM ports (the defaults are `COM6` and `COM8`).
   - From the repository root, run:
     ```powershell
     py telemetry\Monitor.py
     ```
   - Send text messages through the two Web UIs. Press Ctrl+C to stop the monitor and flush [`telemetry/prototypedata.csv`](telemetry/prototypedata.csv).
   - Each Monitor.py launch creates a new CSV rather than appending to the previous run.

5. Generate the proposed-system comparison:
   - In a second terminal, run:
     ```powershell
     py telemetry\proposedsystem.py
     ```
   - It live-tails `prototypedata.csv` and creates [`telemetry/5g6g_performance_log.csv`](telemetry/5g6g_performance_log.csv), rewriting that output when it starts.
   - For every recognized TX packet, it generates a trial for each of three mathematical scenarios at a configured distance of 600 m. The simulation uses a fixed random seed, so the modeled outcomes are reproducible; they are not measurements from real 5G/6G equipment.


## MEASURED COMMUNICATION CHARACTERISTICS

When [`telemetry/Monitor.py`](telemetry/Monitor.py) processes `TX -> ...` and `RX <- ...` lines from the ESP32 over USB serial, it reports:

- **Host-observed delay (ms):** Time between the host observing a matching TX and RX event for the same packet text. It includes serial/host scheduling and is not a direct RF propagation delay or round-trip time.
- **Hardware delay variation (jitter):** Mean absolute difference between consecutive valid host-observed delays. The proposed-system simulation reports sample standard deviation of its successful simulated latency samples instead.
- **Packet delivery ratio and unmatched TX:** The hardware monitor divides matched TX/RX pairs by TX events. Unmatched TX is the current unmatched count, not a timeout-based or sequence-number-based RF packet-loss measurement.
- **Application throughput:** Received complete packet bytes per elapsed second.
- **Application goodput:** Received `DATA` payload bytes per elapsed second.
- **Proposed-system results:** Modeled packet delivery, throughput, latency, SNR, and BLER are calculated from the configured propagation assumptions; they are not empirical 5G/6G measurements.


## KEY ENGINEERING NOTES & LIMITATIONS

- Half-Duplex RF Medium: HC-12 modules do not transmit and receive simultaneously on the same channel; concurrent transmissions can collide and increase packet loss or retries.
- No Native RF RSSI/SNR in UART Telemetry: Standard HC-12 modules do not output RSSI or SNR values over UART, so link quality in this setup is evaluated empirically via host-observed delay, delay variation, packet delivery ratio, loss, throughput, and goodput.
- Bandwidth Constraints for Media: At 9600 bps UART (~960 B/s raw ceiling), short text packets transfer quickly, voice clips must be kept brief and split into chunks, and video files are sent as local previews with airtime estimates and metadata packets rather than full raw video streams.
- Plain HTTP Browser Microphone Restrictions: Browsers may block navigator.mediaDevices.getUserMedia over non-HTTPS origins (http://192.168.4.1) unless configured for local testing.

## LIVE DASHBOARD

The `telemetry/livedashboard.py` local web dashboard reads hardware serial events from `telemetry/prototypedata.csv` and simulated 5G/6G results from `telemetry/5g6g_performance_log.csv`.

### Open the dashboard on another device on the same network

1. Connect the computer running the dashboard and the other device (phone, tablet, or computer) to the same Wi-Fi network or LAN.
2. From the repository root on the computer, start the dashboard:
   ```powershell
   py telemetry\livedashboard.py
   ```
   If `py` is not available, use `python telemetry\livedashboard.py`.
   Start [`telemetry/Monitor.py`](telemetry/Monitor.py) and [`telemetry/proposedsystem.py`](telemetry/proposedsystem.py) first if live hardware and proposed-system readings are required.
3. On the dashboard computer, run `ipconfig` and note its **IPv4 Address** for the Wi-Fi or Ethernet adapter connected to that network (for example, `192.168.1.25`).
4. On the other device, open `http://192.168.1.25:8000`, replacing the example IP with the computer's IPv4 address. Do not use `0.0.0.0` in the browser.

The dashboard server listens on port `8000` on the computer's network interfaces. If Windows Firewall prompts you, allow Python on **Private networks**. If the page cannot be reached, check that both devices are on the same network and that the firewall allows inbound TCP traffic on port `8000` for the Private profile. Keep the computer awake and the dashboard process running while viewing it. This exposes the dashboard to devices on the local network; do not create a public port-forward to the internet.

- The dashboard refreshes every 3 seconds, keeps the newest 50 hardware events visible, and adds chart points only when the plotted metrics change. Its hardware and simulation metrics are cumulative over the CSV data, so a perfectly flat PDR line can be expected when every packet succeeds.
- TX and RX packet totals count serial rows marked `TX` or `RX` independently of the direction label. `Monitor.py` matches packets after normalizing header spacing and case; `proposedsystem.py` and the dashboard pair by exact packet text. Packets include their `FROM` and `TO` endpoints, so a COM-port direction-label mismatch does not prevent matching. Direction labels still depend on the configured COM-port-to-node mapping.
- Non-finite numeric values in telemetry CSV files are treated as zero so they do not prevent dashboard data from loading.
- If the dashboard API encounters an error, the page displays the error instead of failing while reading unavailable metrics.
- The dashboard loads Chart.js from jsDelivr, so the browser needs internet access to load the charting library even when the dashboard itself is served locally.
