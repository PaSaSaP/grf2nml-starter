"""set_description — SetDescription block generation.

Emits a ``grf { ... }`` block with grfid, name, description, version and
min_compatible_version.
"""

from ..parser import Node, NodeArguments
from .define_utils import format_nml_text


def generate_set_description(node: Node) -> str:
  """Generate NML grf block for SetDescription.

  Emits grfid, name, desc, version and min_compatible_version.
  Name and description are emitted as direct text literals.
  """
  from .defines_compute import format_grfid

  args = NodeArguments(node).normalized

  grfid = args.get("grfid")
  name = args.get("name")
  description = args.get("description")

  if grfid is None:
    return ""

  if isinstance(grfid, bytes):
    grfid_text = format_grfid(grfid)
  elif isinstance(grfid, str):
    try:
      grfid_text = format_grfid(grfid.encode("latin-1"))
    except UnicodeEncodeError:
      grfid_text = format_nml_text(grfid)
  else:
    return ""

  name_text = format_nml_text(name) if isinstance(name, (str, bytes)) else '""'
  desc_text = format_nml_text(description) if isinstance(description, (str, bytes)) else '""'

  lines = [
    "grf {",
    f"    grfid: {grfid_text};",
    f"    name: {name_text};",
    f"    desc: {desc_text};",
    "    version: 1;",
    "    min_compatible_version: 1;",
    "}",
  ]
  return "\n".join(lines) + "\n"
