import os
from datetime import datetime, timezone

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_
from dotenv import load_dotenv

import assistant

load_dotenv()

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///students.db")
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")
db = SQLAlchemy(app)


def now_utc():
    return datetime.now(timezone.utc)


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# ---------- Database tables ----------
class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    age = db.Column(db.Integer)
    enrollments = db.relationship(
        "Enrollment", back_populates="student", cascade="all, delete-orphan"
    )


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    credits = db.Column(db.Integer)
    enrollments = db.relationship(
        "Enrollment", back_populates="course", cascade="all, delete-orphan"
    )


class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    enrolled_on = db.Column(db.DateTime, default=now_utc)
    student = db.relationship("Student", back_populates="enrollments")
    course = db.relationship("Course", back_populates="enrollments")
    __table_args__ = (
        db.UniqueConstraint("student_id", "course_id", name="uq_student_course"),
    )


with app.app_context():
    db.create_all()

assistant.configure(db, Student, Course, Enrollment)


# ---------- Dashboard ----------
@app.route("/")
def home():
    courses = Course.query.order_by(Course.code).all()
    recent = Enrollment.query.order_by(Enrollment.id.desc()).limit(5).all()
    return render_template(
        "home.html",
        total_students=Student.query.count(),
        total_courses=Course.query.count(),
        total_enrollments=Enrollment.query.count(),
        labels=[c.code for c in courses],
        counts=[len(c.enrollments) for c in courses],
        recent=recent,
    )


@app.route("/health")
def health():
    return jsonify(status="ok")


# ---------- Students ----------
@app.route("/students")
def students():
    q = request.args.get("q", "").strip()
    query = Student.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Student.name.ilike(like), Student.email.ilike(like)))
    return render_template("students.html", students=query.order_by(Student.name).all(), q=q)


@app.route("/students/add", methods=["GET", "POST"])
def add_student():
    if request.method == "POST":
        db.session.add(
            Student(
                name=request.form["name"].strip(),
                email=request.form["email"].strip(),
                age=to_int(request.form.get("age")),
            )
        )
        db.session.commit()
        flash("Student added successfully.", "success")
        return redirect(url_for("students"))
    return render_template("student_form.html", student=None)


@app.route("/students/edit/<int:id>", methods=["GET", "POST"])
def edit_student(id):
    student = db.get_or_404(Student, id)
    if request.method == "POST":
        student.name = request.form["name"].strip()
        student.email = request.form["email"].strip()
        student.age = to_int(request.form.get("age"))
        db.session.commit()
        flash("Student updated successfully.", "success")
        return redirect(url_for("students"))
    return render_template("student_form.html", student=student)


@app.route("/students/delete/<int:id>", methods=["POST"])
def delete_student(id):
    student = db.get_or_404(Student, id)
    db.session.delete(student)
    db.session.commit()
    flash("Student deleted.", "danger")
    return redirect(url_for("students"))


# ---------- Courses ----------
@app.route("/courses")
def courses():
    q = request.args.get("q", "").strip()
    query = Course.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Course.name.ilike(like), Course.code.ilike(like)))
    return render_template("courses.html", courses=query.order_by(Course.code).all(), q=q)


@app.route("/courses/add", methods=["GET", "POST"])
def add_course():
    if request.method == "POST":
        db.session.add(
            Course(
                code=request.form["code"].strip(),
                name=request.form["name"].strip(),
                credits=to_int(request.form.get("credits")),
            )
        )
        db.session.commit()
        flash("Course added successfully.", "success")
        return redirect(url_for("courses"))
    return render_template("course_form.html", course=None)


@app.route("/courses/edit/<int:id>", methods=["GET", "POST"])
def edit_course(id):
    course = db.get_or_404(Course, id)
    if request.method == "POST":
        course.code = request.form["code"].strip()
        course.name = request.form["name"].strip()
        course.credits = to_int(request.form.get("credits"))
        db.session.commit()
        flash("Course updated successfully.", "success")
        return redirect(url_for("courses"))
    return render_template("course_form.html", course=course)


@app.route("/courses/delete/<int:id>", methods=["POST"])
def delete_course(id):
    course = db.get_or_404(Course, id)
    db.session.delete(course)
    db.session.commit()
    flash("Course deleted.", "danger")
    return redirect(url_for("courses"))


# ---------- Enrollments ----------
@app.route("/enrollments")
def enrollments():
    return render_template(
        "enrollments.html",
        enrollments=Enrollment.query.order_by(Enrollment.id.desc()).all(),
        students=Student.query.order_by(Student.name).all(),
        courses=Course.query.order_by(Course.code).all(),
    )


@app.route("/enrollments/add", methods=["POST"])
def add_enrollment():
    student_id = to_int(request.form.get("student_id"))
    course_id = to_int(request.form.get("course_id"))
    if not (student_id and course_id and db.session.get(Student, student_id) and db.session.get(Course, course_id)):
        flash("Please choose both a student and a course.", "warning")
    elif Enrollment.query.filter_by(student_id=student_id, course_id=course_id).first():
        flash("That student is already enrolled in this course.", "warning")
    else:
        db.session.add(Enrollment(student_id=student_id, course_id=course_id))
        db.session.commit()
        flash("Student enrolled successfully.", "success")
    return redirect(url_for("enrollments"))


@app.route("/enrollments/delete/<int:id>", methods=["POST"])
def delete_enrollment(id):
    enrollment = db.get_or_404(Enrollment, id)
    db.session.delete(enrollment)
    db.session.commit()
    flash("Enrollment removed.", "danger")
    return redirect(url_for("enrollments"))


# ---------- AI assistant ----------
@app.route("/assistant")
def assistant_page():
    return render_template("assistant.html")


@app.route("/api/chat", methods=["POST"])
def api_chat():
    data = request.get_json(silent=True) or {}
    history = []
    for m in (data.get("messages") or [])[-20:]:
        if (
            m.get("role") in ("user", "assistant")
            and isinstance(m.get("content"), str)
            and m["content"].strip()
        ):
            history.append({"role": m["role"], "content": m["content"][:2000]})
    while history and history[0]["role"] == "assistant":
        history.pop(0)
    if not history or history[-1]["role"] != "user":
        return jsonify(reply="Please type a question."), 400
    try:
        reply = assistant.chat_with_assistant(history)
    except Exception:
        app.logger.exception("Assistant error")
        reply = assistant.offline_answer(history)
    return jsonify(reply=reply)


if __name__ == "__main__":
    app.run(debug=True)