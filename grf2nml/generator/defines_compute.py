"""Compute-parameter (GRM) generation helpers moved out of defines.py."""

from .comments import _mark_generator_comments
from ..parser import Node, NodeArguments


_COMPUTE_PARAMETER_OPERATIONS: dict[int, dict[str, object]] = {
  0x00: {"name": "Assignment", "operator": None, "uses_source2": False},
  0x01: {"name": "Addition", "operator": "+", "uses_source2": True},
  0x02: {"name": "Subtraction", "operator": "-", "uses_source2": True},
  0x03: {"name": "Unsigned multiplication", "operator": "*", "uses_source2": True},
  0x04: {"name": "Signed multiplication", "operator": "*", "uses_source2": True},
  0x05: {"name": "Unsigned bit shift", "operator": "<<", "uses_source2": True},
  0x06: {"name": "Signed bit shift", "operator": ">>", "uses_source2": True},
  0x07: {"name": "Bitwise AND", "operator": "&", "uses_source2": True},
  0x08: {"name": "Bitwise OR", "operator": "|", "uses_source2": True},
  0x09: {"name": "Unsigned division", "operator": "/", "uses_source2": True},
  0x0A: {"name": "Signed division", "operator": "/", "uses_source2": True},
  0x0B: {"name": "Unsigned modulo", "operator": "%", "uses_source2": True},
  0x0C: {"name": "Signed modulo", "operator": "%", "uses_source2": True},
}


# Valid GRM features (from GRFResourceManagement.txt).
_GRM_FEATURES: frozenset[int] = frozenset({0x00, 0x01, 0x02, 0x03, 0x08, 0x0B})

# GRM operation names (from GRFResourceManagement.txt).
_GRM_OP_NAMES: dict[int, str] = {
  0x00: "Reserve",
  0x01: "Find",
  0x02: "Check",
  0x03: "Mark",
  0x04: "No-fail Find",
  0x05: "No-fail Check",
  0x06: "Get Owner",
}

# TTDPatch patch variable names (from ReadingPatchVariables.txt).
_PATCH_VAR_NAMES: dict[int, str] = {
  0x00: "miscmods/-Yo",
  0x01: "experimentalfeatures/-XF",
  0x02: "morevehicles/-x",
  0x03: "mountains and curves/-mc",
  0x04: "planecrashcontrol/-Xc",
  0x05: "autorenew/-Xa",
  0x06: "multihead/-M",
  0x07: "disasters/-XD",
  0x08: "unifiedmaglev/-XM",
  0x09: "bridgespeedlimits/-XX",
  0x0A: "TTD Language",
  0x0B: "startyear/-XY",
  0x0C: "morebuildoptions/-YB",
  0x0D: "moresteam/-YM",
  0x0E: "freighttrains/-Yf",
  0x0F: "wagonspeedlimits/-YL",
  0x10: "planespeed/-YP",
  0x11: "dual company colors",
  0x12: "miscmods2/-Zm",
  0x13: "map size information",
  0x14: "maximum height level",
  0x15: "extra foundations",
  0x16: "coast sprites",
  0x17: "map seed",
}

# TTDPatch patch variables with direct NML equivalents (same patch variable number,
# from external_doc/global_constants.py patch_variables).
_PATCH_VAR_NML: dict[int, str] = {
  0x0B: "starting_year",
  0x0E: "freight_trains",
  0x10: "plane_speed",
  0x11: "base_sprite_2cc",
  0x13: "map_size",
  0x14: "max_height_level",
  0x15: "base_sprite_foundations",
  0x16: "base_sprite_shores",
  0x17: "map_seed",
}


def _cp_value_as_int(value) -> int | None:
  """Interpret a ComputeParameters data field as an integer.

  Bytes are read little-endian and strings are parsed with base 0.  Returns
  None when the value cannot be interpreted as an integer.
  """
  if value is None:
    return None
  if isinstance(value, bool):
    return int(value)
  if isinstance(value, int):
    return value
  if isinstance(value, bytes):
    return int.from_bytes(value, "little")
  if isinstance(value, str):
    try:
      return int(value, 0)
    except ValueError:
      return None
  return None


def _format_cp_value_int(value) -> str | None:
  """Format the 'value' data field as a decimal NML integer literal.

  Retained for existing importers; new ComputeParameters output uses HEX via
  :func:`_format_cp_constant`.
  """
  int_value = _cp_value_as_int(value)
  return None if int_value is None else str(int_value)


def _format_cp_constant(value) -> tuple[str, str | None] | None:
  """Format a 32-bit ComputeParameters constant as a HEX literal.

  Returns the hex literal and an optional trailing NML comment with the
  printable ASCII representation of its four little-endian bytes.  Values
  outside the unsigned 32-bit range keep the decimal representation without
  a comment.
  """
  int_value = _cp_value_as_int(value)
  if int_value is None:
    return None
  if not 0 <= int_value <= 0xFFFFFFFF:
    return str(int_value), None
  data = int_value.to_bytes(4, "little")
  literal = f"0x{int_value:08X}"
  if all(0x20 <= byte <= 0x7E for byte in data):
    return literal, f'/// "{data.decode("ascii")}"'
  return literal, None


def _is_cp_value_source(source) -> bool:
  """Returns True when source is the 0xFF 'use the value field' marker."""
  return isinstance(source, int) and not isinstance(source, bool) and source == 0xFF


def _format_cp_source_nml(source, value) -> str | None:
  """Format a ComputeParameters source field as an NML expression.

  Returns the NML expression string, or None if the source cannot be
  represented in NML (e.g. special variable access 0xFE).
  """
  if source is None:
    return None
  if isinstance(source, bool):
    return str(int(source))
  if isinstance(source, str):
    return source
  try:
    src = int(source)
  except (ValueError, TypeError):
    return None
  if 0 <= src <= 0xFD:
    return f"param[0x{src:02X}]"
  if src == 0xFF:
    constant = _format_cp_constant(value)
    if constant is None:
      return None
    # The ASCII comment is added by the assignment line builder; expression
    # operands only carry the HEX literal.
    return constant[0]
  # 0xFE = special variable access; handled separately.
  return None


def _get_cp_data_bytes(value) -> bytes | None:
  """Extract raw data bytes from the 'value' field.

  GRF data fields are stored in little-endian byte order.  Integer values
  are therefore converted using little-endian byte order to match the
  on-disk representation.

  Returns a bytes object or None if the value cannot be interpreted.
  """
  if value is None:
    return None
  if isinstance(value, bytes):
    return value
  if isinstance(value, bool):
    return bytes([int(value)]) + b"\x00\x00\x00"
  if isinstance(value, int):
    try:
      return value.to_bytes(4, "little")
    except OverflowError:
      return None
  if isinstance(value, str):
    return None
  return None


def _format_grfid(data: bytes) -> str:
  """Format a 4-byte GRFID as an NML string literal."""
  chars = []
  for b in data:
    if 32 <= b < 127:
      chars.append(chr(b))
    else:
      chars.append(f"\\x{b:02x}")
  return '"' + "".join(chars) + '"'


def _generate_cp_patch_var(node: Node, target_int: int, var_num: int) -> str:
  """Generate NML or TODO for TTDPatch variable read.

  When an NML equivalent exists (same patch variable number), generate a
  direct assignment.  Otherwise, emit a TODO preserving the target parameter.
  """
  target_str = f"param[0x{target_int:02X}]"
  nml_var = _PATCH_VAR_NML.get(var_num)
  if nml_var is not None:
    return f"{target_str} = {nml_var};\n"

  var_name = _PATCH_VAR_NAMES.get(var_num, f"unknown variable 0x{var_num:02X}")
  return _mark_generator_comments(
    f"// TODO: ComputeParameters (line {node.line}) — "
    f"{target_str} = <TTDPatch variable: {var_name} (var=0x{var_num:02X})>;\n"
    f"// No NML equivalent for TTDPatch patch variable access.\n"
  )


def _generate_cp_grm(node: Node, target_int: int, grm_op: int, data: bytes) -> str:
  """Generate NML or TODO for GRF Resource Management operation."""
  target_str = f"param[0x{target_int:02X}]"
  feature = data[1] if len(data) >= 2 else 0xFF
  count = int.from_bytes(data[2:4], "little") if len(data) >= 4 else 0
  op_name = _GRM_OP_NAMES.get(grm_op, f"unknown op 0x{grm_op:02X}")

  # Feature 0x08 (general sprites), Reserve (0x00) → reserve_sprites(count)
  if feature == 0x08 and grm_op == 0x00:
    return f"{target_str} = reserve_sprites({count});\n"

  return _mark_generator_comments(
    f"// TODO: ComputeParameters (line {node.line}) — "
    f"{target_str} = <GRM operation: {op_name} (0x{grm_op:02X}), "
    f"feature=0x{feature:02X}, count={count}>;\n"
    f"// No NML equivalent for this GRM operation/feature combination.\n"
  )


def _generate_cp_other_grf(node: Node, target_int: int, param_num: int, data: bytes) -> str:
  """Generate NML for reading a parameter from another GRF."""
  target_str = f"param[0x{target_int:02X}]"
  grfid = _format_grfid(data)
  return f"{target_str} = param[{grfid}, 0x{param_num:02X}];\n"


def _generate_cp_special_access(node: Node, target_int: int, op_code: int, source1, value) -> str:
  """Generate NML or TODO for special variable access (source2 = 0xFE).

  Three cases are distinguished by the data ('value') field:
  1. data == FF FF 00 00 → TTDPatch patch variable read
  2. data[0] == 0xFF and data[1] in valid GRM features → GRM operation
  3. otherwise → reading a parameter from another GRF (data is GRFID)
  """
  if op_code != 0x00:
    target_str = f"param[0x{target_int:02X}]"
    return _mark_generator_comments(
      f"// TODO: ComputeParameters (line {node.line}) — "
      f"{target_str} = <special access with non-assignment operation 0x{op_code:02X}>;\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  data = _get_cp_data_bytes(value)
  if data is None:
    target_str = f"param[0x{target_int:02X}]"
    return _mark_generator_comments(
      f"// TODO: ComputeParameters (line {node.line}) — "
      f"{target_str} = <uninterpretable value field: {value}>;\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  try:
    src1_int = int(source1)
  except (ValueError, TypeError):
    target_str = f"param[0x{target_int:02X}]"
    return _mark_generator_comments(
      f"// TODO: ComputeParameters (line {node.line}) — "
      f"{target_str} = <source1 not an integer: {source1}>;\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  # Case 1: TTDPatch patch variable read (data == FF FF 00 00)
  if data == b"\xff\xff\x00\x00":
    return _generate_cp_patch_var(node, target_int, src1_int)

  # Case 2: GRM operation (data[0] == 0xFF and data[1] in valid features)
  if len(data) >= 2 and data[0] == 0xFF and data[1] in _GRM_FEATURES:
    return _generate_cp_grm(node, target_int, src1_int, data)

  # Case 3: Reading parameter from another GRF (data is GRFID)
  return _generate_cp_other_grf(node, target_int, src1_int, data)


def generate_compute_parameters(node: Node) -> str:
  """Generate NML for ComputeParameters (Action 0D).

  Action 0D computes on GRF parameters and stores the result in a target
  parameter.  NML supports ``param[0xTT] = <expression>;`` for writing to
  GRF parameters, so most operations can be directly mapped.

  Special access (source2 = 0xFE) supports three sub-cases:
  - Reading other GRF parameters → param["GRFID", N]
  - Reading TTDPatch variables → TODO (no NML equivalent)
  - GRF Resource Management → reserve_sprites() for feature 0x08 Reserve,
    TODO for all others

  if_undefined=True has no NML equivalent → TODO.

  Cases that cannot be represented in NML:
  - if_undefined=True (no conditional parameter write in NML) → TODO
  - source 0xFE with patch variable read → TODO
  - source 0xFE with GRM (except feature 0x08 Reserve) → TODO
  - unknown operation codes → TODO
  """
  args = NodeArguments(node).normalized

  target = args.get("target")
  operation = args.get("operation")
  if_undefined = args.get("if_undefined", False)
  source1 = args.get("source1")
  source2 = args.get("source2")
  value = args.get("value")

  missing = []
  if target is None:
    missing.append("target")
  if operation is None:
    missing.append("operation")
  if missing:
    return _mark_generator_comments(
      f"// TODO: ComputeParameters (line {node.line}) — "
      f"missing required fields: {', '.join(missing)}\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  try:
    target_int = int(target)
    raw_op = int(operation, 0) if isinstance(operation, str) else int(operation)
  except (ValueError, TypeError):
    return _mark_generator_comments(
      f"// TODO: ComputeParameters (line {node.line}) — "
      f"invalid target or operation\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  if not 0 <= target_int <= 0xFF:
    return _mark_generator_comments(
      f"// TODO: ComputeParameters (line {node.line}) — "
      f"target out of range: {target_int}\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  cond_from_op = bool(raw_op & 0x80)
  op_code = raw_op & 0x7F
  effective_if_undefined = bool(if_undefined) or cond_from_op

  if effective_if_undefined:
    op_info = _COMPUTE_PARAMETER_OPERATIONS.get(op_code, {"name": f"Unknown operation 0x{op_code:02X}"})
    target_str = f"param[0x{target_int:02X}]"
    return _mark_generator_comments(
      f"// TODO: ComputeParameters (line {node.line}) — "
      f"if_conditional=True: NML has no conditional parameter write\n"
      f"{target_str} = <{op_info['name']} (if_undefined=True)>;\n"
      f"// source1: {source1}\n"
      f"// source2: {source2}\n"
      f"// value: {value}\n"
    )

  # Special access: source2 == 0xFE
  if source2 is not None:
    try:
      src2_int = int(source2)
    except (ValueError, TypeError):
      src2_int = None
    if src2_int == 0xFE:
      return _generate_cp_special_access(node, target_int, op_code, source1, value)

  # Normal parameter operation
  op_info = _COMPUTE_PARAMETER_OPERATIONS.get(op_code)
  if op_info is None:
    target_str = f"param[0x{target_int:02X}]"
    return _mark_generator_comments(
      f"// TODO: ComputeParameters (line {node.line}) — "
      f"unknown operation: 0x{op_code:02X}\n"
      f"// {target_str} = <unknown operation>;\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  target_str = f"param[0x{target_int:02X}]"

  if _is_cp_value_source(source1):
    constant = _format_cp_constant(value)
    if constant is None:
      return _mark_generator_comments(
        f"// TODO: ComputeParameters (line {node.line}) — "
        f"source1 not representable in NML: {source1}\n"
        f"// {target_str} = <{source1}>;\n"
        f"// {node.source.replace(chr(10), chr(10) + '// ')}"
      )
    src1_expr, src1_comment = constant
  else:
    src1_expr = _format_cp_source_nml(source1, value)
    if src1_expr is None:
      return _mark_generator_comments(
        f"// TODO: ComputeParameters (line {node.line}) — "
        f"source1 not representable in NML: {source1}\n"
        f"// {target_str} = <{source1}>;\n"
        f"// {node.source.replace(chr(10), chr(10) + '// ')}"
      )
    src1_comment = None

  # Assignment (0x00) uses only source1; a printable 32-bit constant gets a
  # trailing ASCII comment.
  if op_code == 0x00:
    comment_suffix = f" {src1_comment}" if src1_comment else ""
    return f"{target_str} = {src1_expr};{comment_suffix}\n"

  # All other operations require source2.
  src2_expr = _format_cp_source_nml(source2, value)
  if src2_expr is None:
    return _mark_generator_comments(
      f"// TODO: ComputeParameters (line {node.line}) — "
      f"source2 not representable in NML: {source2}\n"
      f"// {target_str} = <{src1_expr} OP {source2}>;\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  operator = str(op_info["operator"])

  # Shift operations (0x05, 0x06): source2 is the shift amount.
  if op_code in {0x05, 0x06}:
    # Determine the actual shift amount.
    # When source2 == 0xFF, the shift amount comes from 'value'.
    try:
      src2_int = int(source2)
    except (ValueError, TypeError):
      src2_int = None
    if src2_int == 0xFF:
      # Interpret value as signed 32-bit integer.
      try:
        raw = int(value)
      except (ValueError, TypeError):
        raw = None
      if raw is not None:
        if raw > 0x7FFFFFFF:
          shift = raw - 0x100000000
        else:
          shift = raw
      else:
        shift = None
      if shift is not None:
        if shift == 0:
          return f"{target_str} = {src1_expr};\n"
        if shift > 31 or shift < -31:
          return _mark_generator_comments(
            f"// TODO: ComputeParameters (line {node.line}) — "
            f"shift amount out of range (source2={shift}):\n"
            f"// {target_str} = {src1_expr} OP {src2_expr};\n"
            f"// {node.source.replace(chr(10), chr(10) + '// ')}"
          )
        if shift < 0:
          return f"{target_str} = {src1_expr} >> {-shift};\n"
        else:
          return f"{target_str} = {src1_expr} << {shift};\n"
    else:
      # Literal source2: interpret as signed byte.
      try:
        raw = int(source2)
        if raw > 127:
          shift = raw - 256
        else:
          shift = raw
      except (ValueError, TypeError):
        shift = None
      if shift == 0:
        return f"{target_str} = {src1_expr};\n"

  return f"{target_str} = {src1_expr} {operator} {src2_expr};\n"


def _format_grfid(grfid: bytes) -> str:
  """Format GRFID bytes as NML string literal.

  ASCII bytes are kept as characters; non-ASCII bytes are escaped as
  ``\\XX`` (uppercase hex, no ``x`` prefix).
  """
  chars = []
  for b in grfid:
    if 32 <= b < 127:
      chars.append(chr(b))
    else:
      chars.append(f"\\{b:02X}")
  return '"' + "".join(chars) + '"'
