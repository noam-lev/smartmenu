"""Plan feature flags and limits."""

import pytest

from core.features import max_menus_for_tier, plan_meets_feature


@pytest.mark.parametrize("tier,allowed", [("free", False), ("starter", False), ("pro", True), ("enterprise", True)])
def test_multi_menu_is_pro_and_up(tier, allowed):
    assert plan_meets_feature(tier, "multi_menu") is allowed


def test_max_menus():
    assert max_menus_for_tier("enterprise") == 10
    assert max_menus_for_tier("pro") == 10
    assert max_menus_for_tier("starter") == 1
    assert max_menus_for_tier("free") == 1
    assert max_menus_for_tier("weird") == 1


def test_custom_domain_and_analytics_are_enterprise():
    assert not plan_meets_feature("pro", "custom_domain")
    assert plan_meets_feature("enterprise", "advanced_analytics")
