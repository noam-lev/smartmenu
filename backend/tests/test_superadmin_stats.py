from tests.conftest import OWNER_A, SUPER, auth
from tests.fakes import FakeSupabase

URL = "/api/superadmin/stats"


def test_only_the_superadmin_sees_the_platform(client, fake_db: FakeSupabase) -> None:
    fake_db.platform_stats = {"trials": 2}
    assert client.get(URL, headers=auth(OWNER_A)).status_code == 403
    assert client.get(URL, headers=auth(SUPER)).json() == {"trials": 2}
