"""
ציור טקסט על התמונה, עם תמיכה בעברית.

הבעיה: cv2.putText משתמש בפונטי Hershey שתומכים ב-ASCII בלבד. כל תו
עברי מצויר כסימן שאלה — ולא אחד לתו אלא אחד לכל בית UTF-8, כך ש-
"זה לא הכלי שלך" מופיע על המסך כ-"?????? ???? ??????".
זה נוגע גם לשמות משתמשים בעברית.

הפתרון: אם Pillow זמין, מציירים דרכו עם פונט מערכת שתומך בעברית.
אם לא — נופלים חזרה ל-cv2 עם טקסט מסונן ל-ASCII, כדי שלפחות
לא יופיעו סימני שאלה מבלבלים.
"""
import pathlib

import cv2
import numpy as np

try:
    from PIL import Image, ImageDraw, ImageFont
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# פונטים נפוצים שמכילים אותיות עבריות, לפי סדר עדיפות
_FONT_CANDIDATES = [
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/david.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]

_font_path: str | None = None
_font_cache: dict = {}
_probed = False


def _find_font() -> str | None:
    global _font_path, _probed
    if _probed:
        return _font_path
    _probed = True

    if PIL_AVAILABLE:
        for candidate in _FONT_CANDIDATES:
            if pathlib.Path(candidate).exists():
                _font_path = candidate
                break
    return _font_path


def unicode_supported() -> bool:
    """האם אפשר לצייר עברית בפועל."""
    return PIL_AVAILABLE and _find_font() is not None


def _get_font(size: int):
    if size not in _font_cache:
        _font_cache[size] = ImageFont.truetype(_find_font(), size)
    return _font_cache[size]


def _ascii_safe(text: str) -> str:
    """
    משאיר רק תווים שפונטי Hershey יודעים לצייר.
    עדיף להשמיט מאשר להציג שורה של סימני שאלה.
    """
    cleaned = "".join(ch if 32 <= ord(ch) < 127 else "" for ch in text).strip()
    return cleaned or "?"


def put_text(img: np.ndarray, text: str, x: int, y: int,
             size: int = 18, color: tuple = (255, 255, 255, 255),
             thickness: int = 1) -> np.ndarray:
    """
    מצייר טקסט על מערך התמונה ומחזיר אותו.
    x, y הם הפינה השמאלית-תחתונה של הטקסט, כמו ב-cv2.putText.
    """
    if not text:
        return img

    is_ascii = all(ord(ch) < 128 for ch in text)

    # ASCII פשוט — cv2 מהיר יותר ואין סיבה לעבור דרך PIL
    if is_ascii or not unicode_supported():
        cv2.putText(img, text if is_ascii else _ascii_safe(text),
                    (x, y), cv2.FONT_HERSHEY_SIMPLEX, size / 26.0,
                    color, thickness, cv2.LINE_AA)
        return img

    # טקסט עם עברית — דרך PIL
    channels = img.shape[2]
    mode = "RGBA" if channels == 4 else "RGB"

    # OpenCV עובד ב-BGR ו-PIL ב-RGB, לכן הופכים את שלושת הערוצים הראשונים
    swapped = img[..., [2, 1, 0] + ([3] if channels == 4 else [])]
    pil_img = Image.fromarray(swapped, mode)
    draw = ImageDraw.Draw(pil_img)

    b, g, r = color[0], color[1], color[2]
    fill = (r, g, b, color[3]) if channels == 4 else (r, g, b)

    # cv2 ממקם לפי קו הבסיס, PIL לפי הפינה העליונה של תיבת הטקסט.
    # חיסור גודל הפונט אינו מדויק — צריך את ה-ascent האמיתי, אחרת
    # אותיות עבריות נחתכות מלמעלה.
    font = _get_font(size)
    ascent, _descent = font.getmetrics()
    draw.text((x, y - ascent), text, font=font, fill=fill)

    result = np.array(pil_img)
    img[...] = result[..., [2, 1, 0] + ([3] if channels == 4 else [])]
    return img
