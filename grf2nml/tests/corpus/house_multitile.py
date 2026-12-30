ref_master_8 = Switch(feature=HOUSE, ref_id=240, related_scope=False, code="CB(10)", default=CB(10))
ref_slave_9 = Switch(feature=HOUSE, ref_id=241, related_scope=False, code="CB(20)", default=CB(20))
DefineMultiple(
  feature=HOUSE,
  first_id=8,
  count=2,
  props={
    "substitute": [74, 75],
    "population": [140, 0],
  },
)
Action3(feature=HOUSE, ids=[8], default=ref_master_8)
Action3(feature=HOUSE, ids=[9], default=ref_slave_9)
