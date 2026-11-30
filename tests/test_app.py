import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

import pytest

from app import app, db, Student, Course, Enrollment


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.app_context():
        db.drop_all()
        db.create_all()
    with app.test_client() as test_client:
        yield test_client


def make_student_and_course():
    with app.app_context():
        student = Student(name="Ali Khan", email="ali@example.com", age=20)
        course = Course(code="CS101", name="Intro to Programming", credits=3)
        db.session.add_all([student, course])
        db.session.commit()
        return student.id, course.id


def test_home_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_add_student(client):
    response = client.post(
        "/students/add",
        data={"name": "Sara Ahmed", "email": "sara@example.com", "age": "21"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Sara Ahmed" in response.data


def test_add_course(client):
    response = client.post(
        "/courses/add",
        data={"code": "CS102", "name": "Databases", "credits": "3"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Databases" in response.data


def test_enroll_student(client):
    student_id, course_id = make_student_and_course()
    client.post(
        "/enrollments/add",
        data={"student_id": student_id, "course_id": course_id},
    )
    with app.app_context():
        assert Enrollment.query.count() == 1


def test_duplicate_enrollment_is_blocked(client):
    student_id, course_id = make_student_and_course()
    data = {"student_id": student_id, "course_id": course_id}
    client.post("/enrollments/add", data=data)
    client.post("/enrollments/add", data=data)
    with app.app_context():
        assert Enrollment.query.count() == 1