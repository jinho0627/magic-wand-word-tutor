"""Jetson <-> Uno / Nano Serial 통신 (Lab.1 Serial 통신 응용).

- Uno : 버튼 이벤트(EVT), 센서(SEN) 수신 + 액추에이터 명령 송신
- Nano: IMU 스트림 수신. 수신 시각(time.monotonic) 기준으로 링버퍼에 저장
버튼 이벤트와 IMU 는 다른 포트로 들어오므로 둘 다 Jetson 수신 시각으로 맞춰
'버튼1 누름 ~ 뗌' 구간의 IMU 를 잘라낸다.
"""
import collections
import queue
import threading
import time

try:
    from config import LCD_TO_TERMINAL
except ImportError:
    LCD_TO_TERMINAL = True

try:
    import serial
    import serial.tools.list_ports
except ImportError:  # 시뮬레이션 모드에서는 pyserial 없어도 됨
    serial = None


class _LineReader(threading.Thread):
    def __init__(self, ser, on_line):
        super().__init__(daemon=True)
        self.ser, self.on_line = ser, on_line
        self.running = True

    def run(self):
        buf = b""
        while self.running:
            try:
                chunk = self.ser.read(self.ser.in_waiting or 1)
            except Exception as e:  # 케이블 빠짐 등
                print("[serial] read error:", e)
                time.sleep(0.5)
                continue
            if not chunk:
                continue
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("ascii", "ignore").strip()
                if line:
                    try:
                        self.on_line(time.monotonic(), line)
                    except Exception as e:   # 깨진 줄 하나 때문에 수신이 멈추지 않게
                        print(f"[serial] 이해할 수 없는 줄 무시: {line!r} ({e})")


def open_port(port, baud):
    if serial is None:
        raise RuntimeError("pip install pyserial")
    try:
        s = serial.Serial(port, baud, timeout=0.05, exclusive=True)   # 같은 포트를 다른 main.py 가 쓰면 바로 오류
    except serial.SerialException as e:
        raise SystemExit(f"{port} 를 열 수 없습니다. 다른 터미널의 main.py·시리얼 모니터를 끄세요 "
                         f"(pkill -f main.py; pkill -f serial-monitor). 원인: {e}")
    time.sleep(2.0)  # Uno 는 포트 열 때 리셋됨
    return s


def autodetect_ports(uno_baud=9600, nano_baud=115200, wait=4.0, skip=()):
    """ttyACM* 를 열어 READY / IMU 문자열로 Uno·Nano 를 구분. skip = 이미 직접 지정한 포트 (열지 않음)."""
    import os
    skip = {os.path.realpath(p) for p in skip if p}
    ports = [p.device for p in serial.tools.list_ports.comports()]   # Linux ttyACM*/ttyUSB*, Windows COM*, macOS cu.*
    ports = [d for d in ports if "Bluetooth" not in d and "ttyS" not in d] or ports
    ports = [d for d in ports if os.path.realpath(d) not in skip]
    uno = nano = None
    for dev in ports:
        for baud in (nano_baud, uno_baud):
            try:
                s = serial.Serial(dev, baud, timeout=0.2, exclusive=True)
            except Exception as e:
                print(f"[포트] {dev} 를 열 수 없음 (다른 프로그램이 사용 중일 수 있음: {e})")
                break
            t0, text = time.time(), ""
            while time.time() - t0 < wait:
                text += s.read(256).decode("ascii", "ignore")
                if "IMU " in text or "READY NANO" in text:
                    nano = nano or dev
                    break
                if "READY" in text or "SEN " in text:
                    uno = uno or dev
                    break
            s.close()
            if dev in (uno, nano):
                break
    return uno, nano


class UnoLink:
    """events 큐에 ('B1', 1|0, t) / ('B2', 1|0, t) 를 넣고, 최신 조도는 light 로 보관 (센서 없으면 None)."""

    def __init__(self, port, baud=9600, log=None):
        self.ser = open_port(port, baud)
        self.events = queue.Queue()
        self.light, self.sensor_t = None, 0.0
        self.log = log
        self._lock = threading.Lock()
        self.on_reset = None              # Uno 가 실행 중에 재시작(READY)하면 부를 함수 (main.Agent 가 지정)
        self.opened_t = time.monotonic()
        self.reader = _LineReader(self.ser, self._on_line)
        self.reader.start()

    def _on_line(self, t, line):
        parts = line.split()
        if parts[0] == "EVT" and len(parts) == 3 and parts[1] in ("B1", "B2") and parts[2] in ("0", "1"):
            self.events.put((parts[1], int(parts[2]), t))
        elif parts[0] == "INFO":
            print("[uno]", line)                         # 예) INFO B1 idle=HIGH -> active-low
        elif parts[0] == "READY":
            if t - self.opened_t > 3.0:
                print("[uno] !! Uno 가 실행 중에 재시작됐습니다 (전원 흔들림·리셋·다른 프로그램이 포트를 엶). 화면을 다시 보냅니다.")
                if self.on_reset:
                    self.on_reset()
        elif parts[0] == "SEN" and len(parts) >= 2:
            lt = int(parts[1])
            self.light = None if lt < 0 else lt          # -1 = 조도센서 없음
            self.sensor_t = t
        elif parts[0] == "ERR":
            if "unknown WAND" in line:
                print("[uno] !! Uno 에 예전 펌웨어가 올라가 있습니다. arduino/uno_kit (또는 uno_desk) 를 다시 업로드하세요.")
            else:
                print("[uno]", line)

    def send(self, cmd: str):
        with self._lock:
            self.ser.write((cmd + "\n").encode("ascii", "ignore"))
        if LCD_TO_TERMINAL and getattr(self, "echo_lcd", True) and cmd.startswith("LCD "):
            print(f"    [LCD{cmd[4]}] {cmd[6:]}")
        if self.log:
            self.log(f"UNO<- {cmd}")

    def close(self):
        self.reader.running = False
        self.ser.close()


class NanoLink:
    """IMU 링버퍼 (최근 10초). slice(t0, t1) 로 구간 추출."""

    def __init__(self, port, baud=115200, seconds=10, rate=100):
        self.ser = open_port(port, baud)
        self.buf = collections.deque(maxlen=seconds * rate)
        self._lock = threading.Lock()
        self.reader = _LineReader(self.ser, self._on_line)
        self.reader.start()

    def _on_line(self, t, line):
        if not line.startswith("IMU "):
            return
        p = line.split()
        if len(p) != 8:
            return
        try:
            vals = [float(x) for x in p[2:]]
        except ValueError:
            return
        with self._lock:
            self.buf.append((t, vals))

    def slice(self, t0, t1):
        with self._lock:
            return [v for (t, v) in self.buf if t0 <= t <= t1]

    def close(self):
        self.reader.running = False
        self.ser.close()


class SimUno:
    """하드웨어 없이 테스트할 때 쓰는 가짜 Uno. 명령을 화면에 출력."""

    def __init__(self, log=None):
        self.events = queue.Queue()
        self.light = None   # 조도센서 없음. 시뮬레이션에서 l 명령으로 바꿀 수 있음
        self.log = log

    def send(self, cmd):
        print(f"    [UNO] {cmd}")
        if self.log:
            self.log(f"UNO<- {cmd}")

    def close(self):
        pass
