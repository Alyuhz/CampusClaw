def test_list_only_owns_conversations(app):
    from apitest.guided_assistant_support import PREFIX, identity, setup

    owner, token, cid = setup(app, evidence=False)
    assert (
        owner.get(PREFIX + "/conversations?limit=1", headers=token).get_json()["data"]["items"][0][
            "id"
        ]
        == cid
    )
    other, other_token = identity(app, "teacher-a")
    assert (
        other.get(PREFIX + "/conversations", headers=other_token).get_json()["data"]["items"] == []
    )
    assert owner.get(PREFIX + "/conversations?limit=51", headers=token).status_code == 400


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
