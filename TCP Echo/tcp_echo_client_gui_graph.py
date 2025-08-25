import socket
import struct
import time
import tkinter as tk
from tkinter import ttk
import threading
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

# GUI setup
root = tk.Tk()
root.title("TCP Echo Client with Graph")
root.geometry("800x600")
root.minsize(700, 500)
root.resizable(True, True)

# Variables
server_var = tk.StringVar(value="::1")
port_var = tk.StringVar(value="9000")
packets_var = tk.StringVar(value="5")
interval_var = tk.StringVar(value="1.0")
stop_event = threading.Event()

# Data for graph
x_values = []
rtt_values = []
latency_values = []


# Format timestamp
def format_timestamp(ts):
    return (
        time.strftime("%H:%M:%S.", time.localtime(ts)) + f"{int((ts % 1) * 1000):03d}"
    )


# Log output
def log(msg, tag=None):
    output.config(state=tk.NORMAL)
    if msg.startswith("[Seq") or tag == "summary":
        output.insert(tk.END, msg + "\n", tag)
    else:
        ts = time.time()
        timestamp = format_timestamp(ts)
        output.insert(tk.END, f"[{timestamp}] ", "timestamp")
        output.insert(tk.END, msg + "\n", tag)
    output.see(tk.END)
    output.config(state=tk.DISABLED)


# Graph setup
fig, ax = plt.subplots(figsize=(6, 2.5))
canvas = FigureCanvasTkAgg(fig, master=root)
canvas_widget = canvas.get_tk_widget()
# canvas_widget.pack(fill=tk.X, padx=10, pady=(10, 0))
(line_rtt,) = ax.plot([], [], label="RTT (ms)", color="deepskyblue")
(line_lat,) = ax.plot([], [], label="Latency (ms)", color="gold")
ax.set_ylabel("ms")
ax.set_xlabel("Sequence")
ax.grid(True)
ax.legend()


def update_graph(seq, rtt, latency):
    x_values.append(seq)
    rtt_values.append(rtt)
    latency_values.append(latency)
    line_rtt.set_data(x_values, rtt_values)
    line_lat.set_data(x_values, latency_values)
    ax.relim()
    ax.autoscale_view()
    canvas.draw()


# Client logic
def run_client():
    server = server_var.get()
    try:
        port = int(port_var.get())
        packets = int(packets_var.get())
        interval = float(interval_var.get())
    except ValueError:
        log("[!] Invalid input for port, packets, or interval", "error")
        toggle_btn.config(text="▶ Start Test")
        return

    # Clear graph data
    x_values.clear()
    rtt_values.clear()
    latency_values.clear()
    update_graph(0, 0, 0)  # dummy refresh to reset

    family = socket.AF_INET6 if ":" in server else socket.AF_INET
    sent = received = 0

    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.settimeout(3.0)
            sock.connect((server, port))
            log(f"[✓] Connected to {server}:{port}\n", "status")

            for seq in range(1, packets + 1):
                if stop_event.is_set():
                    break

                t1 = time.time()
                sock.sendall(struct.pack("!Id", seq, t1))
                sent += 1

                try:
                    data = sock.recv(20)
                    if len(data) < 20:
                        log(f"[Seq {seq}] Incomplete response", "error")
                        continue

                    recv_seq, t1_sent, t2_server = struct.unpack("!Idd", data)
                    t4 = time.time()
                    rtt = (t4 - t1_sent) * 1000
                    latency = (t2_server - t1_sent) * 1000

                    # Visual log
                    seq_part = f"[Seq {recv_seq}] Start: {format_timestamp(t1)} ms | End: {format_timestamp(t4)} ms | "
                    rtt_part = f"RTT: {rtt:.2f} ms | "
                    latency_part = f"Latency: {latency:.2f} ms"

                    output.config(state=tk.NORMAL)
                    output.insert(tk.END, seq_part, "success")
                    output.insert(tk.END, rtt_part, "rtt")
                    output.insert(tk.END, latency_part + "\n", "latency")
                    output.config(state=tk.DISABLED)
                    output.see(tk.END)

                    # Update graph
                    update_graph(recv_seq, rtt, latency)

                    received += 1
                except Exception as e:
                    log(f"[Seq {seq}] ERROR: {e}", "error")

                time.sleep(interval)

            # Summary
            loss = sent - received
            loss_pct = (loss / sent * 100) if sent else 0.0
            log("\n═══════════════ SUMMARY ═══════════════", "summary")
            log(f"  Total Packets Sent     : {sent}", "summary")
            log(f"  Total Packets Received : {received}", "summary")
            log(f"  Total Loss             : {loss} ({loss_pct:.1f}%)", "summary")
            log("════════════════════════════════════════", "summary")

    except Exception as e:
        log(f"[!] Error: {e}", "error")
    finally:
        toggle_btn.config(text="▶ Start Test")


# Button toggle
def toggle_client():
    if toggle_btn["text"].startswith("▶"):
        output.config(state=tk.NORMAL)
        output.delete(1.0, tk.END)
        output.config(state=tk.DISABLED)
        stop_event.clear()
        toggle_btn.config(text="■ Stop Test")
        threading.Thread(target=run_client, daemon=True).start()
    else:
        stop_event.set()
        toggle_btn.config(text="▶ Start Test")


# Entry helper
def create_fixed_entry(parent, variable, width_px):
    container = ttk.Frame(parent, width=width_px)
    container.grid_propagate(False)
    entry = ttk.Entry(container, textvariable=variable, font=("Segoe UI", 10))
    entry.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
    return container


# Styling
style = ttk.Style()
style.configure("TLabel", font=("Segoe UI", 11))
style.configure("TButton", font=("Segoe UI", 11))

# Layout
main_frame = ttk.Frame(root, padding=(20, 15))
main_frame.pack(fill=tk.X, expand=False)

grid = ttk.Frame(main_frame)
grid.pack(pady=(0, 10), anchor="center")

ttk.Label(grid, text="Server IP/Hostname:").grid(
    row=0, column=0, sticky="e", padx=5, pady=4
)
create_fixed_entry(grid, server_var, 200).grid(row=0, column=1, padx=5, pady=4)

ttk.Label(grid, text="Port:").grid(row=0, column=2, sticky="e", padx=5, pady=4)
create_fixed_entry(grid, port_var, 80).grid(row=0, column=3, padx=5, pady=4)

ttk.Label(grid, text="Packets:").grid(row=1, column=0, sticky="e", padx=5, pady=4)
create_fixed_entry(grid, packets_var, 80).grid(row=1, column=1, padx=5, pady=4)

ttk.Label(grid, text="Interval (s):").grid(row=1, column=2, sticky="e", padx=5, pady=4)
create_fixed_entry(grid, interval_var, 80).grid(row=1, column=3, padx=5, pady=4)

toggle_btn = ttk.Button(
    main_frame, text="▶ Start Test", width=18, command=toggle_client
)
toggle_btn.pack(pady=(5, 10))
# canvas_widget.pack(fill=tk.X, padx=10, pady=(10, 0))
canvas_widget.pack(fill=tk.X, padx=10, pady=(5, 12))

# ttk.Separator(root, orient="horizontal").pack(fill="x", padx=15, pady=5)
ttk.Separator(root, orient="horizontal").pack(fill="x", padx=15, pady=(0, 10))

output = tk.Text(
    root,
    bg="black",
    fg="white",
    insertbackground="white",
    font=("Consolas", 12),
    wrap=tk.NONE,
)
output.tag_config("success", foreground="lightgreen")
output.tag_config("rtt", foreground="deepskyblue")
output.tag_config("latency", foreground="gold")
output.tag_config("error", foreground="red")
output.tag_config("summary", foreground="cyan")
output.tag_config("status", foreground="yellow")
output.tag_config("timestamp", foreground="dodger blue")
output.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))


def block_keys(event):
    if (event.state & 0x4) and event.keysym.lower() == "c":  # Allow Ctrl+C
        return
    return "break"


output.bind("<Key>", block_keys)

# Run GUI
root.mainloop()
