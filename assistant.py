import json
import os

import anthropic
from sqlalchemy import or_

import offline_bot

DEFAULT_MODEL = "claude-haiku-5-5"
_ctx = {}

SYSTEM_PROMPT = (
    "You are EduBot, a friendly assistant inside a Student Management System. "
    "Use the tools to look up real data. Never invent students, courses or numbers. "
    "If a name could match several records, ask which one the user means. "
    "Keep answers short and plain text only (no markdown, no asterisks)."
)

TOOLS = [
    {
        "name": "get_stats",
        "description": "Get the total number of students, courses and enrollments.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "find_students",
        "description": "Search students by name or email. Leave query empty to list all students.",
        "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}},
    },
    {
        "name": "find_courses",
        "description": "Search courses by code or name. Leave query empty to list all courses.",
        "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}},
    },
    {
        "name": "get_student_courses",
        "description": "List the courses one student is enrolled in.",
        "input_schema": {
            "type": "object",
            "properties": {"student_id": {"type": "integer"}},
            "required": ["student_id"],
        },
    },
    {
        "name": "get_course_students",
        "description": "List the students enrolled in one course.",
        "input_schema": {
            "type": "object",
            "properties": {"course_id": {"type": "integer"}},
            "required": ["course_id"],
        },
    },
    {
        "name": "enroll_student",
        "description": "Enroll a student in a course. Only use when the user clearly asks to enroll someone.",
        "input_schema": {
            "type": "object",
            "properties": {"student_id": {"type": "integer"}, "course_id": {"type": "integer"}},
            "required": ["student_id", "course_id"],
        },
    },
]


def configure(db, Student, Course, Enrollment):
    """Called once by app.py so this file can use the database models."""
    _ctx.update(db=db, Student=Student, Course=Course, Enrollment=Enrollment)


def run_tool(name, args):
    db = _ctx["db"]
    Student, Course, Enrollment = _ctx["Student"], _ctx["Course"], _ctx["Enrollment"]

    if name == "get_stats":
        return {
            "students": Student.query.count(),
            "courses": Course.query.count(),
            "enrollments": Enrollment.query.count(),
        }

    if name == "find_students":
        q = (args.get("query") or "").strip()
        query = Student.query
        if q:
            like = f"%{q}%"
            query = query.filter(or_(Student.name.ilike(like), Student.email.ilike(like)))
        return [
            {"id": s.id, "name": s.name, "email": s.email, "age": s.age,
             "courses_enrolled": len(s.enrollments)}
            for s in query.limit(50)
        ]

    if name == "find_courses":
        q = (args.get("query") or "").strip()
        query = Course.query
        if q:
            like = f"%{q}%"
            query = query.filter(or_(Course.name.ilike(like), Course.code.ilike(like)))
        return [
            {"id": c.id, "code": c.code, "name": c.name, "credits": c.credits,
             "students_enrolled": len(c.enrollments)}
            for c in query.limit(50)
        ]

    if name == "get_student_courses":
        student = db.session.get(Student, args.get("student_id"))
        if not student:
            return {"error": "Student not found"}
        return {
            "student": student.name,
            "courses": [{"id": e.course.id, "code": e.course.code, "name": e.course.name}
                        for e in student.enrollments],
        }

    if name == "get_course_students":
        course = db.session.get(Course, args.get("course_id"))
        if not course:
            return {"error": "Course not found"}
        return {
            "course": f"{course.code} {course.name}",
            "students": [{"id": e.student.id, "name": e.student.name}
                         for e in course.enrollments],
        }

    if name == "enroll_student":
        student = db.session.get(Student, args.get("student_id"))
        course = db.session.get(Course, args.get("course_id"))
        if not student or not course:
            return {"error": "Student or course not found"}
        if Enrollment.query.filter_by(student_id=student.id, course_id=course.id).first():
            return {"error": f"{student.name} is already enrolled in {course.code}"}
        db.session.add(Enrollment(student_id=student.id, course_id=course.id))
        db.session.commit()
        return {"success": True, "message": f"Enrolled {student.name} in {course.code}"}

    return {"error": f"Unknown tool: {name}"}


def offline_answer(history):
    """Free fallback that answers from the database without any AI service."""
    last = history[-1]["content"] if history else ""
    return offline_bot.offline_reply(last, **_ctx)


def chat_with_assistant(history):
    """history is a list like [{"role": "user", "content": "Hi"}]. Returns the reply text."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key or api_key.startswith("paste-"):
        return offline_answer(history)

    client = anthropic.Anthropic(api_key=api_key)
    model = os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL)
    messages = list(history)

    for _ in range(6):
        response = client.messages.create(
            model=model,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )
        if response.stop_reason != "tool_use":
            text = "".join(b.text for b in response.content if b.type == "text")
            return text or "Sorry, I have no answer for that."

        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in response.content:
            if block.type == "tool_use":
                try:
                    output = run_tool(block.name, block.input)
                except Exception as exc:
                    output = {"error": str(exc)}
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(output),
                })
        messages.append({"role": "user", "content": results})

    return  "Sorry, that took too many steps. Please try a simpler question."