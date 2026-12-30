p = "grf2nml/generator/house_define.py"
s = open(p, encoding="utf-8").read()
s = s.replace(
  "from .property_specs import DirectConfig, PropertySpec, SpecialConfig",
  "from .property_specs import DirectConfig, PropertyContext, PropertySpec, SpecialConfig",
)
# availability mask call site: uses value, no prop_values -> empty context
# We'll handle via simple string replacements per call
s = s.replace(
  'get_handler("special").format(value, _spec)',
  'get_handler("special").format(value, _spec, PropertyContext())',
)
s = s.replace(
  'get_handler("direct").format(value, _spec)',
  'get_handler("direct").format(value, _spec, PropertyContext())',
)
s = s.replace(
  'get_handler("special").format(name_value, _spec)',
  'get_handler("special").format(name_value, _spec, PropertyContext(values=prop_values))',
)
s = s.replace(
  'get_handler("special").format(random_colours, _spec)',
  'get_handler("special").format(random_colours, _spec, PropertyContext(values=prop_values))',
)
s = s.replace(
  'get_handler("special").format(animation_frames, _spec)',
  'get_handler("special").format(animation_frames, _spec, PropertyContext(values=prop_values))',
)
s = s.replace(
  'get_handler("special").format(probability, _spec)',
  'get_handler("special").format(probability, _spec, PropertyContext(values=prop_values))',
)
open(p, "w", encoding="utf-8").write(s)
print("done")
