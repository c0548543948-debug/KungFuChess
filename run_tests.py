"""
מריץ את כל בדיקות הפרויקט בפקודה אחת.

    python run_tests.py          סיכום
    python run_tests.py -v       פירוט לכל בדיקה

למה צריך את זה ולא סתם `python -m unittest discover`:
ההרצה ללא ארגומנטים סורקת את כל התיקיות מהשורש, כולל venv/ ו-Lib/,
ומנסה לייבא ספריות צד-שלישי — מה שמייצר עשרות שגיאות שאינן קשורות
לקוד שלך. הקובץ הזה מגביל את הסריקה לשלוש חבילות הבדיקות בלבד.
"""
import sys
import unittest

TEST_DIRS = [
    "engine/tests",
    "client/tests",
    "rendering/tests",
]


def main() -> int:
    verbose = "-v" in sys.argv or "--verbose" in sys.argv

    loader = unittest.TestLoader()
    combined = unittest.TestSuite()

    print()
    for directory in TEST_DIRS:
        # top_level_dir="." כדי שהייבואים בסגנון "from client.state import ..."
        # יעבדו — בלעדיו פייתון מחפש את החבילות מתוך תיקיית הבדיקות עצמה.
        suite = loader.discover(start_dir=directory, top_level_dir=".")
        count = suite.countTestCases()
        print(f"  {directory:<20} {count:>4} בדיקות")
        combined.addTests(suite)

    total_label = "סה" + chr(34) + "כ"
    print(f"  {total_label:<20} {combined.countTestCases():>4}")
    print()

    result = unittest.TextTestRunner(verbosity=2 if verbose else 1).run(combined)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
