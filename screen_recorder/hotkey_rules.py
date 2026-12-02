"""Extracted implementation; public mixin facade keeps the existing signature."""
import re
from collections import Counter

def _normalize_screenshot_capture_key_name(name):
    """Приводит названия keyboard к форме, пригодной для add_hotkey()."""
    normalized = re.sub(r"\s+", " ", str(name or "").strip().lower())
    aliases = {
        "left ctrl": "ctrl",
        "right ctrl": "ctrl",
        "control": "ctrl",
        "left shift": "shift",
        "right shift": "shift",
        "left alt": "alt",
        "right alt": "alt",
        "left windows": "windows",
        "right windows": "windows",
        "win": "windows",
        "printscreen": "print screen",
        "prtsc": "print screen",
        "prtscn": "print screen",
        "snapshot": "print screen",
        "escape": "esc",
        "return": "enter",
    }
    return aliases.get(normalized, normalized)


def hotkey_uses_print_screen(hotkey):
    """Определяет Print Screen в одиночной клавише или сочетании."""
    for part in str(hotkey or "").lower().split("+"):
        compact = re.sub(r"[\s_-]+", "", part)
        if compact in {"printscreen", "prtsc", "prtscn", "snapshot"}:
            return True
    return False


def hotkey_identities_overlap(first, second):
    if not first or len(first) != len(second):
        return False

    def describe(stroke):
        keys, sides = Counter(), Counter()
        for key in stroke:
            side, _, name = key.partition(" ")
            if side in ("left", "right") and name in ("ctrl", "alt", "shift", "windows"):
                keys[name] += 1
                sides[name, side] += 1
            else:
                keys[key] += 1
        return keys, sides

    # A plain Ctrl (or other modifier) can match either physical side.
    for left, right in zip(first, second):
        left_keys, left_sides = describe(left)
        right_keys, right_sides = describe(right)
        if left_keys != right_keys:
            return False
        required_sides = left_sides | right_sides
        for key, count in left_keys.items():
            if required_sides[key, "left"] + required_sides[key, "right"] > count:
                return False
    return True
