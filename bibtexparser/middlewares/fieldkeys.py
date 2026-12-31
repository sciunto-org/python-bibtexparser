import logging
from typing import Literal

from bibtexparser.library import Library
from bibtexparser.model import Entry
from bibtexparser.model import Field

from .middleware import BlockMiddleware

logger = logging.getLogger(__name__)


class NormalizeFieldKeys(BlockMiddleware):
    """Normalize field keys to lowercase.

    When field keys collide after lowercasing (e.g. 'author' and 'Author'),
    a warning is logged for each duplicate. The last value wins by default.

    Some other middlewares, such as `SeparateCoAuthors`, assume lowercase key names.

    :param allow_inplace_modification: See corresponding property.
    :param collision_policy: Keep the ``"first"`` or ``"last"`` field encountered
        for each normalized key. In both cases the output key keeps its first position.
    """

    def __init__(
        self,
        allow_inplace_modification: bool = True,
        *,
        collision_policy: Literal["first", "last"] = "last",
    ):
        if collision_policy not in ("first", "last"):
            raise ValueError(
                f"collision_policy must be 'first' or 'last', got {collision_policy!r}"
            )
        super().__init__(
            allow_inplace_modification=allow_inplace_modification,
            allow_parallel_execution=True,
        )
        self._collision_policy = collision_policy

    # docstr-coverage: inherited
    def transform_entry(self, entry: Entry, library: "Library") -> Entry:
        new_fields_dict: dict[str, Field] = {}
        keep_first = self._collision_policy == "first"
        action = "keeping previous value" if keep_first else "overriding previous value"
        for field in entry.fields:
            normalized_key = field.key.lower()
            if normalized_key in new_fields_dict:
                logger.warning(
                    "NormalizeFieldKeys: in entry '%s': duplicate normalized key '%s' "
                    "(original '%s'); %s",
                    entry.key,
                    normalized_key,
                    field.key,
                    action,
                )
                if keep_first:
                    continue
            field.key = normalized_key
            new_fields_dict[normalized_key] = field

        entry.fields = list(new_fields_dict.values())
        return entry
