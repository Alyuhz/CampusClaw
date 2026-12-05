from apitest.guided_assistant_support import PREFIX, identity, run_file, send, setup, write


def test_delete_hides_conversation_and_requires_owner(app):
    owner, token, cid = setup(app, evidence=False)
    sent = send(owner, token, cid, "请给一个通用提示")
    assert sent.status_code == 200 and b"event: done" in sent.data
    path = f"/conversations/{cid}"
    for username in ("teacher-a", "student-b"):
        other, other_token = identity(app, username)
        forbidden = write(other, other_token, path, None, "DELETE")
        absent = write(other, other_token, "/conversations/9999", None, "DELETE")
        assert forbidden.status_code == absent.status_code == 404
        assert forbidden.data == absent.data
    assert owner.delete(PREFIX + path, headers=token).status_code == 403
    assert write(owner, token, path, None, "DELETE").get_json()["data"] == {"deleted": True}
    assert owner.get(PREFIX + path, headers=token).status_code == 404
    assert owner.get(PREFIX + "/conversations", headers=token).get_json()["data"]["items"] == []
    assert send(owner, token, cid).status_code == 404
    assert write(owner, token, path, None, "DELETE").status_code == 404


if __name__ == "__main__":
    run_file(__file__)
