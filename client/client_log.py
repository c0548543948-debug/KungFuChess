"""
לוגים בצד הלקוח — דרישת שקופית 7 ("Store logs on both server and client side,
for all of the client/server activity").

הבעיה שזה פותר: הלקוח הדפיס כל הודעה נכנסת במלואה, כולל כל snapshot.
כשהשידור עבר ל-10Hz זה הפך ל-10 לוחות מלאים בשנייה על המסך, והודעות
חשובות כמו מזהה החדר שנוצר פשוט נבלעו.

הפתרון: הכול נכתב לקובץ, אבל למסך מגיעות רק הודעות משמעותיות.
"""
import json
import logging
import pathlib

LOG_DIR = pathlib.Path("client/logs")

# סוגי הודעות תכופים שלא מעניינים על המסך — רק בקובץ
NOISY_TYPES = {"snapshot", "motion", "move_result", "jump_result"}

_logger: logging.Logger | None = None


def get_logger() -> logging.Logger:
    """logger שכותב הכול לקובץ, בלי להדפיס למסך."""
    global _logger
    if _logger is not None:
        return _logger

    logger = logging.getLogger("client")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not logger.handlers:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(LOG_DIR / "client.log", encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s  %(levelname)-7s  %(message)s"))
        logger.addHandler(handler)

    _logger = logger
    return logger


def _compact(data: dict) -> str:
    """
    מקצר snapshot לשורה קריאה במקום לוח שלם.
    שאר ההודעות נרשמות במלואן.
    """
    if data.get("type") == "snapshot":
        snap = data.get("snapshot", {})
        pieces = snap.get("pieces", [])
        return (f"snapshot: {len(pieces)} כלים, "
                f"game_over={snap.get('game_over')}, winner={snap.get('winner')}")
    return json.dumps(data, ensure_ascii=False)


def log_incoming(data: dict) -> None:
    """רושם הודעה שהתקבלה מהשרת. מדפיס למסך רק אם היא משמעותית."""
    get_logger().info("<- %s", _compact(data))
    if data.get("type") not in NOISY_TYPES:
        pass  # ההדפסה למשתמש נעשית במקום שבו יש הקשר, לא כאן


def log_outgoing(data: dict) -> None:
    """רושם הודעה שנשלחה לשרת."""
    get_logger().info("-> %s", json.dumps(data, ensure_ascii=False))


def notify(message: str) -> None:
    """הודעה שכן מיועדת לעיני המשתמש — גם למסך וגם לקובץ."""
    get_logger().info("USER  %s", message)
    print(message)
