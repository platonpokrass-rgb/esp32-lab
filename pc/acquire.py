import csv, queue, sys, threading, time
from collections import deque
from datetime import datetime, timezone, timedelta
import serial
from serial.tools import list_ports
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.widgets import TextBox

BAUD = 115200
WINDOW = 150
COLUMNS = ["pc_time_iso", "pc_epoch", "elapsed_s", "seq", "board_ms",
           "period_ms", "temp_c", "temp_ok", "light_raw", "light_pct"]

def find_port():
    for p in list_ports.comports():
        if any(k in (p.description or "").lower() + (p.device or "").lower()
               for k in ("usb", "cp210", "ch340", "uart")):
            return p.device
    sys.exit("Плата не найдена. Задай порт вручную: python3 acquire.py ПОРТ")

PORT = sys.argv[1] if len(sys.argv) > 1 else find_port()
ser = serial.Serial(PORT, BAUD, timeout=0.2)
inbox = queue.Queue()
stop = threading.Event()

def reader():
    while not stop.is_set():
        try:
            raw = ser.readline()
        except serial.SerialException:
            break
        if raw:
            inbox.put((time.time(), raw))

threading.Thread(target=reader, daemon=True).start()

def parse(text):
    if not (text.startswith("$") and "*" in text):
        return None
    body, _, chk = text[1:].rpartition("*")
    try:
        if sum(body.encode()) & 0xFF != int(chk):
            return None
        s, bms, pms, t, ok, raw = body.split(",")
        return dict(seq=int(s), board_ms=int(bms), period_ms=int(pms),
                    temp=float(t) if t else None, ok=int(ok), raw=int(raw))
    except ValueError:
        return None

name = datetime.now().strftime("cooling_%Y%m%d_%H%M%S.csv")
out = open(name, "x", newline="")
wr = csv.writer(out)
wr.writerow(COLUMNS)
tz = timezone(timedelta(seconds=-time.timezone))
t0 = None
last_seq = None
stat = {"ok": 0, "bad": 0, "lost": 0}
xs, ys, ls = deque(maxlen=WINDOW), deque(maxlen=WINDOW), deque(maxlen=WINDOW)

fig, (ax_t, ax_l) = plt.subplots(2, 1, sharex=True, figsize=(9, 6.5))
fig.subplots_adjust(bottom=0.2)
(lt,) = ax_t.plot([], [], "o-", ms=3, color="tab:red")
(ll,) = ax_l.plot([], [], "o-", ms=3, color="tab:blue")
ax_t.set_ylabel("Температура, °C")
ax_l.set_ylabel("Освещённость, %")
ax_l.set_xlabel("Время, с")
ax_t.grid(True)
ax_l.grid(True)
box = TextBox(fig.add_axes([0.22, 0.06, 0.2, 0.05]), "Период, с: ", initial="1.0")

def set_period(txt):
    try:
        sec = float(txt.replace(",", "."))
    except ValueError:
        return
    ser.write(("P=%.3f\r\n" % sec).encode())

box.on_submit(set_period)

def on_key(ev):
    k = (ev.key or "").lower()
    if k in ("s", "ы"):
        ser.write(b"START\r\n")
    elif k in ("x", "ч"):
        ser.write(b"STOP\r\n")

fig.canvas.mpl_connect("key_press_event", on_key)

def update(_):
    global t0, last_seq
    while not inbox.empty():
        ts, raw = inbox.get_nowait()
        text = raw.decode(errors="replace").strip()
        if text.startswith("#"):
            print(text, flush=True)
            continue
        f = parse(text)
        if f is None:
            if text:
                stat["bad"] += 1
            continue
        if last_seq is not None:
            if f["seq"] <= last_seq:
                stat["bad"] += 1
                continue
            stat["lost"] += f["seq"] - last_seq - 1
        last_seq = f["seq"]
        stat["ok"] += 1
        t0 = ts if t0 is None else t0
        el = ts - t0
        temp = f["temp"] if f["ok"] else float("nan")
        wr.writerow([datetime.fromtimestamp(ts, tz).isoformat(timespec="milliseconds"),
                     "%.3f" % ts, "%.3f" % el, f["seq"], f["board_ms"], f["period_ms"],
                     "" if f["temp"] is None else "%.2f" % f["temp"], f["ok"],
                     f["raw"], "%.1f" % (f["raw"] / 655.35)])
        out.flush()
        xs.append(el); ys.append(temp); ls.append(f["raw"] / 655.35)
    ax_t.set_title("S старт, X стоп | принято %d, отброшено %d, пропущено %d"
                   % (stat["ok"], stat["bad"], stat["lost"]))
    if xs:
        lt.set_data(xs, ys); ll.set_data(xs, ls)
        ax_t.relim(); ax_t.autoscale_view()
        ax_l.relim(); ax_l.autoscale_view()
    return lt, ll

ani = animation.FuncAnimation(fig, update, interval=200, cache_frame_data=False)
try:
    plt.show()
finally:
    stop.set(); ser.close(); out.close()
    print("Итог:", stat, "файл:", name)
