from regetl.checksums import is_valid_isin, is_valid_lei, isin_check_digit, lei_check_digits


def test_known_real_isin_is_valid():
    assert is_valid_isin("US0378331005")          # Apple Inc. - a published, real ISIN


def test_isin_with_wrong_check_digit_fails():
    assert not is_valid_isin("US0378331006")


def test_isin_bad_format_fails():
    assert not is_valid_isin("123")
    assert not is_valid_isin(None)


def test_generated_isin_and_lei_check_digits_round_trip():
    assert is_valid_isin("IE00B4L5Y98" + isin_check_digit("IE00B4L5Y98"))
    body = "5493001KJTIIGC8Y1R"
    assert is_valid_lei(body + lei_check_digits(body))


def test_lei_with_wrong_check_digits_fails():
    body = "5493001KJTIIGC8Y1R"
    good = body + lei_check_digits(body)
    bad = good[:-1] + str((int(good[-1]) + 1) % 10)
    assert not is_valid_lei(bad)
