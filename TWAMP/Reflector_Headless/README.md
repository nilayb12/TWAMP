# TWAMP Reflector (Headless)

A lightweight, headless TWAMP (Two-Way Active Measurement Protocol) Reflector that supports both **Full** and **Light** modes.

## ✅ Features
- TWAMP Light and Full modes
- IPv4 and IPv6 support
- NTP-style timestamping
- Systemd-compatible
- Increased UDP socket buffer for reliability
- Non-blocking, low-drop design

---

## 🚀 Usage

### Run manually:

```bash
python3 twamp_reflector_headless.py [OPTIONS]
```

### Options:

| Flag           | Description                                 | Default |
|----------------|---------------------------------------------|---------|
| `--mode`       | `light` or `full` TWAMP mode                | full    |
| `--udp-port`   | UDP port for test traffic                   | 868     |
| `--tcp-port`   | TCP port for control (Full mode only)       | 862     |
| `--ipv4`       | Force IPv4 (default is IPv6)                | off     |

### Example:

```bash
python3 twamp_reflector_headless.py --mode full --ipv4
```

---

## 🛠️ Install as a systemd service

1. Copy `twamp_reflector_headless.py` to `/opt/twamp/`
2. Create and place the `twamp-reflector.service` file into `/etc/systemd/system/`
3. Reload and enable:

```bash
sudo systemctl daemon-reexec
sudo systemctl daemon-reload
sudo systemctl enable twamp-reflector
sudo systemctl start twamp-reflector
```

### Check status:

```bash
sudo systemctl status twamp-reflector
```

### View live logs:

```bash
journalctl -u twamp-reflector -f
```

---

## 🧪 Debugging Packet Drops

Check for dropped UDP packets using:

```bash
netstat -su | grep -i drop
```

Increase system buffer if needed:

```bash
sudo sysctl -w net.core.rmem_max=8388608
```

---

## 📌 Notes

- Make sure port `868` (UDP) and `862` (TCP) are allowed by firewall.
- Reflector supports basic TWAMP timestamping using NTP format.
- Designed to respond to TWAMP tests sent once per second or more frequently.

---

## 📤 Logs

Logs are printed to `journalctl` when running as a service. If running manually, logs print to `stdout`.

---

Delhi5G3 (2405:200:802:497::4) - /usr/local/bin