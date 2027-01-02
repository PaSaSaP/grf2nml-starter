"""Resolver nazw callbacków Action3 z wsparciem dla wielu kandydatów."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class CallbackCandidate:
  """Jeden wiersz z tabeli action3_callbacks.py (tylko deklaracja).

  Nie zawiera informacji o kontekście użycia w konkretnym switchu.
  """

  feat_feature: str
  callback_id: int
  nml_name: str
  var10: int | None = None
  flag_bit: int | None = None
  purchase: int | str | None = None


@dataclass(frozen=True)
class CallbackResolutionContext:
  """Dane dostępne przy rozstrzyganiu nazwy callbacka."""

  has_create_effect: bool = False


@dataclass(frozen=True)
class CallbackUsage:
  """Opis użycia switcha przez callback.

  ``callback_id`` jest None dla użyć niezwiązanych z konkretnym callbackiem
  (np. graphics default, mapy kontekstowe), wtedy nazwa pochodzi z ``name``.
  ``feature`` określa feature Action3, w którym użycie wystąpiło.
  ``weak`` oznacza nieautorytatywny kontekst z map Action3 lub wywołania
  ``ref_*()`` wewnątrz switcha.
  """

  source: str
  callback_id: int | None
  resolution_context: CallbackResolutionContext | None = None
  feat_feature: str = ""
  name: str | None = None
  weak: bool = False

  def resolved_name(self, resolver: CallbackResolver) -> str | None:
    if self.callback_id is not None and self.feat_feature:
      resolved = resolver.resolve(
        self.feat_feature,
        self.callback_id,
        self.resolution_context or CallbackResolutionContext(),
      )
      if resolved is not None:
        return resolved
    return self.name


@dataclass
class SwitchCallbackContext:
  """Źródła użycia switcha – nazwy są obliczane przez resolver, nie przechowywane tutaj."""

  usages: frozenset[CallbackUsage] = field(default=frozenset())
  variable_contexts: dict[str, str] = field(default_factory=dict)


class CallbackResolver:
  """Rozwiązuje nazwy NML callbacków na podstawie tabeli i kontekstu użycia.

  Zachowuje wszystkich kandydatów z tabeli; rozstrzyganie konfliktów
  następuje dopiero w resolve() na podstawie dostępnego kontekstu.
  """

  def __init__(
    self,
    candidates_by_feature_id: Mapping[str, Mapping[int, tuple[CallbackCandidate, ...]]],
  ):
    self._candidates: dict[str, dict[int, tuple[CallbackCandidate, ...]]] = {
      feat_feature: dict(cid_map) for feat_feature, cid_map in candidates_by_feature_id.items()
    }

  def candidates(self, feat_feature: str, callback_id: int) -> tuple[CallbackCandidate, ...]:
    """Zwraca wszystkich aktywnych kandydatów dla (feature, callback_id)."""
    return self._candidates.get(feat_feature, {}).get(callback_id, ())

  def resolve(
    self,
    feat_feature: str,
    callback_id: int,
    context: CallbackResolutionContext,
  ) -> str | None:
    """Rozstrzyga jedną nazwę NML lub None, gdy brak jednoznacznego dopasowania.

    Jeden kandydat -> jego nazwa.
    Wielu kandydatów -> próba rozstrzygnięcia na podstawie kontekstu
    (obecnie tylko TRAINS 0x10 z has_create_effect).
    Brak kandydatów lub brak wystarczających metadanych -> None.
    """
    cands = self.candidates(feat_feature, callback_id)
    if not cands:
      return None
    if len(cands) == 1:
      return cands[0].nml_name

    # Wielu kandydatów – spróbuj rozstrzygnąć na podstawie kontekstu.
    if feat_feature == "FEAT_TRAINS" and callback_id == 0x10:
      if context.has_create_effect:
        for c in cands:
          if c.nml_name == "effect_spawn_model_and_powered":
            return "effect_spawn_model_and_powered"
      for c in cands:
        if c.nml_name == "visual_effect_and_powered":
          return "visual_effect_and_powered"

    return None


def resolve_context_names(usages) -> set[str]:
  """Resolve callback names from usages, applying the master/weak rule.

  Master (strong) contexts take precedence over weak (cargo-related, from
  Action3 maps).  When at least one master usage exists, weak usages are
  ignored.  Conflict is detected by the caller based on the size of the
  returned set.
  """
  master = [u for u in usages if not getattr(u, "weak", False)]
  chosen = master if master else [u for u in usages if getattr(u, "weak", False)]
  from .loader import CALLBACK_RESOLVER

  resolved = {u.resolved_name(CALLBACK_RESOLVER) for u in chosen}
  resolved.discard(None)
  return resolved
