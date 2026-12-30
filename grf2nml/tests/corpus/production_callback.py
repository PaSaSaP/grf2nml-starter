Define(
  feature=INDUSTRY,
  id=7,
  props={
    "special_flags": 0,
    "production_flags": 1,
    "production_cargo": 3076,
    "acceptance_cargo": 4294967052,
  },
)
IndustryProductionCallback(version=1, inputs=[0, 1, 2], outputs=[3, 4], do_again=0)
IndustryProductionCallback(version=2, inputs=[(3, 0)], outputs=[(6, 1)], do_again=2)
