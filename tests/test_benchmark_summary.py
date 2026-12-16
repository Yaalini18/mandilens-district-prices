import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "summ", Path(__file__).resolve().parents[1] / "scripts" / "summarize_benchmark.py")
summ = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summ)

FP = {"silver_prices": {"n": 100, "sum_price": 7811680804.76, "suspect": 5},
      "weekly": {"n": 10, "s": 1470103290.64}}


def with_(table, key, value):
    return {t: {**f, **({key: value} if t == table else {})} for t, f in FP.items()}


def test_float_rounding_noise_is_not_a_difference():
    assert summ.same_output(FP, with_("silver_prices", "sum_price", 7811680804.77))


def test_a_changed_count_or_flag_is_a_difference():
    assert not summ.same_output(FP, with_("silver_prices", "n", 99))
    assert not summ.same_output(FP, with_("silver_prices", "suspect", 6))


def test_a_real_change_in_a_sum_is_a_difference():
    assert not summ.same_output(FP, with_("weekly", "s", 1470103290.64 * 1.0001))
