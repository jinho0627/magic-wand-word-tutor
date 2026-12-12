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

    def is_full(self):
        """빈칸이 없고 다시 그릴 자리도 없으면 True"""
        return len(self.letters) >= len(self.word) and self.redraw_index is None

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
        """LCD 첫 줄: 문제 (단어의 영어 뜻). 정답 단어는 보여 주지 않는다."""
        return words.clue(self.word)

    def lcd_line1(self):
        """LCD 둘째 줄 기본 표시: 레벨 + 입력 칸. 예) L2 ST?P (? = 다시 그릴 자리)"""
        shown = list(self.letters) + ["_"] * (len(self.word) - len(self.letters))
        if self.redraw_index is not None and self.redraw_index < len(shown):
            shown[self.redraw_index] = "?"
        return f"L{self.level} {''.join(shown)}"[:16]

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
