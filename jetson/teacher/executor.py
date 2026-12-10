"""검증된 함수 호출 → Uno Serial 명령 (③ 행동). 조도에 따른 피드백 조합은 보완 기획안 4장 표 그대로."""
import config
from game.words import SHAPE_HINT



class Executor:
    def __init__(self, uno, lesson):
        self.uno, self.s = uno, lesson
        self.result_shown = False   # 이번 판정에서 맞음/틀림 색을 보냈는지

    # ---- 공통 피드백 ----
    # 봉 끝 RGB: WAND 상태색 (밝기 = set_feedback 의 led_brightness)
    # 책상: 정답 = 초록 LED 최대 밝기, 오답 = 빨강 LED + 부저 (어두우면 부저 대신 진동)
    def success_fx(self):
        self.result_shown = True
        self.uno.send(f"WAND RIGHT {self.s.led_brightness}")
        self.uno.send("DESK RIGHT")
        if self.s.sound == "vibration":
            self.uno.send("VIB 1 150")

    def error_fx(self):
        self.result_shown = True
        self.uno.send(f"WAND WRONG {self.s.led_brightness}")
        self.uno.send("DESK WRONG")
        if self.s.sound == "buzzer":
            self.uno.send("BUZ ERR")
        else:
            self.uno.send("VIB 2 200")

    def redraw_fx(self):
        self.uno.send("VIB 1 150")          # 정답이지만 확신도 낮음: 진동으로 다시 그리기 알림

    def refresh_lcd(self, line1=None):
        self.uno.send(f"LCD 0 {self.s.lcd_line0()}")
        if line1 is not None:
            self.uno.send(f"LCD 1 {line1}")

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
        self.s.level = level
        self.s.streak_correct = self.s.streak_wrong = 0
        self.s.new_word()
        self.uno.send("VIB 2 120")
        self.refresh_lcd(f"Level {level}!")
        return {"ok": True, "level": level, "new_word": self.s.word}

    def fn_next_word(self):
        self.s.new_word()
        self.refresh_lcd()
        return {"ok": True, "new_word": self.s.word}
