import socket
import struct
import threading
import time

from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.utils import escape_markup

KV = """
<RootWidget>:
    orientation: 'vertical'
    padding: dp(16)
    spacing: dp(12)
    canvas.before:
        Color:
            rgba: 0, 0, 0, 1  # Black background
        Rectangle:
            pos: self.pos
            size: self.size

    # ─────────────── Input Fields ───────────────
    GridLayout:
        cols: 2
        size_hint_y: None
        height: self.minimum_height
        row_default_height: dp(40)
        row_force_default: True
        spacing: dp(8)

        Label:
            text: "Server IP/Hostname:"
            halign: 'right'
            valign: 'middle'
            size_hint_x: None
            width: dp(140)
            text_size: self.size
            color: 1, 1, 1, 1

        TextInput:
            id: host_input
            text: "::1"
            multiline: False
            size_hint_y: None
            height: dp(32)
            padding: dp(6), dp(8)
            font_size: '13sp'
            background_normal: ''
            background_active: ''
            background_color: .15, .15, .15, 1
            foreground_color: 1, 1, 1, 1
            cursor_color: 1, 1, 1, 1

        Label:
            text: "Port:"
            halign: 'right'
            valign: 'middle'
            size_hint_x: None
            width: dp(140)
            text_size: self.size
            color: 1, 1, 1, 1

        TextInput:
            id: port_input
            text: "9000"
            multiline: False
            size_hint_y: None
            height: dp(32)
            padding: dp(6), dp(8)
            font_size: '13sp'
            background_normal: ''
            background_active: ''
            background_color: .15, .15, .15, 1
            foreground_color: 1, 1, 1, 1
            cursor_color: 1, 1, 1, 1

        Label:
            text: "Packets:"
            halign: 'right'
            valign: 'middle'
            size_hint_x: None
            width: dp(140)
            text_size: self.size
            color: 1, 1, 1, 1

        TextInput:
            id: packet_input
            text: "5"
            multiline: False
            size_hint_y: None
            height: dp(32)
            padding: dp(6), dp(8)
            font_size: '13sp'
            background_normal: ''
            background_active: ''
            background_color: .15, .15, .15, 1
            foreground_color: 1, 1, 1, 1
            cursor_color: 1, 1, 1, 1

        Label:
            text: "Interval (s):"
            halign: 'right'
            valign: 'middle'
            size_hint_x: None
            width: dp(140)
            text_size: self.size
            color: 1, 1, 1, 1

        TextInput:
            id: interval_input
            text: "1.0"
            multiline: False
            size_hint_y: None
            height: dp(32)
            padding: dp(6), dp(8)
            font_size: '13sp'
            background_normal: ''
            background_active: ''
            background_color: .15, .15, .15, 1
            foreground_color: 1, 1, 1, 1
            cursor_color: 1, 1, 1, 1

    # ─────────────── Start Button ───────────────
    Button:
        id: toggle_btn
        text: "▶ Start Test"
        size_hint: None, None
        size: dp(180), dp(40)
        pos_hint: {"center_x": 0.5}
        font_size: '14sp'
        bold: True
        background_color: 0.2, 0.4, 0.8, 1
        color: 1, 1, 1, 1
        on_press: root.toggle_client()

    # ─────────────── Console Output ───────────────
    BoxLayout:
        orientation: 'vertical'
        size_hint_y: 1
        padding: dp(4)
        canvas.before:
            Color:
                rgba: 0.05, 0.05, 0.05, 1
            Rectangle:
                pos: self.pos
                size: self.size

        ScrollView:
            id: scrollview
            bar_width: dp(8)
            do_scroll_x: False
            do_scroll_y: True

            Label:
                id: console_output
                text: root.console_text
                font_name: 'Roboto'
                font_size: '13sp'
                markup: True
                size_hint_y: None
                text_size: self.width, None
                height: self.texture_size[1]
                valign: 'top'
                halign: 'left'

"""


class Separator(Widget):
    pass


class RootWidget(BoxLayout):
    server = StringProperty("::1")
    port = StringProperty("9000")
    packets = StringProperty("5")
    interval = StringProperty("1.0")
    stop_event = threading.Event()
    console_text = StringProperty("")

    def toggle_client(self):
        btn = self.ids.toggle_btn
        if btn.text.startswith("▶"):
            self.stop_event.clear()
            btn.text = "■ Stop Test"
            self.console_text = ""
            threading.Thread(target=self.run_client, daemon=True).start()
        else:
            self.stop_event.set()
            btn.text = "▶ Start Test"

    def log(self, msg, tag="auto"):
        def do_log(dt):
            # Auto-tag detection if not manually provided
            if tag == "auto":
                if msg.startswith("[✓]"):
                    tag_ = "success"
                elif msg.startswith("[!]"):
                    tag_ = "error"
                elif msg.startswith("[Seq"):
                    tag_ = "rtt"
                elif msg.startswith("[>]"):
                    tag_ = "summary"
                elif msg.startswith("[i]"):
                    tag_ = "status"
                else:
                    tag_ = "default"
            else:
                tag_ = tag

            color_map = {
                "success": "[color=66ff66]",  # green
                "error": "[color=ff6666]",  # red
                "rtt": "[color=66ccff]",  # blue
                "latency": "[color=ffcc66]",  # orange (optional)
                "summary": "[color=66ffff]",  # cyan
                "status": "[color=ffff66]",  # yellow
                "default": "",
            }

            prefix = color_map.get(tag_, "")
            suffix = "[/color]" if prefix else ""

            safe_msg = escape_markup(msg)
            final_msg = f"{prefix}{safe_msg}{suffix}\n"

            scrollview = self.ids.scrollview
            at_bottom = scrollview.scroll_y <= 0.01

            self.console_text += final_msg

            if at_bottom:

                def scroll_to_bottom_once_layout(_dt):
                    scrollview.scroll_y = 0

                Clock.schedule_once(
                    lambda _dt: Clock.schedule_once(scroll_to_bottom_once_layout, 0), 0
                )

        Clock.schedule_once(do_log)

    def format_timestamp(self, ts):
        return (
            time.strftime("%H:%M:%S.", time.localtime(ts))
            + f"{int((ts % 1) * 1000):03d}"
        )

    def run_client(self):
        try:
            server = self.server.strip()
            port = int(self.port)
            packets = int(self.packets)
            interval = float(self.interval)
        except ValueError:
            self.log("[!] Invalid input for port, packets, or interval", "error")
            self.ids.toggle_btn.text = "▶ Start Test"
            return

        family = socket.AF_INET6 if ":" in server else socket.AF_INET
        sent = received = 0

        try:
            with socket.socket(family, socket.SOCK_STREAM) as sock:
                sock.settimeout(3.0)
                sock.connect((server, port))
                self.log(f"[✓] Connected to {server}:{port}\n", "status")

                for seq in range(1, packets + 1):
                    if self.stop_event.is_set():
                        break

                    t1 = time.time()
                    sock.sendall(struct.pack("!Id", seq, t1))
                    sent += 1

                    try:
                        data = sock.recv(20)
                        if len(data) < 20:
                            self.log(f"[Seq {seq}] Incomplete response", "error")
                            continue

                        recv_seq, t1_sent, t2_server = struct.unpack("!Idd", data)
                        t4 = time.time()
                        rtt = (t4 - t1_sent) * 1000
                        latency = (t2_server - t1_sent) * 1000

                        self.log(
                            f"[Seq {recv_seq}] Start: {self.format_timestamp(t1)} ms | End: {self.format_timestamp(t4)} ms | ",
                            "success",
                        )
                        self.log(f"RTT: {rtt:.2f} ms | ", "rtt")
                        self.log(f"Latency: {latency:.2f} ms", "latency")
                        received += 1
                    except Exception as e:
                        self.log(f"[Seq {seq}] ERROR: {e}", "error")

                    time.sleep(interval)

                loss = sent - received
                loss_pct = (loss / sent * 100) if sent else 0.0

                self.log("\n================= SUMMARY =================", "summary")
                self.log(f"  Total Packets Sent     : {sent}", "summary")
                self.log(f"  Total Packets Received : {received}", "summary")
                self.log(
                    f"  Total Loss             : {loss} ({loss_pct:.1f}%)", "summary"
                )
                self.log("===========================================", "summary")

        except Exception as e:
            self.log(f"[!] Error: {e}", "error")
        finally:
            self.ids.toggle_btn.text = "▶ Start Test"


class TCPEchoApp(App):
    def build(self):
        Builder.load_string(KV)
        return RootWidget()


if __name__ == "__main__":
    TCPEchoApp().run()
