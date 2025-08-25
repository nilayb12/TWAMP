#!/usr/bin/env python3
# Updated TWAMP reflector GUI: accepts RFC-5357 48-byte TWAMP Test packets and replies
# filling T2 and T3 (T4 left zero). Control/TCP flow retained.

import socket
import struct
import time
import threading
import tkinter as tk
from tkinter import ttk
from datetime import datetime

stop_event = threading.Event()
reflector_running = False
NTP_EPOCH = 2208988800


# --- Helpers ---
def get_ntp_time_pair():
    now = time.time()
    seconds = int(now) + NTP_EPOCH
    fraction = int((now - int(now)) * (2**32))
    return seconds, fraction, now


# Packet format for 48-byte test packet
FMT48 = "!IIIHHIIIIII8s"


def start_twamp_light(log_output, use_ipv6=False, port=868):
    def light_thread():
        family = socket.AF_INET6 if use_ipv6 else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_DGRAM)
        try:
            sock.bind(("::" if use_ipv6 else "0.0.0.0", port))
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
            log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
            log_output.insert(
                tk.END,
                f"Listening on UDP Port {port} ({'IPv6' if use_ipv6 else 'IPv4'})...\n",
                "info",
            )
            log_output.see(tk.END)

            while not stop_event.is_set():
                try:
                    sock.settimeout(1.0)
                    data, addr = sock.recvfrom(4096)
                    if len(data) < 48:
                        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
                        log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
                        log_output.insert(
                            tk.END,
                            f"Malformed/short packet ({len(data)} bytes) from {addr}\n",
                        )
                        log_output.see(tk.END)
                        continue

                    # Unpack incoming RFC 48-byte test packet
                    (
                        seq,
                        t1s,
                        t1f,
                        err_est,
                        mbz,
                        t2s_in,
                        t2f_in,
                        t3s_in,
                        t3f_in,
                        t4s_in,
                        t4f_in,
                        pad_in,
                    ) = struct.unpack(FMT48, data[:48])

                    # Capture reflector receive time (T2)
                    t2s, t2f, _ = get_ntp_time_pair()

                    # Capture reflector transmit time (T3) — taken just before sending reply
                    t3s, t3f, _ = get_ntp_time_pair()

                    # Prepare reply packet (copy seq, t1, err_est/mbz; fill t2/t3; leave t4 zeros)
                    t4s = 0
                    t4f = 0
                    pad = b"\x00" * 8

                    response = struct.pack(
                        FMT48,
                        seq,
                        t1s,
                        t1f,
                        err_est,
                        mbz,
                        t2s,
                        t2f,
                        t3s,
                        t3f,
                        t4s,
                        t4f,
                        pad,
                    )

                    sock.sendto(response, addr)

                    ip, port_recv = addr[0], addr[1]
                    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
                    log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
                    log_output.insert(tk.END, "Connected to ", "info")
                    log_output.insert(tk.END, f"[Client IP: {ip}] ", "ip")
                    log_output.insert(tk.END, f"[Port: {port_recv}]\n", "port")
                    log_output.see(tk.END)

                except socket.timeout:
                    continue
        except Exception as e:
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
            log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
            log_output.insert(tk.END, f"UDP Error: {e}\n", "error")
            log_output.see(tk.END)
        finally:
            sock.close()
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
            log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
            log_output.insert(
                tk.END, f"UDP Listener stopped on Port {port}.\n\n", "warn"
            )
            log_output.see(tk.END)

    threading.Thread(target=light_thread, daemon=True).start()


def start_twamp_full(log_output, use_ipv6=False, udp_port=868, tcp_port=862):
    def control_thread():
        family = socket.AF_INET6 if use_ipv6 else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_STREAM)
        try:
            sock.bind(("::" if use_ipv6 else "0.0.0.0", tcp_port))
            sock.listen(5)
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
            log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
            log_output.insert(
                tk.END,
                f"Listening on TCP Port {tcp_port} ({'IPv6' if use_ipv6 else 'IPv4'})...\n",
                "status",
            )
            log_output.see(tk.END)
            start_twamp_light(log_output, use_ipv6, udp_port)
            while not stop_event.is_set():
                sock.settimeout(1.0)
                try:
                    conn, addr = sock.accept()
                except socket.timeout:
                    continue
                log_output.insert(tk.END, "\n")
                timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
                log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
                log_output.insert(tk.END, "Connection from ", "info")
                log_output.insert(tk.END, f"[Client IP: {addr[0]}] ", "ip")
                log_output.insert(tk.END, f"[Port: {addr[1]}]\n", "port")
                log_output.see(tk.END)
                try:
                    greeting = struct.pack("!H", 1) + b"\x00" * 46
                    conn.sendall(greeting)
                    request = conn.recv(32)
                    if len(request) < 2 or request[0] != 0x00 or request[1] != 0x01:
                        log_output.insert(
                            tk.END, "Unsupported or invalid mode requested.\n", "error"
                        )
                        conn.close()
                        continue
                    accept = b"\x00" + b"\x00" * 47
                    conn.sendall(accept)
                    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
                    log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
                    log_output.insert(tk.END, "TWAMP session accepted.\n", "success")
                    log_output.see(tk.END)
                    conn.close()
                except Exception as e:
                    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
                    log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
                    log_output.insert(tk.END, f"TCP Error: {e}\n", "error")
                    log_output.see(tk.END)
        except Exception as e:
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
            log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
            log_output.insert(tk.END, f"Control Socket Error: {e}\n", "error")
        finally:
            sock.close()
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
            log_output.insert(tk.END, f"[{timestamp}] ", "timestamp")
            log_output.insert(
                tk.END, f"TCP Listener stopped on Port {tcp_port}.\n", "warn"
            )
            log_output.see(tk.END)

    threading.Thread(target=control_thread, daemon=True).start()


def toggle_reflector():
    global reflector_running
    if not reflector_running:
        # Validate port numbers
        try:
            udp = int(udp_port.get().strip())
            tcp = int(tcp_port.get().strip())
            if not (1 <= udp <= 65535) or not (1 <= tcp <= 65535):
                raise ValueError
        except ValueError:
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
            output.insert(tk.END, f"[{timestamp}] ", "timestamp")
            output.insert(tk.END, "Invalid UDP/TCP port. Must be 1–65535.\n", "error")
            output.see(tk.END)
            return

        if clear_on_start.get():
            output.delete(1.0, tk.END)

        udp_port.config(state="disabled")
        tcp_port.config(state="disabled")
        protocol_menu.config(state="disabled")

        use_ipv6 = protocol.get() == "IPv6"
        stop_event.clear()
        start_twamp_full(output, use_ipv6, udp, tcp)
        status_var.set("Running")
        status_label.config(foreground="green")
        toggle_btn.config(text="■ Stop")
        reflector_running = True
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
        output.insert(tk.END, f"[{timestamp}] ", "timestamp")
        output.insert(tk.END, "TWAMP Reflector Started\n\n", "header")
    else:
        udp_port.config(state="normal")
        tcp_port.config(state="normal")
        protocol_menu.config(state="readonly")

        stop_event.set()
        status_var.set("Stopped")
        status_label.config(foreground="red")
        toggle_btn.config(text="▶ Start")
        reflector_running = False
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
        output.insert(tk.END, f"\n[{timestamp}] ", "timestamp")
        output.insert(tk.END, "TWAMP Reflector Stopped\n", "warn")


# === GUI ===
root = tk.Tk()
root.title("TWAMP Reflector GUI")
root.minsize(700, 400)

style = ttk.Style()
style.configure("Bold.TLabel", font=("Segoe UI", 10, "bold"))

# Top controls
top_frame = ttk.Frame(root, padding=10)
top_frame.pack(fill=tk.X)

ttk.Label(top_frame, text="Protocol:", style="Bold.TLabel").grid(
    row=0, column=0, sticky="e"
)
protocol = tk.StringVar(value="IPv6")
protocol_menu = ttk.Combobox(
    top_frame,
    textvariable=protocol,
    values=["IPv4", "IPv6"],
    width=10,
    state="readonly",
)
protocol_menu.grid(row=0, column=1, padx=5)

ttk.Label(top_frame, text="UDP Port:", style="Bold.TLabel").grid(
    row=0, column=2, sticky="e"
)
udp_port = ttk.Entry(top_frame, width=8)
udp_port.insert(0, "868")
udp_port.grid(row=0, column=3, padx=5)

ttk.Label(top_frame, text="TCP Port:", style="Bold.TLabel").grid(
    row=0, column=4, sticky="e"
)
tcp_port = ttk.Entry(top_frame, width=8)
tcp_port.insert(0, "862")
tcp_port.grid(row=0, column=5, padx=5)

toggle_btn = ttk.Button(top_frame, text="▶ Start", width=10, command=toggle_reflector)
toggle_btn.grid(row=0, column=6, padx=5)

clear_on_start = tk.BooleanVar(value=True)
clear_chk = ttk.Checkbutton(
    top_frame, text="Clear log on Start", variable=clear_on_start
)
clear_chk.grid(row=0, column=7, padx=5)

status_var = tk.StringVar(value="Stopped")
status_label = ttk.Label(
    top_frame, textvariable=status_var, font=("Segoe UI", 10, "bold"), foreground="red"
)
status_label.grid(row=0, column=8, padx=15)

# Log output area (fixed height)
output = tk.Text(
    root,
    height=20,
    bg="black",
    fg="white",
    insertbackground="white",
    font=("Consolas", 11),
)
output.tag_config("timestamp", foreground="dodgerblue")
output.tag_config("info", foreground="white")
output.tag_config("ip", foreground="cyan")
output.tag_config("port", foreground="gold")
output.tag_config("success", foreground="lightgreen")
output.tag_config("error", foreground="red")
output.tag_config("warn", foreground="orange")
output.tag_config("header", foreground="orange")
output.tag_config("status", foreground="skyblue")

scrollbar = ttk.Scrollbar(root, orient="vertical", command=output.yview)
output.configure(yscrollcommand=scrollbar.set)

output.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0), pady=(0, 10))
scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=(0, 10))

output.insert(tk.END, "TWAMP Reflector Ready.\n", "status")
output.see(tk.END)

root.mainloop()
