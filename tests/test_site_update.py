"""上线时改下载页登记：新旧版的数不能混"""

import os
import sys

import pytest
from conftest import EDA

sys.path.insert(0, os.path.join(EDA, "desktop"))
import site_update as S  # noqa: E402


def test_register_replaces_every_number_and_drops_the_old_china_address():
    old = {
        "version": "1.2.1", "url": "u/1.2.1", "size": 1, "sha256": "old", "date": "d",
        "name": ["问渠电子", "WenQuest Electronics"],
        "cn": {"version": "1.2.1", "url": "u/1.2.1-cn", "size": 2, "sha256": "old-cn",
               "date": "d", "url_cn": "oss/1.2.1-cn"},
    }  # fmt: skip
    got = S.register(old, "1.3.0", ("a" * 64, 11), ("b" * 64, 22), "2027-01-03")
    assert "1.2.1" not in str(got) and "old" not in str(got) and "url_cn" not in got["cn"]
    assert got["name"] == old["name"] and (got["size"], got["cn"]["size"]) == (11, 22)
    assert got["cn"]["url"].endswith("/v1.3.0/WenQuestEDA-1.3.0-cn-Setup.exe")


def test_digest_must_be_complete():
    assert S.digest("a" * 64 + ":123") == ("a" * 64, 123)
    for bad in ("a" * 63 + ":123", "a" * 64, "a" * 64 + ":", "A" * 64 + ":1"):
        with pytest.raises(S.argparse.ArgumentTypeError):
            S.digest(bad)
