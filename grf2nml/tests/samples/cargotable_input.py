tile = Define(
  feature="INDUSTRY_TILE",
  id=14,
  props={
    "tile_acceptance_1": 0x0801,
    "tile_acceptance_2": 0x0402,
    "tile_acceptance_3": 0,
    "cb25_triggers": 0x11,
    "cb_flags": 1,
  },
)
industry = Define(
  feature=INDUSTRY,
  id=30,
  props={
    "production_cargo": 3076,
    "acceptance_cargo": 4294967052,
    "production_multipliers": (8, 4),
    "input_mult1": 0x01000100,
  },
)
cb = IndustryProductionCallback(version=2, inputs=[(3, 0)], outputs=[(6, 1)], do_again=2)
