"""레벨별 단어 목록 (보완 기획안 5장). config.LETTERS 로만 만들 수 있는 단어만 자동 사용."""
import random

import config

WORDS = {
    1: ["TOP", "POT", "PAN", "TEN", "PEN", "NET", "SET", "SAT", "NAP", "LOT", "ANT", "SEA", "EAT", "TEA", "SON", "OAT"],
    2: ["STOP", "SPOT", "POST", "NOTE", "PLAN", "SALT", "LATE", "NEST", "SEAL", "LOAN", "PAST", "TONE"],
    3: ["PLATE", "STONE", "PASTE", "PLANE", "SLEPT", "NOTES", "PLANT", "STEAL"],
}

SHAPE_HINT = {  # LCD 16자 제한, 영문만
    "A": "tent shape", "E": "3 bars comb", "L": "down + right", "N": "up diag up",
    "O": "big circle", "P": "stick + loop", "S": "snake curve", "T": "bar on top",
}


def words_for(level):
    ok = set(config.LETTERS)
    ws = [w for w in WORDS.get(level, []) if set(w) <= ok and len(w) <= config.MAX_WORD_LEN]
    return ws or [w for lv in WORDS.values() for w in lv if set(w) <= ok]


def pick(level, exclude=()):
    ws = [w for w in words_for(level) if w not in exclude] or words_for(level)
    return random.choice(ws)
