"""Generowanie sprite'ów, układów (layouts) i zamian starych sprite'ów (Action A).

Fasada re-eksportująca symbole z modułów sprite_files, sprite_action1 oraz
sprite_layout. Zachowuje dotychczasowe ścieżki importu (from .sprites import ...).
"""

from .sprite_action1 import (
  _Action1Entry,
  _action1_counts,
  _action1_sprite_reference,
  _action1_spriteset_name,
  _build_action1_index,
  _render_spriteset_sprite,
  _sprite_helper_is_consumed,
  _spriteset_name,
  generate_action1,
)

from .sprite_groups import generate_generic_sprite_layout

from .sprite_files import (
  FileSpriteInfo,
  _generate_old_sprite_set,
  _file_sprite_info,
  _image_file_paths,
  _render_file_sprite,
  _sprite_helpers,
  generate_replace_old_sprites,
)

from .sprite_layout import (
  _LayoutField,
  _build_spriteset_index,
  _calculate_extended_layout_fields,
  _is_empty_basic_building,
  _layout_fields,
  _layout_tuple,
  _modify_field_expression,
  _render_layout_part,
  _sprite_ref_output,
  generate_sprite_layout,
  generate_spriteset_for_layout,
)

__all__ = [
  "FileSpriteInfo",
  "_Action1Entry",
  "_LayoutField",
  "_action1_counts",
  "_action1_sprite_reference",
  "_action1_spriteset_name",
  "_build_action1_index",
  "_build_spriteset_index",
  "_calculate_extended_layout_fields",
  "_file_sprite_info",
  "_generate_old_sprite_set",
  "_image_file_paths",
  "_is_empty_basic_building",
  "_layout_fields",
  "_layout_tuple",
  "_modify_field_expression",
  "_render_file_sprite",
  "_render_layout_part",
  "_render_spriteset_sprite",
  "_sprite_helper_is_consumed",
  "_sprite_helpers",
  "_sprite_ref_output",
  "_spriteset_name",
  "generate_action1",
  "generate_generic_sprite_layout",
  "generate_replace_old_sprites",
  "generate_sprite_layout",
  "generate_spriteset_for_layout",
]
