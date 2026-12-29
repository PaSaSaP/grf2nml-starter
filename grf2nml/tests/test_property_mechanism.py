"""Tests for the new property mechanism (registry + handlers)."""

import pytest

from grf2nml.generator.property_specs import (
    BitmaskConfig,
    DirectConfig,
    EnumConfig,
    FeatureDefinition,
    NumericConfig,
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
    assert reg.get("TRAIN") is None
    assert not reg.has("TRAIN")
    assert reg.features() == ("HOUSE",)


def test_direct_handler():
    spec = PropertySpec("substitute_type", "substitute", "direct", DirectConfig())
    h = get_handler("direct")
    assert h.format(5, spec) == "5"


def test_bitmask_handler():
    spec = PropertySpec(
        "land_shape_flags", "land_shape_flags", "bitmask",
        BitmaskConfig(flags=((0x01, "LSF_A"), (0x02, "LSF_B"))),
    )
    h = get_handler("bitmask")
    assert "LSF_A" in h.format(3, spec)


def test_enum_handler():
    spec = PropertySpec(
        "engine_class", "engine_class", "enum",
        EnumConfig(mapping={0: "STEAM", 1: "DIESEL"}),
    )
    h = get_handler("enum")
    assert h.format(1, spec) == "DIESEL"
    with pytest.raises(ValueError):
        h.format(9, spec)


def test_numeric_handler():
    spec = PropertySpec("cargo_age_period", "cargo_age_period", "numeric", NumericConfig())
    h = get_handler("numeric")
    assert h.format(42, spec) == "42"


def test_direct_rejects_non_int():
    spec = PropertySpec("x", "x", "direct", DirectConfig())
    h = get_handler("direct")
    with pytest.raises(ValueError):
        h.format("str", spec)


def test_unknown_handler():
    with pytest.raises(KeyError):
        get_handler("nonexistent")
