"""lingering/db.py in its SQLite mode: accounts, login sessions, wine records, inquiries."""
import uuid

from lingering import db


def name():
    return "t_" + uuid.uuid4().hex[:10]


def test_accounts_check_their_input_and_passwords():
    n = name()
    assert db.create_user(n, "short")[0] is False
    assert db.create_user("a b", "password123")[0] is False
    assert db.create_user(n, "password123") == (True, "가입했어요.")
    assert db.create_user(n, "password123") == (False, "이미 있는 아이디예요.")
    assert db.verify_user(n, "password123")["username"] == n
    assert db.verify_user(n, "wrong-password") is None


def test_login_sessions_find_their_user_until_deleted():
    n = name()
    db.create_user(n, "password123")
    user = db.verify_user(n, "password123")
    token = db.create_session(user["id"])
    assert db.session_user(token)["id"] == user["id"]
    db.delete_session(token)
    assert db.session_user(token) is None and db.session_user(None) is None


def test_wine_records_add_update_delete(member):
    from conftest import RATINGS
    rows = db.list_entries(member["id"])
    assert len(rows) == len(RATINGS) and sorted(rows["rating"]) == sorted(RATINGS)
    first = int(rows.iloc[0]["id"])
    fields = {f: rows.iloc[0][f] for f in db.ENTRY_FIELDS}
    db.update_entry(member["id"], first, **{**fields, "rating": 0.5})
    assert 0.5 in set(db.list_entries(member["id"])["rating"])
    db.delete_entry(member["id"], first)
    assert len(db.list_entries(member["id"])) == len(RATINGS) - 1


def test_inquiries_are_kept(member):
    before = len(db.list_inquiries())
    db.add_inquiry("someone@example.com", "제안", "좋아요", user_id=member["id"])
    assert len(db.list_inquiries()) == before + 1


def test_names_are_masked_for_public_reviews():
    assert db.mask_name("홍길동") != "홍길동" and db.mask_name("홍길동")[0] == "홍"
