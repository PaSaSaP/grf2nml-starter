"""Normalize generated item declarations that contain no NML content."""

import re
from dataclasses import dataclass


_ITEM_HEADER = re.compile(r"^\s*item\((.*)\)\s*\{\s*$")
_ITEM_SUFFIX_ID = re.compile(r"_(\d+)$")
_ITEM_BLOCK = re.compile(r"^\s*(?:property|graphics)\s*\{\s*$")


@dataclass(frozen=True)
class _LineInfo:
  code: str
  brace_delta: int
  comment_only: bool


@dataclass
class _ItemRecord:
  start: int
  end: int
  args: list[str]
  identity: tuple[str, str]
  has_content: bool
  comments: list[tuple[int, str]]
  cleaned_lines: list[str]
  removed_block_comments: list[tuple[int, str]]


def _scan_line(line: str, in_block_comment: bool) -> tuple[_LineInfo, bool]:
  code: list[str] = []
  brace_delta = 0
  has_comment = False
  quote: str | None = None
  escaped = False
  index = 0

  while index < len(line):
    char = line[index]
    next_char = line[index + 1] if index + 1 < len(line) else ""

    if in_block_comment:
      has_comment = True
      if char == "*" and next_char == "/":
        in_block_comment = False
        index += 2
      else:
        index += 1
      continue

    if quote is not None:
      code.append(char)
      if escaped:
        escaped = False
      elif char == "\\":
        escaped = True
      elif char == quote:
        quote = None
      index += 1
      continue

    if char in {"'", '"'}:
      quote = char
      code.append(char)
    elif char == "/" and next_char == "/":
      has_comment = True
      break
    elif char == "/" and next_char == "*":
      has_comment = True
      in_block_comment = True
      index += 2
      continue
    else:
      code.append(char)
      if char == "{":
        brace_delta += 1
      elif char == "}":
        brace_delta -= 1
    index += 1

  stripped_code = "".join(code)
  return (
    _LineInfo(
      code=stripped_code,
      brace_delta=brace_delta,
      comment_only=not stripped_code.strip() and has_comment,
    ),
    in_block_comment,
  )


def _line_infos(lines: list[str]) -> list[_LineInfo]:
  infos: list[_LineInfo] = []
  in_block_comment = False
  for line in lines:
    info, in_block_comment = _scan_line(line, in_block_comment)
    infos.append(info)
  return infos


def _split_arguments(arguments: str) -> list[str]:
  result: list[str] = []
  start = 0
  depth = 0
  quote: str | None = None
  escaped = False

  for index, char in enumerate(arguments):
    if quote is not None:
      if escaped:
        escaped = False
      elif char == "\\":
        escaped = True
      elif char == quote:
        quote = None
      continue
    if char in {"'", '"'}:
      quote = char
    elif char in "([{":
      depth += 1
    elif char in ")]}":
      depth -= 1
    elif char == "," and depth == 0:
      result.append(arguments[start:index].strip())
      start = index + 1

  final_argument = arguments[start:].strip()
  if final_argument:
    result.append(final_argument)
  return result


def _item_args(line_info: _LineInfo) -> list[str] | None:
  match = _ITEM_HEADER.match(line_info.code)
  if match is None:
    return None
  args = _split_arguments(match.group(1))
  return args if len(args) >= 2 else None


def _numeric_id(value: str) -> int | None:
  try:
    return int(value, 0)
  except ValueError:
    try:
      return int(value, 10)
    except ValueError:
      return None


def _item_identity(args: list[str]) -> tuple[str, str]:
  feature, name = args[:2]
  if len(args) > 2:
    item_id = _numeric_id(args[2])
    if item_id is not None and item_id != -1:
      return feature, str(item_id)
  suffix_match = _ITEM_SUFFIX_ID.search(name)
  if suffix_match is not None:
    return feature, str(int(suffix_match.group(1), 10))
  return feature, name


def _find_block_end(infos: list[_LineInfo], start: int, limit: int) -> int | None:
  depth = infos[start].brace_delta
  for index in range(start + 1, limit + 1):
    depth += infos[index].brace_delta
    if depth == 0:
      return index
  return None


def _format_item_signature(record: _ItemRecord, explicit_args: list[str] | None) -> str:
  args = explicit_args or record.args
  if explicit_args is None:
    suffix_match = _ITEM_SUFFIX_ID.search(args[1])
    if suffix_match is not None:
      args = [*args, str(int(suffix_match.group(1), 10))]
  return f"item({', '.join(args)})"


def _parse_item_record(lines: list[str], infos: list[_LineInfo], start: int) -> _ItemRecord | None:
  args = _item_args(infos[start])
  if args is None:
    return None
  end = _find_block_end(infos, start, len(lines) - 1)
  if end is None:
    return None

  identity = _item_identity(args)
  cleaned_lines = [lines[start]]
  removed_block_comments: list[tuple[int, str]] = []
  comments: list[tuple[int, str]] = []
  has_content = False
  depth = infos[start].brace_delta
  index = start + 1

  while index < end:
    if depth == 1 and _ITEM_BLOCK.match(infos[index].code):
      block_end = _find_block_end(infos, index, end)
      if block_end is None:
        return None
      block_has_content = any(infos[line_index].code.strip() for line_index in range(index + 1, block_end))
      if block_has_content:
        has_content = True
        cleaned_lines.extend(lines[index : block_end + 1])
      else:
        removed_block_comments.extend(
          (line_index, lines[line_index].strip())
          for line_index in range(index + 1, block_end)
          if infos[line_index].comment_only
        )
      depth = 1
      index = block_end + 1
      continue

    if depth == 1 and infos[index].code.strip():
      has_content = True
      cleaned_lines.append(lines[index])
    elif depth == 1 and infos[index].comment_only:
      comments.append((index, lines[index].strip()))
      cleaned_lines.append(lines[index])
    else:
      cleaned_lines.append(lines[index])
    depth += infos[index].brace_delta
    index += 1

  cleaned_lines.append(lines[end])
  return _ItemRecord(
    start=start,
    end=end,
    args=args,
    identity=identity,
    has_content=has_content,
    comments=comments,
    cleaned_lines=cleaned_lines,
    removed_block_comments=removed_block_comments,
  )


def _promote_item_header(header: str, item_args: list[str]) -> str:
  match = _ITEM_HEADER.match(_scan_line(header, False)[0].code)
  if match is None:
    return header
  indentation = header[: len(header) - len(header.lstrip())]
  args = _split_arguments(match.group(1))
  return f"{indentation}item({', '.join([*args[:2], *item_args[2:]])}) {{"


def normalize_empty_item_blocks(output: str) -> str:
  """Remove empty property/graphics blocks and item declarations without NML content."""
  trailing_newlines = len(output) - len(output.rstrip("\n"))
  lines = output.splitlines()
  infos = _line_infos(lines)
  records: list[_ItemRecord] = []

  index = 0
  while index < len(lines):
    if _item_args(infos[index]) is None:
      index += 1
      continue
    record = _parse_item_record(lines, infos, index)
    if record is None:
      index += 1
      continue
    records.append(record)
    index = record.end + 1

  if not records:
    return output

  records_by_identity: dict[tuple[str, str], list[_ItemRecord]] = {}
  for record in records:
    records_by_identity.setdefault(record.identity, []).append(record)

  replacements: dict[int, list[str]] = {}
  for group in records_by_identity.values():
    nonempty_records = [record for record in group if record.has_content]
    if nonempty_records:
      explicit_args = next((record.args for record in group if len(record.args) > 2), None)
      first_content = nonempty_records[0]
      promote_header = explicit_args is not None and all(len(record.args) <= 2 for record in nonempty_records)
      for record in group:
        if record.has_content:
          replacement = list(record.cleaned_lines)
          if record is first_content and promote_header and explicit_args is not None:
            replacement[0] = _promote_item_header(replacement[0], explicit_args)
          if record.removed_block_comments:
            indent = record.cleaned_lines[0][: len(record.cleaned_lines[0]) - len(record.cleaned_lines[0].lstrip())]
            preserved_comments = sorted(record.removed_block_comments)
            replacement[1:1] = [f"{indent}    {comment}" for _, comment in preserved_comments]
          replacements[record.start] = replacement
        else:
          replacements[record.start] = [
            comment for _, comment in sorted(record.comments + record.removed_block_comments)
          ]
      continue

    first = group[0]
    explicit_args = next((record.args for record in group if len(record.args) > 2), None)
    preserved_comments = [
      comment for record in group for _, comment in sorted(record.comments + record.removed_block_comments)
    ]
    replacements[first.start] = [
      f"/// NOTICE {_format_item_signature(first, explicit_args)} empty property/callback",
      *preserved_comments,
    ]
    for record in group[1:]:
      replacements[record.start] = []

  output_lines: list[str] = []
  record_by_start = {record.start: record for record in records}
  index = 0
  while index < len(lines):
    record = record_by_start.get(index)
    if record is None:
      output_lines.append(lines[index])
      index += 1
      continue
    output_lines.extend(replacements.get(index, lines[index : record.end + 1]))
    index = record.end + 1

  return "\n".join(output_lines) + "\n" * trailing_newlines
