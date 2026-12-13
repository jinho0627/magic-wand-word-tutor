"""제스처 마법봉 영어 단어 학습 에이전트 - Jetson 메인 루프 (Perceive-Plan-Act-Report).

실행
  python main.py                     # 실제 하드웨어 + llama-server
  python main.py --rules             # LLM 대신 규칙 (비교·디버그용)
  python main.py --sim               # 하드웨어 없이 키보드로 테스트 (LLM 은 --rules 와 같이 쓰거나 서버 사용)

시뮬레이션 명령:  d T 0.93 (글자 T, 확신도 0.93 입력) / d - (좌우 흔들기 = 지우기) / s (판정, 버튼2) / x (지우기, 버튼2 길게)
                 l 60 (조도, 기본은 센서 없음) / q
"""
import argparse
import json
import time
from datetime import datetime

import config
from game.state import Lesson
from teacher.executor import Executor
from teacher.llm_client import LLMTeacher


class Agent:
    def __init__(self, uno, nano, recognizer, teacher, keyboard=False):
        self.uno, self.nano, self.rec, self.teacher = uno, nano, recognizer, teacher
        self.keyboard = keyboard   # Nano·제스처 모델 없이 버튼1 뗄 때 터미널에서 글자 입력
        self.s = Lesson()
        self.ex = Executor(uno, self.s)
        config.LOG_DIR.mkdir(exist_ok=True)
        self.logf = open(config.LOG_DIR / f"session_{datetime.now():%Y%m%d_%H%M%S}.jsonl", "a", encoding="utf-8")
        self.b1_t = self.b2_t = None
        if hasattr(uno, "on_reset"):
            uno.on_reset = self.resync

    def resync(self):
        """Uno 가 재시작되면 버튼 상태를 버리고 RGB·LCD 를 다시 보낸다."""
        self.b1_t = self.b2_t = None
        self.uno.send(f"WAND IDLE {self.s.led_brightness}")
        self.ex.refresh_lcd()

    def log(self, kind, **kw):
        kw.update(kind=kind, t=time.time())
        self.logf.write(json.dumps(kw, ensure_ascii=False) + "\n")
        self.logf.flush()

    def light(self):
        return self.uno.light

    # ---------- 시작 ----------
    def start(self):
        self.uno.send("OFF")
        self.uno.send(f"WAND IDLE {self.s.led_brightness}")   # 켜짐·대기 색
        self.s.new_word()
        self.ex.refresh_lcd("Hold B1 & draw")
        print(f"\n[문제] {self.s.lcd_line0()}  (정답 {self.s.word}, level {self.s.level})")

    # ---------- ① 인식 ----------
    def on_letter(self, seg=None, sim=None):
        if sim:
            L, conf, ms = sim[0], sim[1], 0.0
        else:
            if len(seg) < config.MIN_SAMPLES:
                if not self.ex.is_dark():
                    self.uno.send("BUZ BEEP")
                return
            from gesture.motion import is_real_motion
            moved, gpk, _ = is_real_motion(seg)
            if not moved:                      # 버튼만 눌리고 마법봉은 가만히 있음 = 유령 눌림
                print(f"  (움직임 없음: 각속도 최대 {gpk:.0f}도/초 → 버튼 잡음으로 보고 무시)")
                return
            L, conf, _, ms = self.rec.predict(seg)
        if L == config.ERASE_GESTURE:          # 좌우로 흔들기 = 직전 글자 지우기
            print(f"[인식] 흔들기(지우기)  확신도 {conf:.2f}  ({ms:.1f} ms)")
            self.on_erase()
            return
        if self.s.is_full():                    # 칸이 다 찼으면 더 받지 않음 (제스처 모드 대비)
            self.ex.refresh_lcd("Full: press B2")
            print(f"[인식] {L} (칸이 다 차서 무시, 버튼2 로 제출)")
            return
        self.s.add_letter(L, conf)
        self.ex.refresh_lcd(f"{self.s.lcd_line1()} {L}{int(conf * 100)}%")   # 예) L2 STO_ O95%
        print(f"[인식] {L}  확신도 {conf:.2f}  ({ms:.1f} ms)  입력={''.join(self.s.letters)}")
        ctx = self.s.context("letter", self.light())
        # 글자 입력 중에는 LLM 을 부르지 않는다 (호출 불필요 사례). 기록만 남김
        self.log("letter", letter=L, conf=conf, infer_ms=ms, ctx=ctx)

    # ---------- ② 계획 → ③ 행동 → ④ 보고 ----------
    def ask_teacher(self, event, t_press=None, before_act=None):
        ctx = self.s.context(event, self.light())
        print(f"[상황] {json.dumps(ctx, ensure_ascii=False)}")
        info = self.teacher.plan(ctx)
        if before_act:
            before_act()
        self.ex.result_shown = False
        results = []
        for c in info["calls"]:
            res = self.ex.run(c)
            results.append(res)
            print(f"[호출] {c['name']}({json.dumps(c['arguments'], ensure_ascii=False)}) -> {res}")
        for r in info["rejected"]:
            print(f"[거부] {r['call']}  이유: {r['why']}")
        if event == "submit" and not self.ex.result_shown:
            self.uno.send(f"WAND IDLE {self.s.led_brightness}")   # 판정 중 색 해제
        t_act = time.perf_counter()
        loop_ms = (t_act - t_press) * 1000 if t_press else None
        report = self.teacher.report(ctx, info, results)
        print(f"[보고] {report}")
        print(f"[시간] LLM {info['llm_ms']:.0f} ms, 버튼2→피드백 {loop_ms or 0:.0f} ms, "
              f"{info.get('tok_s') or 0:.1f} tok/s, source={info['source']}")
        self.log("decision", ctx=ctx, calls=info["calls"], rejected=info["rejected"], source=info["source"],
                 llm_ms=info["llm_ms"], tok_s=info.get("tok_s"), loop_ms=loop_ms, report=report,
                 error=info.get("error"))
        return info

    def on_submit(self, t_press):
        if not self.s.letters:
            self.ex.refresh_lcd("Draw first (B1)")
            print("  (입력한 글자가 없어 판정하지 않음. 버튼1 로 먼저 글자를 입력하세요)")
            return
        self.s.attempt += 1
        correct = self.s.is_correct()
        self.uno.send(f"WAND SEND {self.s.led_brightness}")       # 제출·판정 중 색
        # 컨텍스트는 이번 답 이전의 연속 기록으로 만들고, 함수 실행 전에 이번 결과를 집계
        self.ask_teacher("submit", t_press, before_act=lambda: self.s.record_result(correct))
        if self.s.word and not self.s.letters:
            print(f"\n[문제] {self.s.lcd_line0()}  (정답 {self.s.word}, level {self.s.level})")

    def on_erase(self):
        self.s.erase_last()
        self.ex.refresh_lcd("Erased")

    # ---------- 실제 하드웨어 루프 ----------
    def run(self):
        import queue
        self.start()
        while True:
            try:
                name, val, t = self.uno.events.get(timeout=0.1)
            except queue.Empty:
                continue
            start = self.b1_t if name == "B1" else self.b2_t
            held = f" ({t - start:.2f}초)" if not val and start is not None else ""
            print(f"  [버튼] {name} {'눌림' if val else '뗌'}{held}")   # 뗌 옆 = 누르고 있던 시간 (유령 눌림 진단용)
            if name == "B1" and val == 1:
                self.b1_t = t
                self.uno.send(f"WAND DRAW {self.s.led_brightness}")   # 글자 입력 중 색
            elif name == "B1" and val == 0 and self.b1_t is not None and t - self.b1_t < config.MIN_PRESS_SEC:
                self.b1_t = None                   # 너무 짧은 눌림 = 튐/실수 → 무시
                self.uno.send(f"WAND IDLE {self.s.led_brightness}")
                print("  (버튼1 이 너무 짧게 눌려 무시)")
            elif name == "B1" and val == 0 and self.b1_t is not None and self.keyboard:
                self.b1_t = None
                self.uno.send(f"WAND IDLE {self.s.led_brightness}")
                sim = self.ask_letter()
                if sim:
                    self.on_letter(sim=sim)
            elif name == "B1" and val == 0 and self.b1_t is not None:
                time.sleep(0.03)
                seg = self.nano.slice(self.b1_t, t)
                self.b1_t = None
                self.uno.send(f"WAND IDLE {self.s.led_brightness}")
                self.on_letter(seg)
            elif name == "B2" and val == 1:
                self.b2_t = t
            elif name == "B2" and val == 0 and self.b2_t is not None:
                held = t - self.b2_t
                self.b2_t = None
                if held >= config.LONG_PRESS_SEC:
                    self.on_erase()
                else:
                    self.on_submit(time.perf_counter())

    def ask_letter(self):
        """키보드 모드: 버튼1 을 떼면 그린 글자를 직접 입력 (예: 'T' 또는 'T 0.45', '-' = 흔들기=지우기).
        정해진 8글자와 '-' 만 받고, 잘못 치면 다시 묻는다. 그냥 Enter = 취소."""
        ok = " ".join(config.LETTERS)
        full = self.s.is_full()
        hint = "'-' (지우기) 만 가능, 칸이 다 찼어요" if full else f"{ok} 또는 - (지우기)"
        self.uno.echo_lcd = False             # 입력하는 동안 LCD 출력이 프롬프트를 끊지 않게
        try:
            while True:
                txt = input(f"  그린 글자 입력 [{hint}], Enter=취소: ").strip().split()
                if not txt:
                    print("  (입력 취소)")
                    return None
                conf = 0.95
                if len(txt) > 1:
                    try:
                        conf = min(max(float(txt[1]), 0.0), 1.0)
                    except ValueError:
                        print("  확신도는 0~1 숫자로 입력하세요. 예: T 0.45")
                        continue
                w = txt[0].upper()
                if w in ("-", "DEL"):
                    return config.ERASE_GESTURE, conf
                if len(w) != 1 or w not in config.LETTERS:
                    print(f"  '{txt[0]}' 은(는) 인식하는 글자가 아니에요. 한 글자만: {ok}")
                    continue
                if full:
                    print("  칸이 다 찼어요. 버튼2 로 제출하거나 '-' 로 마지막 글자를 지우세요.")
                    continue
                return w, conf
        finally:
            self.uno.echo_lcd = True

    # ---------- 시뮬레이션 루프 ----------
    def run_sim(self):
        self.start()
        while True:
            try:
                cmd = input("> ").strip().split()
            except EOFError:
                break
            if not cmd:
                continue
            c = cmd[0].lower()
            if c == "q":
                break
            elif c == "d" and len(cmd) >= 2:
                L = config.ERASE_GESTURE if cmd[1] in ("-", "del", "DEL") else cmd[1].upper()
                self.on_letter(sim=(L, float(cmd[2]) if len(cmd) > 2 else 0.95))
            elif c == "s":
                self.on_submit(time.perf_counter())
            elif c == "x":
                self.on_erase()
            elif c == "l":
                self.uno.light = None if int(cmd[1]) < 0 else int(cmd[1])
            else:
                print("명령: d <글자> [확신도] | s | x | l <조도, -1=없음> | q")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true")
    ap.add_argument("--rules", action="store_true", help="LLM 대신 규칙 기반 (비교용)")
    ap.add_argument("--llm-url", default=config.LLM_URL)
    ap.add_argument("--keyboard", action="store_true", help="Nano/제스처 모델 없이 버튼1 뗄 때 글자를 터미널에 입력")
    ap.add_argument("--uno", default=None)
    ap.add_argument("--nano", default=None)
    a = ap.parse_args()
    teacher = LLMTeacher(a.llm_url, use_rules_only=a.rules)

    if a.sim:
        from hw.serial_link import SimUno
        agent = Agent(SimUno(), None, None, teacher)
        agent.run_sim()
        return

    from hw.serial_link import NanoLink, UnoLink, autodetect_ports
    uno_p, nano_p = a.uno, a.nano
    if not uno_p or not nano_p:            # 하나만 직접 지정해도 나머지는 자동으로 찾는다
        found_uno, found_nano = autodetect_ports(config.UNO_BAUD, config.NANO_BAUD, skip=[uno_p, nano_p])
        uno_p, nano_p = uno_p or found_uno, nano_p or found_nano
    print(f"Uno={uno_p}  Nano={nano_p}")
    if not uno_p:
        raise SystemExit("Uno 를 찾지 못했습니다. --uno /dev/ttyACM0 (Windows 는 --uno COM3) 처럼 직접 지정하세요.")
    keyboard = a.keyboard or not nano_p or not config.GESTURE_ONNX.exists()
    rec = nano = None
    if keyboard:
        print("키보드 모드: 버튼1 을 눌렀다 떼면 터미널에 그린 글자를 입력합니다. (Nano 또는 제스처 모델 없음)")
    else:
        from gesture.recognizer import GestureRecognizer
        rec = GestureRecognizer()
        print(f"제스처 모델 provider: {rec.provider}")
        nano = NanoLink(nano_p, config.NANO_BAUD)
    agent = Agent(UnoLink(uno_p, config.UNO_BAUD), nano, rec, teacher, keyboard=keyboard)
    try:
        agent.run()
    except KeyboardInterrupt:
        agent.uno.send("OFF")


if __name__ == "__main__":
    main()
