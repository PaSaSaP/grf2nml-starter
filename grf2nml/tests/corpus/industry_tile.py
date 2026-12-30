Define(
  feature=INDUSTRY,
  id=5,
  props={
    "special_flags": 0,
    "production_flags": 1,
    "production_cargo": 3076,
    "acceptance_cargo": 4294967052,
  },
)
Define(
  feature=INDUSTRY_TILE,
  id=100,
  props={
    "flags": 0,
    "tile_acceptance_list": (0x0801, 16),
  },
)
ref_ind = Switch(feature=INDUSTRY, ref_id=242, related_scope=False, code="CB(1)", default=CB(1))
ref_tile = Switch(feature=INDUSTRY_TILE, ref_id=243, related_scope=False, code="CB(2)", default=CB(2))
Action3(feature=INDUSTRY, ids=[5], default=ref_ind)
Action3(feature=INDUSTRY_TILE, ids=[100], default=ref_tile)
