import sys, select, time, math
from machine import Pin, ADC
import onewire, ds18x20

DS_PIN, LDR_PIN = 4, 34
CONVERT_MS = 750
P_MIN, P_MAX = 200, 60000

ds = ds18x20.DS18X20(onewire.OneWire(Pin(DS_PIN)))
roms = ds.scan()
ldr = ADC(Pin(LDR_PIN))
ldr.atten(ADC.ATTN_11DB)

poll = select.poll()
poll.register(sys.stdin, select.POLLIN)

period_ms = 1000
running = True
seq = 0
buf = ""
phase = "idle"
t_next = time.ticks_ms()
t_ready = 0

def send(msg):
    print(msg)

def frame(temp, ok, raw):
    global seq
    seq += 1
    body = "%d,%d,%d,%s,%d,%d" % (seq, time.ticks_ms(), period_ms,
                                  "" if temp is None else "%.2f" % temp, ok, raw)
    return "$%s*%d" % (body, sum(body.encode()) & 0xFF)

def command(line):
    global period_ms, running
    line = line.strip().upper()
    if line.startswith("P="):
        try:
            sec = float(line[2:])
            if math.isnan(sec) or math.isinf(sec):
                raise ValueError
            ms = int(sec * 1000)
        except (ValueError, OverflowError):
            send("# ERR bad value")
            return
        if ms < P_MIN or ms > P_MAX:
            send("# ERR range %d..%d ms" % (P_MIN, P_MAX))
            return
        period_ms = ms
        send("# OK period=%.3f s" % (ms / 1000))
    elif line == "START":
        running = True
        send("# OK start")
    elif line == "STOP":
        running = False
        send("# OK stop")
    elif line:
        send("# ERR unknown")

send("# ready ds=%d roms=%d ldr=%d" % (DS_PIN, len(roms), LDR_PIN))

while True:
    while poll.poll(0):
        ch = sys.stdin.read(1)
        if not ch:
            break
        if ch in "\r\n":
            line, buf = buf, ""
            command(line)
        else:
            buf += ch
    now = time.ticks_ms()
    if phase == "idle" and running and time.ticks_diff(now, t_next) >= 0:
        try:
            ds.convert_temp()
            phase = "converting"
            t_ready = time.ticks_add(now, CONVERT_MS)
        except Exception:
            send(frame(None, 0, ldr.read_u16()))
            t_next = time.ticks_add(now, period_ms)
    elif phase == "converting" and time.ticks_diff(now, t_ready) >= 0:
        try:
            temp = ds.read_temp(roms[0])
            ok = 0 if temp == 85.0 else 1
        except Exception:
            temp, ok = None, 0
        send(frame(temp, ok, ldr.read_u16()))
        phase = "idle"
        t_next = time.ticks_add(now, max(period_ms - CONVERT_MS, 0))
    time.sleep_ms(10)
