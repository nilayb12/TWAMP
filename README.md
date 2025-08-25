# TWAMP
My TWAMP &amp; TCP Echo implementation, on Python.

## TWAMP Packet Structure
### Client --> Responder:
| Field           | Size     | Data Source              | Notes                            |
| --------------- | -------- | ------------------------ | -------------------------------- |
| Sequence Number | 4 B      | `struct.pack("!I", seq)` | Unsigned int, network byte order |
| T1 Seconds      | 4 B      | `get_ntp_time()`         | NTP seconds part                 |
| T1 Fraction     | 4 B      | `get_ntp_time()`         | NTP fractional seconds part      |
| **TOTAL**       | **12 B** |                          | No padding, no extra fields      |
### Responder --> Client:
| Field           | Size     | Data Source                 | Notes                       |
| --------------- | -------- | --------------------------- | --------------------------- |
| Sequence Number | 4 B      | Copied from incoming packet | Matches request             |
| T1 Seconds      | 4 B      | Copied from incoming packet | Original client send time   |
| T1 Fraction     | 4 B      | Copied from incoming packet | Original client send time   |
| T2 Seconds      | 4 B      | `get_ntp_time()`            | Reflector receive time      |
| T2 Fraction     | 4 B      | `get_ntp_time()`            | Reflector receive time      |
| T3 Seconds      | 4 B      | `get_ntp_time()`            | Reflector transmit time     |
| T3 Fraction     | 4 B      | `get_ntp_time()`            | Reflector transmit time     |
| **TOTAL**       | **28 B** |                             | No padding, no extra fields |
