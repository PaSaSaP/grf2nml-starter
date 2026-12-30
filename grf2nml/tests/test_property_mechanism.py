"""Tests for the new property mechanism (registry + handlers)."""

import pytest

from grf2nml.generator.property_specs import (
    PropertyContext,
    BitmaskConfig,
    DirectConfig,
    EnumConfig,
    FeatureDefinition,
    NumericConfig,
    PropertyResult,
    PropertySpec,
)
from grf2nml.generator.property_handlers import get_handler
from grf2nml.generator.define_registry import DefineRegistry


def test_registry_register_get_has():
    reg = DefineRegistry()
    fd = FeatureDefinition(feature="HOUSE", properties=())
    reg.register("HOUSE", fd)
    assert reg.has("HOUSE")
    assert reg.get("HOUSE") is fd
    # assert reg.get("TRAIN") is None
    assert not reg.has("TRAIN")
    assert reg.features() == ("HOUSE",)


def test_direct_handler():
    spec = PropertySpec("substitute_type", "substitute", "direct", DirectConfig())
    h = get_handler("direct")
    assert h.format(5, spec, PropertyContext()).value == "5"


def test_bitmask_handler():
    spec = PropertySpec(
        "land_shape_flags", "land_shape_flags", "bitmask",
        BitmaskConfig(flags=((0x01, "LSF_A"), (0x02, "LSF_B"))),
    )
    h = get_handler("bitmask")
    assert "LSF_A" in (h.format(3, spec, PropertyContext()).value or "")


def test_enum_handler():
    spec = PropertySpec(
        "engine_class", "engine_class", "enum",
        EnumConfig(mapping={0: "STEAM", 1: "DIESEL"}),
    )
    h = get_handler("enum")
    assert h.format(1, spec, PropertyContext()).value == "DIESEL"
    assert h.format(9, spec, PropertyContext()).todo is not None


def test_numeric_handler():
    spec = PropertySpec("cargo_age_period", "cargo_age_period", "numeric", NumericConfig())
    h = get_handler("numeric")
    assert h.format(42, spec, PropertyContext()).value == "42"


def test_direct_rejects_non_int():
    spec = PropertySpec("x", "x", "direct", DirectConfig())
    h = get_handler("direct")
    assert h.format("str", spec, PropertyContext()).todo is not None


def test_property_result_lines_handled():
    pr = PropertyResult(value="v", lines=("a", "b"), handled=True)
    assert pr.lines == ("a", "b")
    pr2 = PropertyResult(handled=False)
    assert not pr2.handled


def test_unknown_handler():
    with pytest.raises(KeyError):
        get_handler("nonexistent")
