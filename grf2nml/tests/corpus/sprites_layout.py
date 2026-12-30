Action1(feature=INDUSTRY_TILE, set_count=7, sprite_count=1, first_set=None)
ref_143_1 = BasicSpriteLayout(
  feature=INDUSTRY_TILE,
  ref_id=143,
  ground={
    "sprite": SpriteRef(
      id=4061, pal=0, is_global=True, use_recolour=False, always_transparent=False, no_transparent=False
    )
  },
  building={
    "sprite": SpriteRef(
      id=0, pal=0, is_global=True, use_recolour=False, always_transparent=False, no_transparent=False
    ),
    "offset": (0, 0, 0),
    "extent": (0, 0, 0),
  },
)
ref_112_7 = ExtendedSpriteLayout(
  feature=INDUSTRY_TILE,
  ref_id=112,
  ground={
    "sprite": SpriteRef(
      id=4061, pal=0, is_global=True, use_recolour=False, always_transparent=False, no_transparent=False
    )
  },
  buildings=[
    {
      "sprite": SpriteRef(
        id=6, pal=0, is_global=False, use_recolour=False, always_transparent=False, no_transparent=True
      ),
      "offset": (241, 0, 241),
      "extent": (32, 16, 1),
    },
    {
      "sprite": SpriteRef(
        id=0, pal=0, is_global=False, use_recolour=False, always_transparent=False, no_transparent=True
      ),
      "pixel_offset": (241, 254),
    },
    {
      "sprite": SpriteRef(
        id=3, pal=0, is_global=False, use_recolour=True, always_transparent=False, no_transparent=False
      ),
      "offset": (254, 0, 241),
      "extent": (6, 16, 20),
    },
  ],
)
