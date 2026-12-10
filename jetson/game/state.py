"""학습 진행 상태 + LLM 에 넘길 컨텍스트(보완 기획안 3.1) 생성."""
from dataclasses import dataclass, field

import config
from game import words


@dataclass
class Lesson:
    level: int = 1
    word: str = ""
    letters: list = field(default_factory=list)   # 입력 글자
    confs: list = field(default_factory=list)     # 글자별 확신도
    attempt: int = 0
    streak_correct: int = 0
    streak_wrong: int = 0
    solved: bool = False          # 이 단어를 이미 맞혔는지 (연속 정답 중복 집계 방지)
    redraw_index: int | None = None
    led_brightness: int = 255
    sound: str = "buzzer"
    history: list = field(default_factory=list)

    def new_word(self):
        self.word = words.pick(self.level, exclude=self.history[-5:])
        self.history.append(self.word)
        self.letters, self.confs = [], []
        self.attempt, self.solved, self.redraw_index = 0, False, None

    def add_letter(self, L, conf):
        if self.redraw_index is not None and self.redraw_index < len(self.letters):
            self.letters[self.redraw_index], self.confs[self.redraw_index] = L, conf
        elif len(self.letters) < len(self.word):
            self.letters.append(L); self.confs.append(conf)
        self.redraw_index = None

    def erase_last(self):
        if self.letters:
            self.letters.pop(); self.confs.pop()
        self.redraw_index = None

    def is_correct(self):
        return "".join(self.letters) == self.word

    def record_result(self, correct):
        if correct:
            if not self.solved:
                self.streak_correct += 1
            self.streak_wrong, self.solved = 0, True
        else:
            self.streak_wrong += 1
            self.streak_correct = 0

    def lcd_line0(self):
        shown = list(self.letters) + ["_"] * (len(self.word) - len(self.letters))
        if self.redraw_index is not None and self.redraw_index < len(shown):
            shown[self.redraw_index] = "?"
        return f"L{self.level} {self.word} {''.join(shown)}"[:16]

    def context(self, event, light):
        return {
            "event": event,                               # submit | letter
            "target_word": self.word,
            "input_letters": list(self.letters),
            "letter_conf": [round(c, 2) for c in self.confs],
            "is_correct": self.is_correct() if event == "submit" else None,
            "attempt": self.attempt,
            "streak": {"correct": self.streak_correct, "wrong": self.streak_wrong},
            "level": self.level,
            "light": light,                               # 조도 0~1023, 센서 없으면 null
            "feedback": {"led_brightness": self.led_brightness, "sound": self.sound},
        }
