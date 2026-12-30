ref_a = Switch(
  feature=HOUSE, ref_id=1, related_scope=False, code="var(0x61, 0, 0xFFFF)", ranges={0xFFFF: CB(0)}, default=CB(1)
)
ref_b = Switch(
  feature=INDUSTRY,
  ref_id=2,
  related_scope=False,
  code="var(0x60, 0, 0xFFFF)",
  ranges={0: CB(0), 1: CB(1)},
  default=CB(2),
)
Action3(feature=HOUSE, ids=[11], default=ref_a)
Action3(feature=INDUSTRY, ids=[12], default=ref_b)
