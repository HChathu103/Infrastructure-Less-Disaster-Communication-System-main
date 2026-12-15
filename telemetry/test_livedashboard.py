import threading
import unittest
from unittest.mock import Mock, patch

from telemetry import Monitor
from telemetry.livedashboard import calculate_actual_metrics


class CalculateActualMetricsTests(unittest.TestCase):
    def test_matches_packet_when_direction_labels_differ(self):
        packet = "TO:NODE_01|FROM:NODE_02|TYPE:TXT|DATA:hello"
        rows = [
            {
                "Timestamp": "2026-12-15 12:00:00",
                "Direction": "NODE2_TO_NODE1",
                "Event": "TX",
                "Packet": packet,
            },
            {
                "Timestamp": "2026-12-15 12:00:01",
                "Direction": "NODE1_TO_NODE2",
                "Event": "RX",
                "Packet": packet,
                "Packet_Bytes": "48",
                "DATA_Bytes": "5",
            },
        ]

        metrics = calculate_actual_metrics(rows)

        self.assertEqual(metrics["tx_packets"], 1)
        self.assertEqual(metrics["rx_packets"], 1)
        self.assertEqual(metrics["matched_packets"], 1)
        self.assertEqual(metrics["unmatched_tx"], 0)
        self.assertEqual(metrics["pdr_pct"], 100.0)


class MonitorEventTests(unittest.TestCase):
    def setUp(self):
        Monitor.tx_count = 0
        Monitor.rx_count = 0
        Monitor.matched_count = 0
        Monitor.tx_bytes = 0
        Monitor.rx_bytes = 0
        Monitor.rx_data_bytes = 0
        Monitor.total_latency = 0.0
        Monitor.latencies.clear()
        Monitor.rx_interarrival_times.clear()
        Monitor.delay_variations.clear()
        Monitor.previous_rx_time = None
        Monitor.previous_delay = None
        Monitor.pending_tx.clear()
        Monitor.pending_rx.clear()
        Monitor.writer = Mock()
        Monitor.csv_file = Mock()

    def test_counts_tx_and_rx_for_both_node_directions(self):
        node1_packet = "TO:NODE_02|FROM:NODE_01|TYPE:TXT|DATA:from-node-1"
        node2_packet = "TO:NODE_01|FROM:NODE_02|TYPE:TXT|DATA:from-node-2"

        with patch("builtins.print"):
            Monitor.process_packet("NODE1", f"TX -> {node1_packet}")
            Monitor.process_packet("NODE2", f"RX <- {node1_packet}")
            Monitor.process_packet("NODE2", f"TX -> {node2_packet}")
            Monitor.process_packet("NODE1", f"RX <- {node2_packet}")

        self.assertEqual(Monitor.tx_count, 2)
        self.assertEqual(Monitor.rx_count, 2)
        self.assertEqual(Monitor.matched_count, 2)
        self.assertEqual(
            [row.args[0][1:3] for row in Monitor.writer.writerow.call_args_list],
            [
                ["NODE1_TO_NODE2", "TX"],
                ["NODE1_TO_NODE2", "RX"],
                ["NODE2_TO_NODE1", "TX"],
                ["NODE2_TO_NODE1", "RX"],
            ],
        )

    def test_direction_uses_packet_endpoints_when_port_labels_are_reversed(self):
        packet = "TO:NODE_01|FROM:NODE_02|TYPE:TXT|DATA:from-node-2"

        with patch("builtins.print"):
            Monitor.process_packet("NODE1", f"TX -> {packet}")
            Monitor.process_packet("NODE2", f"RX <- {packet}")

        self.assertEqual(Monitor.tx_count, 1)
        self.assertEqual(Monitor.rx_count, 1)
        self.assertEqual(Monitor.matched_count, 1)
        self.assertEqual(
            [row.args[0][1:3] for row in Monitor.writer.writerow.call_args_list],
            [
                ["NODE2_TO_NODE1", "TX"],
                ["NODE2_TO_NODE1", "RX"],
            ],
        )

    def test_matches_node2_tx_with_formatted_node1_rx_packet(self):
        tx_packet = "TO:NODE_01|FROM:NODE_02|TYPE:TXT|DATA:hello"
        rx_packet = "to: NODE_01 | from: NODE_02 | type: txt | data:hello"

        with patch("builtins.print"):
            Monitor.process_packet("NODE2", f"TX -> {tx_packet}")
            Monitor.process_packet("NODE1", f"rx <- {rx_packet}")

        self.assertEqual(Monitor.tx_count, 1)
        self.assertEqual(Monitor.rx_count, 1)
        self.assertEqual(Monitor.matched_count, 1)
        self.assertEqual(
            Monitor.tx_count - Monitor.matched_count,
            0,
        )

    def test_parses_serial_event_with_prefix_and_marker_in_payload(self):
        line = "serial-prefix RX <- TO:NODE_01|FROM:NODE_02|DATA:TX -> text"

        self.assertEqual(
            Monitor.parse_serial_event(line),
            ("RX", "TO:NODE_01|FROM:NODE_02|DATA:TX -> text"),
        )

    def test_parses_rx_marker_without_spacing_and_counts_unknown_direction(self):
        packet = "TO:UNKNOWN|FROM:UNKNOWN|TYPE:TXT|DATA:hello"

        with patch("builtins.print"):
            Monitor.process_packet("UNCONFIGURED_PORT", f"RX <-{packet}")

        self.assertEqual(Monitor.rx_count, 1)
        self.assertEqual(
            Monitor.writer.writerow.call_args.args[0][1:3],
            ["UNKNOWN", "RX"],
        )


class MonitorConnectionTests(unittest.TestCase):
    def test_retries_port_after_initial_open_error(self):
        stop_event = threading.Event()
        serial_connection = Mock()
        serial_connection.is_open = True

        def stop_after_read():
            stop_event.set()
            return b""

        serial_connection.readline.side_effect = stop_after_read

        with (
            patch.object(Monitor, "stop_event", stop_event),
            patch.object(stop_event, "wait", return_value=False),
            patch.object(
                Monitor.serial,
                "Serial",
                side_effect=[
                    Monitor.serial.SerialException("port busy"),
                    serial_connection,
                ],
            ) as serial_factory,
            patch("builtins.print") as print_mock,
        ):
            Monitor.monitor_serial("COM8", "NODE2")

        self.assertEqual(serial_factory.call_count, 2)
        printed_messages = " ".join(
            call.args[0] for call in print_mock.call_args_list
        )
        self.assertIn("NODE2 connection error on COM8", printed_messages)
        self.assertIn("NODE2 connected on COM8", printed_messages)
        serial_connection.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
