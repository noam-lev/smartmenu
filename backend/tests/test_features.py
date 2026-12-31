"""Plan feature flags and limits."""

import pytest

from core.features import effective_limit, plan_meets_feature


@pytest.mark.parametrize("tier,allowed", [("free", False), ("starter", False), ("pro", True), ("enterprise", True)])
def test_multi_menu_is_pro_and_up(tier, allowed):
    assert plan_meets_feature(tier, "multi_menu") is allowed


def test_max_menus():
    assert effective_limit("enterprise", "max_menus", {}) == 10
    assert effective_limit("pro", "max_menus", {}) == 3
    assert effective_limit("starter", "max_menus", {}) == 1
    assert effective_limit("free", "max_menus", {}) == 1
    assert effective_limit("weird", "max_menus", {}) == 1


def test_custom_domain_and_analytics_are_enterprise():
    assert not plan_meets_feature("pro", "custom_domain")
    assert plan_meets_feature("enterprise", "advanced_analytics")
