#!/usr/bin/env python3
# Updated TWAMP client GUI: uses RFC-5357 48-byte test packets for the UDP test session,
# while keeping the existing TCP control/session negotiation and GUI behavior.

import socket
import struct
import time
import math
import threading
import tkinter as tk
import os
from tkinter import messagebox, ttk, filedialog
from queue import Queue, Empty

# --- Constants ---
LOG_FILE = os.path.join("logs", "twamp_failed_packets.log")
if not os.path.exists("logs"):
    os.makedirs("logs")
TWAMP_CONTROL_PORT = 862
TWAMP_MODE_UNAUTHENTICATED = 1
NTP_EPOCH = 2208988800

# --- Global Variables ---
test_stop_event = threading.Event()
log_queue = Queue()
timeout_log_entries = []


# --- Time Helpers ---
def format_timestamp(ts=None):
    ts = ts or time.time()
    return time.strftime("%H:%M:%S.") + f"{int((ts % 1) * 1000):03d}"


def get_ntp_time_pair():
    """Return (seconds_int, fraction_int, now_float)."""
    now = time.time()
    seconds = int(now) + NTP_EPOCH
    fraction = int((now - int(now)) * (2**32))
    return seconds, fraction, now


def ntp_pair_to_float(seconds, fraction):
    return seconds - NTP_EPOCH + (fraction / 2**32)


# --- Logging ---
def log_output(msg):
    log_queue.put(msg)


def process_log_queue():
    try:
        while True:
            tag = None
            msg = log_queue.get_nowait()
            if any(x in msg for x in ["RTT: Failed", "RTT: NULL", "Error:"]):
                tag = "error"
            elif "RTT:" in msg:
                tag = "success"
            elif "Summary" in msg or msg.startswith("---"):
                tag = "summary"
            elif any(x in msg for x in ["TWAMP session accepted", "Test aborted"]):
                tag = "info"
            output.insert(tk.END, msg, tag)
            output.see(tk.END)
    except Empty:
        pass
    root.after(100, process_log_queue)


def log_timeout(seq, ip, port, start_time, err_msg):
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    entry = f"[{timestamp}] TWAMP Timeout | Seq: {seq} | IP: {ip}:{port} | Start: {start_time} ms | {err_msg}\n"
    timeout_log_entries.append(entry)


# --- TWAMP Control ---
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


# --- TWAMP Test (RFC 48-byte packets) ---
# Packet format used for pack/unpack: seq (I), t1s (I), t1f (I),
# err_est (H), mbz (H),
# t2s (I), t2f (I), t3s (I), t3f (I), t4s (I), t4f (I), pad (8s)
FMT48 = "!IIIHHIIIIII8s"


def build_rfc48_test_packet(seq, err_est=0):
    t1s, t1f, t1_real = get_ntp_time_pair()
    # zero placeholders for T2, T3, T4
    t2s = t2f = t3s = t3f = t4s = t4f = 0
    pad = b"\x00" * 8
    packet = struct.pack(
        FMT48, seq, t1s, t1f, err_est, 0, t2s, t2f, t3s, t3f, t4s, t4f, pad
    )
    return packet, (t1s, t1f, t1_real)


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

            packet, (t1s, t1f, t1_real) = build_rfc48_test_packet(seq)
            start_time = format_timestamp(t1_real)

            try:
                sock.sendto(packet, (ip, port))
                sent += 1
                data, _ = sock.recvfrom(4096)
                t4_real = time.time()
                stop_time = format_timestamp(t4_real)

                if len(data) < 48:
                    log_output(
                        f"[Seq {seq}] Incomplete response ({len(data)} bytes).\n"
                    )
                    continue

                (
                    recv_seq,
                    t1s_r,
                    t1f_r,
                    err_r,
                    mbz_r,
                    t2s_r,
                    t2f_r,
                    t3s_r,
                    t3f_r,
                    t4s_r,
                    t4f_r,
                    pad_r,
                ) = struct.unpack(FMT48, data[:48])

                # Convert to float seconds (client local time base)
                t1 = ntp_pair_to_float(t1s_r, t1f_r)
                t2 = ntp_pair_to_float(t2s_r, t2f_r)
                t3 = ntp_pair_to_float(t3s_r, t3f_r)
                t4 = t4_real

                rtt = (t4 - t1) - (t3 - t2)
                delay = t4 - t1

                rtts.append(rtt)
                delays.append(delay)
                received += 1
                log_output(
                    f"[Seq {recv_seq}] Start: {start_time} ms | End: {stop_time} ms | RTT: {rtt * 1000:.3f} ms | SUCCESS\n"
                )

            except (socket.timeout, OSError) as e:
                log_output(
                    f"[Seq {seq}] Start: {start_time} ms | End: NULL | RTT: NULL | ERROR\n"
                )
                log_timeout(seq, ip, port, start_time, e)
                continue

            time.sleep(interval)

        summarize_results(sent, received, rtts, delays)


# --- Summary ---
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

    if timeout_log_entries:
        with open(LOG_FILE, "a") as f:
            f.writelines(timeout_log_entries)
        log_output("Some packets failed. See details in twamp_failed_packets.log\n")


# --- GUI Setup (unchanged) ---
root = tk.Tk()
root.title("TWAMP Client - Reliance Jio")

# Set icon
icon_path = os.path.join(os.path.dirname(__file__), "Reliance_Jio_Logo.ico")
try:
    root.iconbitmap(default=icon_path)
except Exception as e:
    print(f"Failed to set window icon: {e}")
root.rowconfigure(1, weight=1)
root.columnconfigure(0, weight=1)

style = ttk.Style()
style.configure("TLabel", font=("Calibri", 10, "bold"))
style.configure("TButton", font=("Calibri", 10))
style.configure("Bold.TCheckbutton", font=("Calibri", 10, "bold"))

frame = ttk.Frame(root, padding=20)
frame.grid(row=0, column=0, sticky=(tk.W, tk.E))

input_frame = ttk.LabelFrame(frame, text="Test Configuration", padding=10)
input_frame.grid(row=0, column=0, columnspan=2, pady=10, sticky="ew")

fields = [
    ("Reflector IP:", "::1"),
    ("TCP Port:", "862"),
    ("UDP Port:", "868"),
    ("Packets:", "10"),
    ("Interval (s):", "1.0"),
]

entries = []
for idx, (label, default) in enumerate(fields):
    ttk.Label(input_frame, text=label).grid(
        row=idx, column=0, padx=5, pady=5, sticky="e"
    )
    entry = ttk.Entry(input_frame, width=25)
    entry.insert(0, default)
    entry.grid(row=idx, column=1, padx=5, pady=5)
    entries.append(entry)

ip_entry, tcp_port_entry, udp_port_entry, packet_entry, interval_entry = entries
ip_entry.bind("<FocusOut>", lambda e: None)  # keep original auto-select if desired
tcp_port_entry.config(state="disabled")
udp_port_entry.config(state="disabled")

# Protocol
ttk.Label(input_frame, text="Protocol:").grid(
    row=5, column=0, padx=5, pady=5, sticky="e"
)
protocol_var = tk.StringVar()
allow_protocol_change = False  # Controls whether protocol selector is user-editable
protocol_menu = ttk.Combobox(input_frame, textvariable=protocol_var, state="disabled")
protocol_menu["values"] = ("IPv4", "IPv6")
protocol_menu.current(1)
protocol_menu.grid(row=5, column=1, padx=5, pady=5)

# Mode
twamp_light_var = tk.BooleanVar(value=False)
twamp_light_checkbox = ttk.Checkbutton(
    input_frame,
    text="Use TWAMP Light",
    variable=twamp_light_var,
    style="Bold.TCheckbutton",
)
twamp_light_checkbox.grid(row=6, column=1, padx=5, pady=5, sticky="w")

# Buttons
button_frame = ttk.Frame(frame)
button_frame.grid(row=6, column=0, columnspan=2, pady=10)


def run_test():
    global timeout_log_entries
    set_controls_state(True)
    timeout_log_entries = []
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "a") as f:
            f.write(
                f"--- New Test Started at {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n"
            )
            f.flush()
    try:
        # Input validation
        ip = ip_entry.get()
        tcp_port = int(tcp_port_entry.get())
        port = int(udp_port_entry.get())
        if not (1 <= port <= 65535):
            raise ValueError("Port must be between 1 and 65535")
        packets = int(packet_entry.get())
        if packets < 1:
            raise ValueError("Packets must be >= 1")
        interval = float(interval_entry.get())
        if interval < 0:
            raise ValueError("Interval must be >= 0")
        # cleaned up duplicate assignments
        use_ipv6 = protocol_var.get() == "IPv6"
        use_full_twamp = not twamp_light_var.get()

        output.delete(1.0, tk.END)
        test_stop_event.clear()

        def threaded_test():
            global toggle_running
            twamp_test_session(
                ip, port, packets, interval, use_ipv6, use_full_twamp, tcp_port
            )
            set_controls_state(False)
            toggle_button.config(text="▶ Start Test")
            toggle_running = False

        thread = threading.Thread(target=threaded_test)
        thread.start()
    except ValueError:
        messagebox.showerror("Invalid Input", "Please check the input values.")


def set_controls_state(running):
    state = "disabled" if running else "normal"
    for entry in [
        ip_entry,
        packet_entry,
        interval_entry,
    ]:
        entry.config(state=state)
    if not allow_protocol_change:
        protocol_menu.config(state="disabled")
    else:
        protocol_menu.config(state=state)
    twamp_light_checkbox.config(state=state)
    try:
        save_button.config(state="disabled" if running else "normal")
    except NameError:
        pass


def stop_test():
    test_stop_event.set()


def export_output():
    content = output.get("1.0", tk.END).strip()
    if not content:
        messagebox.showinfo("Empty Output", "There is no output to save.")
        return
    file_path = filedialog.asksaveasfilename(
        defaultextension=".txt",
        filetypes=[("Text Files", "*.txt")],
        title="Save Console Output",
    )
    if file_path:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)
        messagebox.showinfo("Saved", f"Console output saved to:\n{file_path}")


toggle_running = False


def toggle_test():
    global toggle_running
    if not toggle_running:
        toggle_button.config(text="■ Stop Test")
        run_test()
        toggle_running = True
    else:
        stop_test()


toggle_button = ttk.Button(
    button_frame, text="▶ Start Test", width=14, command=toggle_test
)
toggle_button.pack(side=tk.LEFT, padx=5)

save_button = ttk.Button(button_frame, text="💾 Export Console", command=export_output)
save_button.pack(side=tk.LEFT, padx=5)
save_button.config(state="disabled")

# Output Area
output = tk.Text(
    root, bg="black", fg="white", insertbackground="white", font=("Consolas", 11)
)
output.tag_config("error", foreground="red", background="black")
output.tag_config("success", foreground="lightgreen", background="black")
output.tag_config("summary", foreground="cyan", background="black")
output.tag_config("info", foreground="yellow", background="black")
output.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")

process_log_queue()
root.mainloop()
