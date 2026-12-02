from apitest.guided_assistant_support import PREFIX, identity, run_file


def test_mcp_record_query_requires_teacher_and_bounded_limit(app):
    teacher, token = identity(app, "teacher-a")
    path = PREFIX + "/mcp/call-records"
    response = teacher.get(path, headers=token)
    assert response.status_code == 200
    assert response.get_json()["data"] == {"items": []}
    assert teacher.get(path + "?limit=101", headers=token).status_code == 400
    student, student_token = identity(app, "student-a")
    assert student.get(path, headers=student_token).status_code == 403


if __name__ == "__main__":
    run_file(__file__)
