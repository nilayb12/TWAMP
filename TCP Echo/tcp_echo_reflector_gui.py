import socket
import struct
import threading
import time
import tkinter as tk
from tkinter import ttk

HOST = "::"
# PORT = 9000
stop_event = threading.Event()
server_thread = None


def log(msg, tag=None):
    timestamp = time.strftime("%H:%M:%S")
    output.insert(tk.END, f"[{timestamp}] ", "timestamp")
    output.insert(tk.END, msg + "\n", tag)
    output.see(tk.END)


def handle_client(conn, addr):
    log(f"[+] Connection from {addr}", "info")
    try:
        while not stop_event.is_set():
            data = conn.recv(12)
            if not data:
                break
            if len(data) < 12:
                log(f"[!] Malformed packet from {addr}", "error")
                break

            seq, client_send_time = struct.unpack("!Id", data)
            server_receive_time = time.time()
            response = struct.pack("!Idd", seq, client_send_time, server_receive_time)
            conn.sendall(response)

            timestamp = time.strftime("%H:%M:%S")
            output.insert(tk.END, f"[{timestamp}] ", "timestamp")
            output.insert(tk.END, f"[Seq {seq}] ", "packet")
            output.insert(tk.END, "Echoed packet to ", "default")
            output.insert(tk.END, f"{addr[0]}:{addr[1]}\n", "packet")
            output.see(tk.END)

    except Exception as e:
        log(f"[!] Error: {e}", "error")
    finally:
        conn.close()
        log(f"[-] Disconnected from {addr}", "warn")


def start_server():
    def server_loop():
        family = socket.AF_INET6 if ":" in HOST else socket.AF_INET
        with socket.socket(family, socket.SOCK_STREAM) as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if family == socket.AF_INET6:
                server.setsockopt(
                    socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0
                )  # Dual stack

            try:
                port = int(port_var.get())
                server.bind((HOST, port))
                log(f"[✓] Listening on TCP port {port}...", "status")
            except Exception as e:
                log(f"[!] Failed to bind: {e}", "error")
                toggle_btn.config(text="▶ Start Server")
                return
            server.listen(5)

            while not stop_event.is_set():
                try:
                    server.settimeout(1.0)
                    conn, addr = server.accept()
                    threading.Thread(
                        target=handle_client, args=(conn, addr), daemon=True
                    ).start()
                except socket.timeout:
                    continue
            log("[✗] Server stopped.", "warn")

    global server_thread
    stop_event.clear()
    toggle_btn.config(text="■ Stop Server")
    server_thread = threading.Thread(target=server_loop, daemon=True)
    server_thread.start()


def stop_server():
    stop_event.set()
    toggle_btn.config(text="▶ Start Server")


def toggle_server():
    if toggle_btn["text"].startswith("▶"):
        start_server()
    else:
        stop_server()


# UI Setup
root = tk.Tk()
root.title("TCP Echo Reflector")
port_var = tk.StringVar(value="9000")

style = ttk.Style()
style.configure("TLabel", font=("Calibri", 10, "bold"))
style.configure("TButton", font=("Calibri", 10))

frame = ttk.Frame(root, padding=10)
frame.pack(fill=tk.BOTH, expand=True)

port_frame = ttk.Frame(frame)
port_frame.pack(pady=(0, 5))
ttk.Label(port_frame, text="Port:").pack(side=tk.LEFT, padx=(0, 5))
port_entry = ttk.Entry(port_frame, textvariable=port_var, width=10)
port_entry.pack(side=tk.LEFT)

toggle_btn = ttk.Button(frame, text="▶ Start Server", width=20, command=toggle_server)
toggle_btn.pack(pady=5)

output = tk.Text(
    frame, bg="black", fg="white", insertbackground="white", font=("Consolas", 11)
)
output.tag_config("info", foreground="cyan")
output.tag_config("warn", foreground="orange")
output.tag_config("error", foreground="red")
output.tag_config("status", foreground="lightgreen")
output.tag_config("packet", foreground="gold")
output.tag_config("default", foreground="white")
output.tag_config("timestamp", foreground="dodger blue")
output.pack(fill=tk.BOTH, expand=True)

root.mainloop()
