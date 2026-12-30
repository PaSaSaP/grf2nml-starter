p = "grf2nml/tests/test_property_mechanism.py"
s = open(p, encoding="utf-8").read()
s = s.replace("h.format(5, spec)", "h.format(5, spec, PropertyContext())")
s = s.replace("h.format(3, spec)", "h.format(3, spec, PropertyContext())")
s = s.replace("h.format(1, spec)", "h.format(1, spec, PropertyContext())")
s = s.replace("h.format(9, spec)", "h.format(9, spec, PropertyContext())")
s = s.replace("h.format(42, spec)", "h.format(42, spec, PropertyContext())")
s = s.replace('h.format("str", spec)', 'h.format("str", spec, PropertyContext())')
s = s.replace(
  "from grf2nml.generator.property_specs import (",
  "from grf2nml.generator.property_specs import (\n    PropertyContext,",
)
open(p, "w", encoding="utf-8").write(s)
print("done")
