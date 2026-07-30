"""
גיבוב ואימות סיסמאות.

עד היום הסיסמה נשמרה ב-SQLite כטקסט גלוי, והאימות היה השוואת מחרוזות.
דליפה אחת של קובץ המסד הייתה חושפת את כל הסיסמאות — ומכיוון שאנשים
משתמשים באותה סיסמה בכמה שירותים, הנזק חורג מהמשחק.

בחירת האלגוריתם: hashlib.scrypt מהספרייה הסטנדרטית של פייתון.
    - אין תלות חיצונית להתקין, ולכן אין שאלה של "באיזו סביבה זה מותקן"
    - memory-hard: קשה להאצה בכרטיס מסך, בניגוד ל-pbkdf2
    - נמדד כ-50ms לגיבוב. האיטיות מכוונת — היא מה שהופך ניחוש המוני ליקר

הפורמט מתאר את עצמו:
    scrypt$<n>$<r>$<p>$<salt_hex>$<hash_hex>
כך שאפשר יהיה להגדיל את פרמטרי העבודה בעתיד בלי לשבור סיסמאות קיימות.
"""
import hashlib
import hmac
import os

ALGORITHM = "scrypt"

# פרמטרי העבודה. n הוא עלות המעבד והזיכרון; הכפלתו מכפילה את שניהם.
SCRYPT_N = 2 ** 14      # 16384
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
KEY_BYTES = 32


def hash_password(plain: str) -> str:
    """מגבב סיסמה עם salt אקראי חדש. שתי קריאות לאותה סיסמה יחזירו ערכים שונים."""
    salt = os.urandom(SALT_BYTES)
    key = hashlib.scrypt(plain.encode("utf-8"), salt=salt,
                         n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=KEY_BYTES)
    return f"{ALGORITHM}${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${key.hex()}"


def verify_password(plain: str, stored: str) -> bool:
    """
    בודק סיסמה מול הערך השמור.

    תומך גם בערך ישן בטקסט גלוי, כדי לאפשר מעבר הדרגתי של משתמשים
    קיימים — ראה is_legacy_plaintext.
    """
    if not stored:
        return False

    if is_legacy_plaintext(stored):
        # compare_digest ולא ==, כדי שזמן ההשוואה לא יסגיר כמה תווים תאמו
        return hmac.compare_digest(plain, stored)

    try:
        algorithm, n, r, p, salt_hex, key_hex = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        candidate = hashlib.scrypt(
            plain.encode("utf-8"), salt=bytes.fromhex(salt_hex),
            n=int(n), r=int(r), p=int(p), dklen=len(bytes.fromhex(key_hex)))
    except (ValueError, TypeError):
        return False

    return hmac.compare_digest(candidate, bytes.fromhex(key_hex))


def is_legacy_plaintext(stored: str) -> bool:
    """
    האם הערך השמור הוא סיסמה ישנה בטקסט גלוי.
    כל ערך מגובב מתחיל בשם האלגוריתם ואחריו $.
    """
    return not stored.startswith(ALGORITHM + "$")


def needs_upgrade(stored: str) -> bool:
    """
    האם כדאי לגבב מחדש בכניסה המוצלחת הבאה.
    נכון גם לסיסמאות ישנות בטקסט גלוי וגם לגיבוב בפרמטרים מיושנים.
    """
    if is_legacy_plaintext(stored):
        return True
    try:
        _, n, r, p, _, _ = stored.split("$")
        return (int(n), int(r), int(p)) != (SCRYPT_N, SCRYPT_R, SCRYPT_P)
    except ValueError:
        return True