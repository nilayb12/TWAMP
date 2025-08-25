import socket
import struct
import time
import threading
import tkinter as tk
from tkinter import ttk

# --- NTP Timestamp Helper ---
def get_ntp_time():
    ntp_epoch = 2208988800
    now = time.time()
    seconds = int(now) + ntp_epoch
    fraction = int((now - int(now)) * (2 ** 32))
    return struct.pack('!II', seconds, fraction)

# --- TWAMP Light Reflector Logic ---
stop_event = threading.Event()

def start_reflector(log_output, use_ipv6=False, port=868):
    def reflector_thread():
        family = socket.AF_INET6 if use_ipv6 else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_DGRAM)
        try:
            sock.bind(('::' if use_ipv6 else '0.0.0.0', port))
            log_output.insert(tk.END, f"Listening on UDP port {port} ({'IPv6' if use_ipv6 else 'IPv4'})...\n")
            log_output.see(tk.END)

            while not stop_event.is_set():
                try:
                    sock.settimeout(1.0)
                    data, addr = sock.recvfrom(1024)
                    recv_time = get_ntp_time()

                    if len(data) < 12:
                        log_output.insert(tk.END, f"Malformed packet from {addr}\n")
                        log_output.see(tk.END)
                        continue

                    sequence_num = data[:4]
                    t1 = data[4:12]
                    t2 = recv_time
                    t3 = get_ntp_time()

                    response = sequence_num + t1 + t2 + t3
                    sock.sendto(response, addr)

                    log_output.insert(tk.END, f"Responded to {addr}\n")
                    log_output.see(tk.END)

                except socket.timeout:
                    continue
                except Exception as e:
                    log_output.insert(tk.END, f"Error: {e}\n")
                    log_output.see(tk.END)
        finally:
            sock.close()
            log_output.insert(tk.END, "Reflector stopped.\n")
            log_output.see(tk.END)

    stop_event.clear()
    threading.Thread(target=reflector_thread, daemon=True).start()

def stop_reflector():
    stop_event.set()

def clear_logs():
    output.delete(1.0, tk.END)

# --- GUI Logic ---
def run_reflector():
    use_ipv6 = protocol_var.get() == 'IPv6'
    try:
        port = int(port_entry.get())
    except ValueError:
        output.insert(tk.END, "Invalid port. Please enter a number.\n")
        output.see(tk.END)
        return
    clear_logs()
    start_reflector(output, use_ipv6, port)

# --- UI Setup ---
tk_root = tk.Tk()
tk_root.title("TWAMP Light Reflector")

control_frame = ttk.LabelFrame(tk_root, text="Reflector Controls", padding=10)
control_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")

protocol_var = tk.StringVar(value="IPv6")
ttk.Label(control_frame, text="Protocol:").grid(row=0, column=0, padx=5, pady=(0, 5), sticky="e")
protocol_menu = ttk.Combobox(control_frame, textvariable=protocol_var, state="readonly", width=10)
protocol_menu['values'] = ("IPv4", "IPv6")
protocol_menu.grid(row=0, column=1, padx=5, pady=(0, 5), sticky="w")

ttk.Label(control_frame, text="Port:").grid(row=1, column=0, padx=5, pady=(0, 5), sticky="e")
port_entry = ttk.Entry(control_frame, width=12)
port_entry.insert(0, "868")
port_entry.grid(row=1, column=1, padx=5, pady=(0, 5), sticky="w")

button_frame = ttk.Frame(control_frame)
button_frame.grid(row=2, column=0, columnspan=2, pady=5)

start_button = ttk.Button(button_frame, text="▶ Start", width=12, command=run_reflector)
start_button.pack(side=tk.LEFT, padx=5)

stop_button = ttk.Button(button_frame, text="■ Stop", width=12, command=stop_reflector)
stop_button.pack(side=tk.LEFT, padx=5)

clear_button = ttk.Button(button_frame, text="🗑 Clear Logs", width=12, command=clear_logs)
clear_button.pack(side=tk.LEFT, padx=5)

output = tk.Text(tk_root, height=20, width=60, bg="black", fg="white", insertbackground="white", font=("Consolas", 11))
output.grid(row=1, column=0, padx=10, pady=10)
output.insert(tk.END, "TWAMP Light Reflector Ready.\n")
output.see(tk.END)

# --- Run UI ---
tk_root.mainloop()
