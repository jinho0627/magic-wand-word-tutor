"""레벨별 문제 (단어 + 뜻 힌트). config.LETTERS 로만 만들 수 있는 단어만 자동 사용.

문제 방식: LCD 첫 줄에 영어 뜻(16자 이내)을 보여 주고, 학습자가 그 뜻의 단어를 마법봉으로 써서 맞힌다.
"""
import random

import config

WORDS = {   # 단어: LCD 첫 줄 뜻 (16자 이내, 영문만)
    1: {
        "TOP": "Opposite of down", "POT": "Cook soup in it", "PAN": "Fry eggs in it",
        "TEN": "Number after 9", "PEN": "Write with it", "NET": "Catch fish in it",
        "SAT": "Past of sit", "NAP": "Short sleep", "ANT": "Tiny insect",
        "SEA": "Big salt water", "EAT": "Have a meal", "TEA": "Hot leaf drink",
        "SON": "Boy child", "OAT": "Horse grain",
    },
    2: {
        "STOP": "Opposite of go", "SPOT": "Small dot", "NOTE": "Short message",
        "PLAN": "Idea for future", "SALT": "White and salty", "LATE": "Not on time",
        "NEST": "Bird's home", "LOAN": "Borrowed money", "PAST": "Before now",
        "LAST": "Not first", "SEAL": "Sea animal barks",
    },
    3: {
        "PLATE": "Dish for food", "STONE": "Small rock", "PLANE": "Flies in the sky",
        "SLEPT": "Past of sleep", "PLANT": "Green, it grows", "STEAL": "Take, not yours",
        "TOAST": "Hot bread", "PASTE": "Tooth ____",
    },
}

SHAPE_HINT = {  # LCD 16자 제한, 영문만
    "A": "tent shape", "E": "3 bars comb", "L": "down + right", "N": "up diag up",
    "O": "big circle", "P": "stick + loop", "S": "snake curve", "T": "bar on top",
}


def _ok(w):
    return set(w) <= set(config.LETTERS) and len(w) <= config.MAX_WORD_LEN


def words_for(level):
    ws = [w for w in WORDS.get(level, {}) if _ok(w)]
    return ws or [w for lv in WORDS.values() for w in lv if _ok(w)]


def clue(word):
    for lv in WORDS.values():
        if word in lv:
            return lv[word][:16]
    return f"{len(word)} letters"


def pick(level, exclude=()):
    ws = [w for w in words_for(level) if w not in exclude] or words_for(level)
    return random.choice(ws)


if __name__ == "__main__":   # 목록 점검: python -m game.words
    for lv, d in WORDS.items():
        for w, c in d.items():
            assert len(c) <= 16, (w, c)
            print(lv, w, f"[{c}]", "OK" if _ok(w) else "제외(글자 목록 밖)")
