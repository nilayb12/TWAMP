import socket
import struct
import time
import threading
import argparse
from datetime import datetime

stop_event = threading.Event()

def get_ntp_time():
    ntp_epoch = 2208988800
    now = time.time()
    seconds = int(now) + ntp_epoch
    fraction = int((now - int(now)) * (2 ** 32))
    return struct.pack('!II', seconds, fraction)

def start_twamp_light(use_ipv6=False, port=868):
    def light_thread():
        family = socket.AF_INET6 if use_ipv6 else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_DGRAM)
        try:
            sock.bind(('::' if use_ipv6 else '0.0.0.0', port))
            print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]} ms] UDP listener started on port {port} ({'IPv6' if use_ipv6 else 'IPv4'})...")
            while not stop_event.is_set():
                try:
                    sock.settimeout(1.0)
                    data, addr = sock.recvfrom(1024)
                    recv_time = get_ntp_time()
                    if len(data) < 12:
                        print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]} ms] Malformed packet from {addr}")
                        continue
                    sequence_num = data[:4]
                    t1 = data[4:12]
                    t2 = recv_time
                    t3 = get_ntp_time()
                    response = sequence_num + t1 + t2 + t3
                    sock.sendto(response, addr)
                    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
                    ip, port_received = addr[0], addr[1]
                    print(f"[{timestamp}] Connected to [Client IP: {ip}] [Port: {port_received}]")
                except socket.timeout:
                    continue
        finally:
            sock.close()
            print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]} ms] UDP listener stopped on port {port}.")

    threading.Thread(target=light_thread, daemon=True).start()

def start_twamp_full(use_ipv6=False, udp_port=868, tcp_port=862):
    def control_thread():
        family = socket.AF_INET6 if use_ipv6 else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_STREAM)
        try:
            sock.bind(('::' if use_ipv6 else '0.0.0.0', tcp_port))
            sock.listen(5)
            print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]} ms] Listening on TCP {tcp_port} ({'IPv6' if use_ipv6 else 'IPv4'})...")
            start_twamp_light(use_ipv6, udp_port)
            while not stop_event.is_set():
                sock.settimeout(1.0)
                try:
                    conn, addr = sock.accept()
                except socket.timeout:
                    continue
                print()
                print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]} ms] Connection from [Client IP: {addr[0]}] [Port: {addr[1]}]")
                try:
                    modes = 1
                    greeting = struct.pack('!H', modes) + b'\x00' * 46
                    conn.sendall(greeting)
                    request = conn.recv(32)
                    if len(request) < 2 or request[0] != 0x00 or request[1] != 0x01:
                        print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]} ms] Unsupported or invalid mode requested.")
                        conn.close()
                        continue
                    accept = b'\x00' + b'\x00' * 47
                    conn.sendall(accept)
                    print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]} ms] TWAMP session accepted.\n")
                    conn.close()
                except Exception as e:
                    print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]} ms] Error: {e}")
        finally:
            sock.close()
            print(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]} ms] Control listener stopped.")

    threading.Thread(target=control_thread, daemon=True).start()

def main():
    parser = argparse.ArgumentParser(description="TWAMP Reflector (headless)")
    parser.add_argument("--mode", choices=["light", "full"], default="full", help="TWAMP mode")
    parser.add_argument("--udp-port", type=int, default=868, help="UDP port")
    parser.add_argument("--tcp-port", type=int, default=862, help="TCP port (Full mode only)")
    parser.add_argument("--ipv4", action="store_true", help="Use IPv4 instead of IPv6 (default is IPv6)")
    args = parser.parse_args()
    use_ipv6 = not args.ipv4

    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ms"
    print(f"=== [{timestamp}] TWAMP Reflector Started ===\n")

    if args.mode == "light":
        start_twamp_light(use_ipv6, args.udp_port)
    else:
        start_twamp_full(use_ipv6, args.udp_port, args.tcp_port)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop_event.set()
        print(f"\n[{datetime.now().strftime('%H:%M:%S.%f')[:-3]} ms] Reflector stopped.")

if __name__ == "__main__":
    main()
