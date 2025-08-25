# twamp_client_kivy.py

import os
import socket
import struct
import time
import math
import threading
from queue import Queue, Empty
from datetime import datetime

# from android.storage import primary_external_storage_path

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.switch import Switch
from kivy.uix.gridlayout import GridLayout
from kivy.clock import Clock
from kivy.utils import platform
from kivy.core.window import Window
from kivy.metrics import dp, sp

Window.clearcolor = (0, 0, 0, 1)

TWAMP_CONTROL_PORT = 862
TWAMP_MODE_UNAUTHENTICATED = 1

test_stop_event = threading.Event()
log_queue = Queue()


def format_timestamp(ts=None):
    ts = ts or time.time()
    return time.strftime("%H:%M:%S.") + f"{int((ts % 1) * 1000):03d}"


def get_ntp_time():
    ntp_epoch = 2208988800
    now = time.time()
    seconds = int(now) + ntp_epoch
    fraction = int((now - int(now)) * (2**32))
    return struct.pack("!II", seconds, fraction), now


def ntp_to_float(data):
    seconds, fraction = struct.unpack("!II", data)
    return seconds - 2208988800 + (fraction / 2**32)


def log_output(msg):
    log_queue.put(msg)


def initiate_control_session(ip, tcp_port):
    try:
        log_output("\n--- TWAMP-Control Session ---\n")
        sock = socket.create_connection((ip, tcp_port), timeout=5)
        greeting = sock.recv(48)
        if len(greeting) != 48:
            log_output("Incomplete Server-Greeting received.\n")
            sock.close()
            return False
        modes = struct.unpack("!H", greeting[0:2])[0]
        if not (modes & TWAMP_MODE_UNAUTHENTICATED):
            log_output("Server does not support unauthenticated mode.\n")
            sock.close()
            return False
        log_output("Server supports unauthenticated mode.\n")
        response = struct.pack("!H", TWAMP_MODE_UNAUTHENTICATED) + b"\x00" * 30
        sock.sendall(response)
        accept = sock.recv(48)
        accept_code = accept[0]
        if accept_code != 0:
            log_output(f"Session rejected by server. Code: {accept_code}\n")
            sock.close()
            return False
        log_output("TWAMP session accepted. Proceeding to test...\n")
        sock.close()
        return True
    except Exception as e:
        log_output(f"Control session failed: {e}\n")
        return False


def summarize_results(sent, received, rtts, delays):
    loss = sent - received
    loss_rate = (loss / sent) * 100 if sent else 0
    avg_delay = sum(delays) / len(delays) if delays else 0
    jitter = (
        math.sqrt(sum((d - avg_delay) ** 2 for d in delays) / len(delays))
        if delays
        else 0
    )
    log_output("\n--- Summary ---\n")
    log_output(f"Packets Sent: {sent}\n")
    log_output(f"Packets Received: {received}\n")
    log_output(f"Packet Loss: {loss} ({loss_rate:.1f}%)\n")
    if rtts:
        log_output(f"RTT Min: {min(rtts)*1000:.3f} ms\n")
        log_output(f"RTT Max: {max(rtts)*1000:.3f} ms\n")
        log_output(f"RTT Avg: {sum(rtts)/len(rtts)*1000:.3f} ms\n")
    log_output(f"Jitter: {jitter * 1000:.3f} ms\n")
    log_output("----------------------------\n")


def twamp_test_session(
    ip, port, packets, interval, use_ipv6=False, use_full_twamp=True, tcp_port=862
):
    if use_full_twamp and not initiate_control_session(ip, tcp_port):
        log_output("Test aborted due to control session failure.\n")
        return
    family = socket.AF_INET6 if use_ipv6 else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(2.0)
        rtts, delays = [], []
        sent = received = 0
        for seq in range(1, packets + 1):
            if test_stop_event.is_set():
                break
            seq_bytes = struct.pack("!I", seq)
            t1_bytes, t1_real = get_ntp_time()
            packet = seq_bytes + t1_bytes
            start_time = format_timestamp(t1_real)
            try:
                sock.sendto(packet, (ip, port))
                sent += 1
                data, _ = sock.recvfrom(1024)
                t4_real = time.time()
                stop_time = format_timestamp(t4_real)
                if len(data) < 28:
                    log_output(f"[Seq {seq}] Incomplete response.\n")
                    continue
                recv_seq = struct.unpack("!I", data[0:4])[0]
                t1 = ntp_to_float(data[4:12])
                t2 = ntp_to_float(data[12:20])
                t3 = ntp_to_float(data[20:28])
                t4 = t4_real
                rtt = (t4 - t1) - (t3 - t2)
                delay = t4 - t1
                rtts.append(rtt)
                delays.append(delay)
                received += 1
                log_output(
                    f"[Seq {recv_seq}] Start: {start_time} ms | End: {stop_time} ms | RTT: {rtt * 1000:.3f} ms | SUCCESS\n"
                )
            except (socket.timeout, OSError):
                log_output(
                    f"[Seq {seq}] Start: {start_time} ms | End: NULL | RTT: NULL | ERROR\n"
                )
                continue
            time.sleep(interval)
        summarize_results(sent, received, rtts, delays)


class TWAMPClientUI(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(
            orientation="vertical", padding=dp(10), spacing=dp(10), **kwargs
        )

        form_layout = GridLayout(cols=2, spacing=dp(10), size_hint_y=None)
        form_layout.bind(minimum_height=form_layout.setter("height"))
        form_layout.padding = [0, dp(10), 0, dp(10)]

        label_size = (1, None)
        input_height = dp(40)

        def make_label(text):
            return Label(text=text, size_hint=label_size, height=input_height)

        def make_input(text, **kwargs):
            return TextInput(
                text=text,
                multiline=False,
                height=input_height,
                size_hint_y=None,
                **kwargs,
            )

        self.ip_input = make_input("::1")
        self.tcp_port_input = make_input("862", input_filter="int")
        self.udp_port_input = make_input("868", input_filter="int")
        self.packet_input = make_input("10", input_filter="int")
        self.interval_input = make_input("1.0", input_filter="float")

        form_layout.add_widget(make_label("Reflector IP:"))
        form_layout.add_widget(self.ip_input)
        form_layout.add_widget(make_label("TCP Port:"))
        form_layout.add_widget(self.tcp_port_input)
        form_layout.add_widget(make_label("UDP Port:"))
        form_layout.add_widget(self.udp_port_input)
        form_layout.add_widget(make_label("Packets:"))
        form_layout.add_widget(self.packet_input)
        form_layout.add_widget(make_label("Interval (s):"))
        form_layout.add_widget(self.interval_input)

        form_layout.add_widget(make_label("Use TWAMP Light:"))
        # self.twamp_light_checkbox = CheckBox(
        #     active=False, size_hint_y=None, height=input_height
        # )
        # form_layout.add_widget(self.twamp_light_checkbox)
        self.twamp_light_switch = Switch(
            active=False, size_hint_y=None, height=input_height
        )
        form_layout.add_widget(self.twamp_light_switch)

        self.add_widget(form_layout)

        self.toggle = ToggleButton(text="Start Test", size_hint_y=None, height=dp(50))
        self.toggle.bind(on_press=self.toggle_test)
        self.add_widget(self.toggle)

        self.save_button = Button(
            text="Export Console",
            size_hint_y=None,
            height=dp(50),
            disabled=True,
        )
        self.save_button.bind(on_press=self.export_output)
        self.add_widget(self.save_button)

        self.output_label = Label(
            size_hint_y=None,
            height=dp(1000),
            text="",
            font_size=sp(14),
            color=(1, 1, 1, 1),
            valign="top",
        )
        self.output_label.bind(texture_size=self._update_output_height)
        self.scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False, do_scroll_y=True)
        self.scroll.add_widget(self.output_label)
        self.add_widget(self.scroll)

        Clock.schedule_interval(self.update_log, 0.3)

    def _update_output_height(self, instance, value):
        self.output_label.height = value[1]
        self.output_label.text_size = (self.output_label.width, None)

    def stop_test(self):
        test_stop_event.set()
        self.toggle.text = "Start Test"
        self.toggle.state = "normal"
        self.enable_fields(True)
        self.save_button.disabled = False

    def toggle_test(self, instance):
        if self.toggle.state == "down":
            self.toggle.text = "Stop Test"
            self.output_label.text = ""
            test_stop_event.clear()
            self.enable_fields(False)
            self.save_button.disabled = True
            self.run_test()
        else:
            self.stop_test()

    def enable_fields(self, enable):
        self.ip_input.disabled = not enable
        self.tcp_port_input.disabled = not enable
        self.udp_port_input.disabled = not enable
        self.packet_input.disabled = not enable
        self.interval_input.disabled = not enable
        # self.twamp_light_checkbox.disabled = not enable
        self.twamp_light_switch.disabled = not enable

    def run_test(self):
        try:
            ip = self.ip_input.text.strip()
            port = int(self.udp_port_input.text.strip())
            tcp_port = int(self.tcp_port_input.text.strip())
            packets = int(self.packet_input.text.strip())
            interval = float(self.interval_input.text.strip())
            use_ipv6 = ":" in ip
            # use_full_twamp = not self.twamp_light_checkbox.active
            use_full_twamp = not self.twamp_light_switch.active

            parent = self  # capture reference to self

            def threaded_test():
                twamp_test_session(
                    ip, port, packets, interval, use_ipv6, use_full_twamp, tcp_port
                )
                Clock.schedule_once(lambda dt: parent.stop_test())

            thread = threading.Thread(target=threaded_test, daemon=True)
            thread.start()
        except Exception as e:
            log_output(f"Error: {e}\n")

    def update_log(self, dt):
        try:
            while True:
                msg = log_queue.get_nowait()
                self.output_label.text += msg
        except Empty:
            pass

    def export_output(self, instance):
        text = self.output_label.text.strip()
        if not text:
            log_output("Console output is empty.\n")
            return

        try:
            filename = f"twamp_log_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.txt"
            if platform == "android":
                from jnius import autoclass

                Environment = autoclass("android.os.Environment")
                directory = Environment.getExternalStoragePublicDirectory(
                    Environment.DIRECTORY_DOCUMENTS
                ).getAbsolutePath()
            else:
                directory = os.getcwd()

            full_path = os.path.join(directory, filename)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(text)

            log_output(f"[SUCCESS] Console output saved to: {full_path}\n")
        except Exception as e:
            log_output(f"[ERROR] Failed to save log: {e}\n")


class TWAMPApp(App):
    def build(self):
        self.root_widget = TWAMPClientUI()
        return self.root_widget


if __name__ == "__main__":
    TWAMPApp().run()
