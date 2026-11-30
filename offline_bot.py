import re


def _find_courses(text, courses):
    return [c for c in courses if c.code.lower() in text or c.name.lower() in text]


def _find_students(text, students):
    exact = [s for s in students if s.name.lower() in text]
    if exact:
        return exact
    words = set(re.findall(r"[a-z0-9]+", text))
    matches = []
    for s in students:
        tokens = re.findall(r"[a-z0-9]+", s.name.lower())
        if any(len(t) >= 3 and t in words for t in tokens):
            matches.append(s)
    return matches


HELP = (
    "I'm EduBot (offline mode). Try asking:\n"
    "- How many students do we have?\n"
    "- Which students are not enrolled in any course?\n"
    "- Which courses have no students?\n"
    "- Who is enrolled in CS101?\n"
    "- What courses is Sajid taking?\n"
    "- Enroll Sajid in CS101\n"
    "- List all students / List all courses"
)


def offline_reply(message, db, Student, Course, Enrollment):
    text = message.lower().strip()
    students = Student.query.order_by(Student.name).all()
    courses = Course.query.order_by(Course.code).all()
    found_courses = _find_courses(text, courses)
    found_students = _find_students(text, students)

    # 1. Greetings and help
    if text in ("hi", "hello", "hey", "help", "help me") or text.startswith(("hi ", "hello ")):
        return "Hello! " + HELP

    # 2. Enroll action ("enroll" only, not "enrolled")
    if re.search(r"\b(enroll|register)\b", text) and not re.search(r"\b(who|which|how many)\b", text):
        if not found_students or not found_courses:
            return "Tell me both names, like: Enroll Sajid in CS101."
        if len(found_students) > 1:
            names = ", ".join(s.name for s in found_students)
            return f"I found several students ({names}). Please type the full name."
        if len(found_courses) > 1:
            names = ", ".join(c.code for c in found_courses)
            return f"I found several courses ({names}). Please use the course code."
        student, course = found_students[0], found_courses[0]
        if Enrollment.query.filter_by(student_id=student.id, course_id=course.id).first():
            return f"{student.name} is already enrolled in {course.code}."
        db.session.add(Enrollment(student_id=student.id, course_id=course.id))
        db.session.commit()
        return f"Done! Enrolled {student.name} in {course.code} - {course.name}."

    # 3. Students without courses
    if "student" in text and any(k in text for k in ("not enrolled", "no course", "without", "not taking")):
        free = [s.name for s in students if not s.enrollments]
        if not free:
            return "Every student is enrolled in at least one course."
        return f"Students with no courses ({len(free)}): " + ", ".join(free)

    # 4. Courses without students
    if "course" in text and any(k in text for k in ("no student", "empty", "nobody", "no one")):
        empty = [f"{c.code} {c.name}" for c in courses if not c.enrollments]
        if not empty:
            return "Every course has at least one student."
        return f"Courses with no students ({len(empty)}): " + ", ".join(empty)

    # 5. Who is in a course
    if found_courses and any(k in text for k in ("who", "student", "enrolled", "list")):
        lines = []
        for c in found_courses:
            names = [e.student.name for e in c.enrollments]
            if names:
                lines.append(f"{c.code} {c.name} has {len(names)} student(s): " + ", ".join(names))
            else:
                lines.append(f"{c.code} {c.name} has no students yet.")
        return "\n".join(lines)

    # 6. A student's courses
    if found_students and any(k in text for k in ("course", "taking", "enrolled", "studying", "class")):
        lines = []
        for s in found_students:
            names = [f"{e.course.code} {e.course.name}" for e in s.enrollments]
            if names:
                lines.append(f"{s.name} is taking: " + ", ".join(names))
            else:
                lines.append(f"{s.name} is not enrolled in any course yet.")
        return "\n".join(lines)

    # 7. Totals
    if any(k in text for k in ("how many", "total", "count", "stats", "number of")):
        return (
            f"We have {len(students)} student(s), {len(courses)} course(s) "
            f"and {Enrollment.query.count()} enrollment(s)."
        )

    # 8. Lists
    if "student" in text and any(k in text for k in ("list", "all", "show")):
        if not students:
            return "There are no students yet."
        return "Students: " + ", ".join(s.name for s in students)
    if "course" in text and any(k in text for k in ("list", "all", "show")):
        if not courses:
            return "There are no courses yet."
        return "Courses: " + ", ".join(f"{c.code} {c.name}" for c in courses)

    return "Sorry, I didn't understand that.\n" + HELP