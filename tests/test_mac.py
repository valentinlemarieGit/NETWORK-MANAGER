import pytest

from network_manager.domain import mac


@pytest.mark.parametrize(
    "value",
    ["aa:bb:cc:00:11:22", "AA-BB-CC-00-11-22", "aabb.cc00.1122", "AABBCC001122", " aa bb cc 00 11 22 "],
)
def test_normalize_accepts_common_notations(value):
    assert mac.normalize(value) == "AA:BB:CC:00:11:22"


@pytest.mark.parametrize("value", ["", "AA:BB:CC:00:11", "GG:BB:CC:00:11:22", "AA:BB:CC:00:11:22:33"])
def test_normalize_rejects_invalid(value):
    with pytest.raises(ValueError, match="invalide"):
        mac.normalize(value)


def test_normalize_rejects_multicast():
    with pytest.raises(ValueError, match="multicast"):
        mac.normalize("01:00:5E:00:00:01")


def test_locally_administered_detects_random_addresses():
    assert mac.is_locally_administered("DA:A1:19:00:00:01")  # 0xDA = 1101 1010 : bit 1 à 1
    assert not mac.is_locally_administered("00:1A:2B:3C:4D:5E")


def test_oui_prefix():
    assert mac.oui("00:1A:2B:3C:4D:5E") == "00:1A:2B"
