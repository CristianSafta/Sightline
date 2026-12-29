"""Customer observation summaries through the local app, without any media or model."""

import json
from concurrent.futures import ThreadPoolExecutor
from itertools import product

import pytest
from fastapi.testclient import TestClient

from sightline import customer_counts
from sightline.app import create_app
from sightline.storage import Store, uid

URL = "/api/customer-reports"
CELL = {"look": "A", "reach": "B", "item": "R", "n": 1}


def local(home):
    return TestClient(
        create_app(home, demo=None, ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    )


@pytest.fixture
def client(tmp_path):
    with local(tmp_path) as c:
        yield c


def report(**updates):
    return {"id": uid(), "source": "local", "reader": "operator", "counts": [CELL], **updates}


def test_all_combinations_and_upper_bound_survive_restart(tmp_path, monkeypatch):
    # Each estimate can disagree with the others. Unknowns remain in the table.
    cells = [
        dict(look=look, reach=reach, item=item, n=1)
        for look, reach, item in product("ABUX", "ABNU", "HRSU")
    ]
    cells[0]["n"] += 1000 - len(cells)
    body = report(source="sample", reader="import", counts=cells[::-1])
    path = f"{URL}/{body['id']}"
    created = 1_800_000_000_500
    expected = dict(body, counts=cells, created=created, total=1000)
    monkeypatch.setattr(customer_counts, "now", lambda: created)
    with local(tmp_path) as c:
        assert c.get(URL).json() == []
        result = c.post(URL, json=body)
        assert result.status_code == 201
        assert result.json() == expected
        assert "no-store" in result.headers["cache-control"]
        with c.app.state.store.connection() as con:
            row = con.execute("SELECT * FROM customer_reports").fetchone()
            assert set(row.keys()) == {"id", "created", "report"}
            assert json.loads(row["report"]) == {
                "source": "sample",
                "reader": "import",
                "counts": cells,
                "total": 1000,
            }
    monkeypatch.setattr(customer_counts, "now", lambda: created + 1000)
    with local(tmp_path) as c:
        assert c.get(path).json() == expected
        assert c.post(URL, json=dict(body, counts=cells)).json() == expected
        assert c.get(URL).json() == [expected]
        assert c.delete(path).status_code == 204
        assert c.get(path).status_code == c.delete(path).status_code == 404
    with local(tmp_path) as c:
        assert c.get(URL).json() == []


def test_concurrent_retries_and_conflicting_saves(client):
    body = report()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: client.post(URL, json=body), range(4)))
    saved = results[0].json()
    assert all(response.status_code == 201 and response.json() == saved for response in results)
    assert saved == dict(body, created=saved["created"], total=1)
    for change in (
        {"counts": [dict(CELL, n=2)]},
        {"counts": [dict(CELL, item="H")]},
        {"source": "sample"},
        {"reader": "import"},
    ):
        result = client.post(URL, json=dict(body, **change))
        assert result.status_code == 409
        assert body["id"] not in result.text
    assert client.get(URL).json() == [saved]


def test_existing_library_is_preserved_and_independent(tmp_path):
    key = uid()
    with Store(tmp_path).connection(write=True) as con:
        # Recreate the previous schema and an unrelated shelf report in this temporary home.
        con.execute("DROP TABLE customer_reports")
        con.execute(
            "INSERT INTO shelf_reports(id,title,created,report) VALUES (?, 'Existing', 10, '{}')",
            (key,),
        )
    with local(tmp_path) as c:
        assert c.get(URL).json() == []
        assert c.post(URL, json=report(id=key)).status_code == 201
        assert c.delete(f"{URL}/{key}").status_code == 204
        assert c.get(f"/api/reports/{key}").json() == {
            "id": key,
            "title": "Existing",
            "created": 10,
            "report": {},
        }


def test_newest_first_and_bounded_pages(client, monkeypatch):
    times = iter([20, 10, 20])
    monkeypatch.setattr(customer_counts, "now", lambda: next(times))
    a, b, c = [client.post(URL, json=report()).json() for _ in range(3)]
    assert client.get(URL).json() == [c, a, b]
    assert client.get(URL, params={"limit": 1, "offset": 1}).json() == [a]
    assert client.get(URL, params={"limit": 100, "offset": 2}).json() == [b]
    assert client.get(URL, params={"offset": 3}).json() == []
    for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}, {"offset": 2**63}):
        assert client.get(URL, params=params).status_code == 422
    client.delete(f"{URL}/{a['id']}")
    assert client.get(URL).json() == [c, b]


def test_rejects_invalid_codes_counts_ids_and_private_fields_without_echo(client):
    private = "private-customer-name"
    bodies = [
        {},
        report(source=private),
        report(reader=private),
        report(created=42),
        report(total=1),
        report(**{private: "photo.jpg"}),
        report(counts=[]),
        report(counts=[CELL, dict(CELL, n=2)]),
        report(counts=[CELL, dict(CELL, item="U", n=1000)]),
        report(counts=[{"look": "A", "reach": "A", "item": "H"}]),
        report(counts=[dict(CELL, **{private: "home/photos"})]),
        report(counts=[dict(CELL, timestamp=1000)]),
    ]
    for key in ("look", "reach", "item"):
        bodies.append(report(counts=[dict(CELL, **{key: private})]))
    for key in ("visit_id", "path", "name", "photo"):
        bodies.append(report(**{key: private}))
    for n in (True, False, "1", 1.0, 1.2, None, 0, -1, 1001):
        bodies.append(report(counts=[dict(CELL, n=n)]))
    for key in ("A" * 32, "0" * 31, "0" * 33, " " + uid(), private, 10**31):
        bodies.append(report(id=key))
    for body in bodies:
        result = client.post(URL, json=body)
        assert result.status_code == 422, body
        assert private not in result.text
    for method in (client.get, client.delete):
        result = method(f"{URL}/{private}")
        assert result.status_code == 422
        assert private not in result.text
    assert client.get(URL).json() == []


def test_uses_local_write_and_body_limits(client):
    assert client.post(URL, content=b" " * (128 * 1024 + 1)).status_code == 413
    del client.headers["x-sightline"]
    assert client.post(URL, json=report()).status_code == 403
    assert client.get(URL).json() == []
