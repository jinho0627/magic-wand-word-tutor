"""검증된 함수 호출 → Uno Serial 명령 (③ 행동)."""
import threading

import config
from game.words import SHAPE_HINT

MSG_SEC = 2.5   # LCD 둘째 줄 안내 문구를 보여 주는 시간. 지나면 입력 칸 표시로 돌아감



class Executor:
    def __init__(self, uno, lesson):
        self.uno, self.s = uno, lesson
        self._msg_token = 0
        self._msg_active = False
        self.result_shown = False   # 이번 판정에서 맞음/틀림 색을 보냈는지

    # ---- 공통 피드백 ----
    # 봉 끝 RGB: WAND 상태색 (밝기 = set_feedback 의 led_brightness, Uno 가 조도에 따라 한 번 더 자동 조절)
    # 책상: 정답 = 초록 LED + 진동 1번, 오답 = 빨강 LED + 진동 2번 (+ 밝을 때만 부저. 어두우면 부저 끔)
    def success_fx(self):
        self.result_shown = True
        self.uno.send(f"WAND RIGHT {self.s.led_brightness}")
        self.uno.send("DESK RIGHT")
        self.uno.send("VIB 1 200")          # 정답: 짧게 1번 (오답은 2번)

    def error_fx(self):
        self.result_shown = True
        self.uno.send(f"WAND WRONG {self.s.led_brightness}")
        self.uno.send("DESK WRONG")
        if not self.is_dark():
            self.uno.send("BUZ ERR")
        self.uno.send("VIB 2 200")

    def is_dark(self):
        """지금 조도 센서 값이 어두움 기준(config.DARK_LIGHT)보다 낮으면 True. 센서 없으면 밝음으로 봄."""
        light = self.uno.light
        return light is not None and light < config.DARK_LIGHT

    def redraw_fx(self):
        pass                                # 정답이지만 확신도 낮음: LCD 안내만

    def refresh_lcd(self, line1=None):
        """첫 줄 = 문제(뜻). 둘째 줄 = line1 안내 문구를 MSG_SEC 동안 보여 준 뒤 입력 칸(L1 TO_)으로 복귀.
        line1 없이 부르면 안내 문구가 떠 있는 동안은 그대로 두고, 아니면 입력 칸을 다시 그린다."""
        self.uno.send(f"LCD 0 {self.s.lcd_line0()}")
        if line1 is None:
            if not self._msg_active:
                self.uno.send(f"LCD 1 {self.s.lcd_line1()}")
            return
        self._msg_token += 1
        token, self._msg_active = self._msg_token, True
        self.uno.send(f"LCD 1 {line1[:16]}")

        def restore():
            if token == self._msg_token:
                self._msg_active = False
                self.uno.send(f"LCD 1 {self.s.lcd_line1()}")
        t = threading.Timer(MSG_SEC, restore)
        t.daemon = True
        t.start()

    # ---- 함수 ----
    def run(self, call):
        fn = getattr(self, "fn_" + call["name"])
        return fn(**call["arguments"])

    def fn_set_feedback(self, led_brightness, sound):
        self.s.led_brightness, self.s.sound = led_brightness, sound
        return {"ok": True, "led_brightness": led_brightness, "sound": sound}

    def fn_praise(self, message):
        self.refresh_lcd(message)
        self.success_fx()
        return {"ok": True, "shown": message}

    def fn_request_redraw(self, letter_index, reason):
        self.s.redraw_index = letter_index
        if reason == "wrong_letter":
            self.error_fx()
            msg = f"Redraw #{letter_index + 1}"
        else:
            self.redraw_fx()
            msg = f"Try #{letter_index + 1} again"
        self.refresh_lcd(msg)
        return {"ok": True, "waiting_letter_index": letter_index}

    def fn_give_hint(self, letter_index, style):
        L = self.s.word[letter_index]
        text = f"#{letter_index + 1}:{SHAPE_HINT.get(L, 'think again')}" if style == "shape" else f"#{letter_index + 1} is '{L}'"
        self.s.redraw_index = letter_index
        self.error_fx()
        self.refresh_lcd(text[:16])
        return {"ok": True, "hint": text}

    def fn_set_difficulty(self, level):
        old, solved, up = self.s.word, self.s.solved, level > self.s.level
        self.s.level = level
        self.s.streak_correct = self.s.streak_wrong = 0
        self.s.new_word()
        # 레벨이 내려가는 경우(못 맞힘)는 정답을 알려 준다
        self.refresh_lcd(f"Level {level}!" if up or solved else f"Ans {old}>Lv{level}")
        return {"ok": True, "level": level, "new_word": self.s.word}

    def fn_next_word(self):
        old, solved = self.s.word, self.s.solved
        self.s.new_word()
        if solved:
            self.refresh_lcd()                       # 칭찬 문구가 끝나면 새 문제 입력 칸
        else:
            self.refresh_lcd(f"Answer: {old}")       # 못 맞히고 넘어가면 정답 공개
        return {"ok": True, "new_word": self.s.word}
