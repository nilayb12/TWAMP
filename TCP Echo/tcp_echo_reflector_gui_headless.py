import socket
import struct
import threading
import time
import signal
import sys

HOST = "::"
PORT = 9000
stop_event = threading.Event()

def log(msg):
    timestamp = time.strftime("%H:%M:%S")
    print(f"[{timestamp}] {msg}")

def handle_client(conn, addr):
    log(f"[+] Connection from {addr}")
    try:
        while not stop_event.is_set():
            data = conn.recv(12)
            if not data:
                break
            if len(data) < 12:
                log(f"[!] Malformed packet from {addr}")
                break

            seq, client_send_time = struct.unpack("!Id", data)
            server_receive_time = time.time()
            response = struct.pack("!Idd", seq, client_send_time, server_receive_time)
            conn.sendall(response)

            log(f"[Seq {seq}] Echoed packet to {addr[0]}:{addr[1]}")
    except Exception as e:
        log(f"[!] Error from {addr}: {e}")
    finally:
        conn.close()
        log(f"[-] Disconnected from {addr}")

def run_server():
    family = socket.AF_INET6 if ":" in HOST else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if family == socket.AF_INET6:
            server.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)  # Dual-stack

        server.bind((HOST, PORT))
        server.listen(5)
        log(f"[✓] Listening on TCP port {PORT}...")

        server.settimeout(1.0)
        while not stop_event.is_set():
            try:
                conn, addr = server.accept()
                threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
            except socket.timeout:
                continue
            except Exception as e:
                log(f"[!] Server error: {e}")

        log("[✗] Server shutting down.")

def signal_handler(sig, frame):
    log("[✗] Interrupt received, stopping...")
    stop_event.set()

if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    run_server()
