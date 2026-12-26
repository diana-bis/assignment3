"""Shared adjustments for outlines recorded before the current teaching rules."""
import json
import re

from deckgen.catalog import DATA

TEACHING = {
    "blocks": ("שכתוב ידני של פורמט ההודעות", "הפעלת הכלי, סדר ההודעות והטיפול בשגיאות"),
    "graph": ("ניהול ידני של מעברים ועדכוני מצב", "הגדרת המצב, הצמתים ותנאי הניתוב"),
    "agent": ("כתיבת לולאת המודל והכלים", "בחירת הכלים, מגבלת הצעדים ובדיקת התשובה"),
    "deep": ("הקמת תכנון, קבצים וטעינת מיומנויות", "הרשאות, תוכן המיומנות ואימות התוצרים"),
}


def current_rules(data):
    """Copy a recorded outline, adding only what later Skill rules require.

    The files on disk stay untouched as evidence of the original model output.
    """
    # Some recordings contain stray Arabic or Cyrillic letters, which are now rejected.
    data = json.loads(re.sub("[\u0400-\u04ff\u0600-\u06ff]", "", json.dumps(data, ensure_ascii=False)))
    for slide in data["slides"]:
        level = slide.get("level")
        if slide["type"] == "code":
            slide["code"] = (DATA / "examples" / f"{level}.py").read_text(encoding="utf-8").strip()
            # Long introductions used to clip the code panel, which is now rejected.
            slide["content"] = [line[:80] for line in slide["content"][:2]]
        elif slide["type"] == "application":
            slide["saves"], slide["developer"] = TEACHING[level]
        elif slide["type"] == "mechanism" and level == "blocks":
            slide["api"] = ["ChatOpenAI", "@tool", "bind_tools"]
            slide["content"] = ["המודל מחזיר AIMessage והקוד מחזיר לו ToolMessage"]
        elif slide["type"] == "mechanism" and level == "deep":
            slide["api"] = ["create_deep_agent", "write_todos"]
            slide["content"] = ["תכנון, קבצים והאצלה לסוכן משנה לפי הצורך"]
        elif slide["type"] == "mechanism":
            slide["api"] = [{"graph": "StateGraph", "agent": "create_agent"}[level]]
    return data
