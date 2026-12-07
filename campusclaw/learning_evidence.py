import hashlib
import json

from .grade_import import SUBJECTS
from .http import ApiError

ACTIVITIES = {
    "recall": "回忆本科目最近学过的概念，合上资料写出要点，再对照教材检查。",
    "review": "复看最近一次本科目考试，圈出不会和不确定的题目，记录下次要问的问题。",
    "errors": "复习已记录的同科错题，解释原来的错误，并独立重做。",
    "practice": "选择本科目一道相关练习，独立尝试并记录步骤。",
    "check": "回看本周学习记录，核对完成情况，整理仍需向老师确认的问题。",
}


def evidence(rows, notes):
    if len({row["exam_id"] for row in rows}) > 100:
        raise ApiError(code=1101, message="所选范围超过 100 场考试，请缩小范围", status=400)
    courses = []
    for subject in SUBJECTS:
        selected = [row for row in rows if row["subject"] == subject and row["count"]]
        if not selected:
            continue
        points = [
            {
                "id": f"exam-{row['exam_id']}-{subject}",
                "exam_id": row["exam_id"],
                "title": row["title"],
                "score": row["score"],
                "maximum": row["maximum"],
                "percent": row["percent"],
            }
            for row in selected
        ]
        change = round(points[-1]["score"] - points[-2]["score"], 2) if len(points) > 1 else None
        delta = round(points[-1]["percent"] - points[-2]["percent"], 2) if len(points) > 1 else None
        courses.append(
            {
                "subject": subject,
                "points": points,
                "latest_percent": points[-1]["percent"],
                "change": change,
                "percent_change": delta,
                "declining": len(points) >= 3
                and points[-1]["percent"] < points[-2]["percent"] < points[-3]["percent"],
                "sample_count": len(points),
            }
        )
    order = {name: i for i, name in enumerate(SUBJECTS)}
    priorities = sorted(
        courses,
        key=lambda item: (
            item["latest_percent"],
            item["percent_change"] if item["percent_change"] is not None else 0,
            order[item["subject"]],
        ),
    )[:3]
    applicable = {course["subject"] for course in courses}
    note_data = [
        {
            "id": note["id"],
            "subject": note["subject"],
            "version": note["version"],
            "question": note["question"],
            "own_answer": note["own_answer"],
            "cause": note["cause"],
            "tags": note["tags"],
            "status": note["status"],
        }
        for note in notes
        if note["subject"] in applicable
    ][:10]
    return {
        "courses": courses,
        "priorities": [course["subject"] for course in priorities],
        "notes": note_data,
    }


def digest(snapshot):
    return hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
