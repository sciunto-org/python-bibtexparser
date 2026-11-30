.. _customizing:

===========
Customizing
===========


.. image:: https://user-images.githubusercontent.com/4815944/193734283-f19f94e8-7986-4acf-b1a3-1d215e297224.png
  :width: 800
  :alt: BibtexParser v2 architecture


The core functionality of bibtexparser is deliberately kept simple:

* Upon parsing, the input string is merely split into different parts (blocks) and corresponding subparts (fields, keys, ...).
* Upon writing, the splitting is reversed and the blocks are joined together again, with few formatting options.

Advanced transformations of blocks, such as sorting, encoding, cross-referencing, etc. are not part of the core functionality,
but can be optionally added to the parse stack by using the corresponding middleware layers:
Middleware layers helper classes providing the functionality take a library object and return a new, transformed version of said library.

Middleware Layers
-----------------

.. code-block:: python

    import bibtexparser.middlewares as m

    # We want to add three new middleware layers to our parse stack:
    layers = [
        m.MonthIntMiddleware(), # Months should be represented as int (0-12)
        m.SeparateCoAuthors(), # Co-authors should be separated as list of strings
        m.SplitNameParts() # Individual Names should be split into first, von, last, jr parts
    ]
    library = bibtexparser.parse_file('bibtex.bib', append_middleware=layers)

This example adds three new middleware layers to the parse stack:

1. The first layer converts the month field (which may be represented as String ("February"), native string reference (feb) or integer (2) to the integer representation (0-12).
2. The second layer splits the author field into a list of authors (and similarly for editors, translators, etc.).
3. The third layer splits the author names into a object representing the first, von, last and jr parts of the name.

Default Parse-Stack
^^^^^^^^^^^^^^^^^^^

BibtexParser foresees a default parse stack; i.e., some middleware is automatically applied as we assume it to be
part of the expected functionality for most users.

Currently, the default parse stack consists of the following layers:

* :class:`bibtexparser.middlewares.ResolveStringReferencesMiddleware`: De-Reference reference to @string definitions.
* :class:`bibtexparser.middlewares.RemoveEnclosingMiddleware`: Removes enclosing (e.g. curly braces or "") from values.

The default write stack consists of the following layers:

* :class:`bibtexparser.middlewares.AddEnclosingMiddleware`: Encloses values in curly braces where needed.

When specifying their own stack, user get to chose if they want to add to or overwrite the default stack
by selecting the corresponding argument when calling :code:`bibtexparser.parse` or :code:`bibtexparser.write`:

* :code:`append_middleware`: Add middleware to the default parse stack (similarly :code:`prepend_middleware` for write stack).
* :code:`parse_stack`: Overwrite the default parse stack (similarly :code:`write_stack` for write stack).

.. warning::
    The default parse and write stacks may change on **minor** version updates.
    To reduce the risk of unnoticed changes in parsing stack, critical applications may want to hard-code
    the full parse stack in their code using :code:`parse_stack` and :code:`write_stack` arguments.

Core Middleware
^^^^^^^^^^^^^^^

bibtexparser comes with a number of middleware options:

.. _middleware_encoding:

Encoding and Enclosing of Values
::::::::::::::::::::::::::::::::

* :mod:`bibtexparser.middlewares.AddEnclosingMiddleware`
* :mod:`bibtexparser.middlewares.RemoveEnclosingMiddleware`
* :mod:`bibtexparser.middlewares.LatexEncodingMiddleware`
* :mod:`bibtexparser.middlewares.LatexDecodingMiddleware`

The LaTeX encoding and decoding middlewares transform all entry fields by default.
Pass ``exclude_fields`` to skip a collection of exact field keys; matching is case-insensitive,
and the default is an empty collection. For example, this keeps identifiers unchanged while
decoding regular text fields:

.. code-block:: python

    library = bibtexparser.parse_string(
        bibtex,
        append_middleware=[
            m.LatexDecodingMiddleware(exclude_fields=("url", "doi", "custom_url"))
        ],
    )

``@string`` blocks are still transformed. With the default parse stack, a field that is a single
``@string`` reference is resolved before appended middleware runs, so it keeps the string's
original value. This does not hold for a ``#`` concatenation, which is not resolved by default
and so uses the transformed ``@string`` once written, or for a reference to an ``@string`` already
transformed by an earlier ``parse_string(..., library=...)`` call. Excluded values are preserved
verbatim, which keeps plain identifiers containing a literal ``~`` intact; LaTeX escapes in those
fields are not decoded.

.. _middleware_references:

Value References and Representation
:::::::::::::::::::::::::::::::::::

* :mod:`bibtexparser.middlewares.ResolveStringReferencesMiddleware`
* :mod:`bibtexparser.middlewares.MonthIntMiddleware`
* :mod:`bibtexparser.middlewares.MonthAbbreviationMiddleware`
* :mod:`bibtexparser.middlewares.MonthLongStringMiddleware`

.. _middleware_names:

Names
:::::

* :mod:`bibtexparser.middlewares.SeparateCoAuthors`
* :mod:`bibtexparser.middlewares.MergeCoAuthors`
* :mod:`bibtexparser.middlewares.SplitNameParts` (requires SeparateCoAuthors to be applied first)
* :mod:`bibtexparser.middlewares.MergeNameParts`

.. _middleware_sorting:

Sorting
:::::::

* :mod:`bibtexparser.middlewares.SortBlocksMiddleware`
* :mod:`bibtexparser.middlewares.SortBlocksByTypeAndKeyMiddleware`
* :mod:`bibtexparser.middlewares.SortFieldsAlphabeticallyMiddleware`
* :mod:`bibtexparser.middlewares.SortFieldsCustomMiddleware`

:class:`bibtexparser.middlewares.SortBlocksMiddleware` allows sorting blocks by any custom criterion:
It takes a sort-key function which - as the ``key`` argument of Python's built-in :func:`sorted` -
maps each block to a value to sort by. For example, to write a library with its entries sorted by year:

.. code-block:: python

    import bibtexparser
    import bibtexparser.middlewares as m
    from bibtexparser.model import Entry

    def by_year(block):
        # Tuple sort keys allow sorting libraries with mixed block types:
        # Non-entries (e.g. @string) and entries without a year are put on top,
        # remaining entries are sorted by year, ties broken by citation key.
        if isinstance(block, Entry) and "year" in block:
            return (1, int(block["year"]), block.key)
        return (0, 0, "")

    library = bibtexparser.parse_file("bibtex.bib")
    bibtexparser.write_file(
        "sorted.bib", library, prepend_middleware=[m.SortBlocksMiddleware(key=by_year)]
    )

Descending order is available via ``reverse=True``. By default, comments remain attached
to the (entry or other) block they precede; pass ``preserve_comments_on_top=False`` to sort
them like any other block. The sort is stable, i.e., blocks with equal sort keys remain
in their previous order. See the class docstring for further details, e.g., on how to use
comparator functions instead of sort-key functions.

.. note::
    As opposed to bibtexparser v1, the en- and decoding of latex characters is now handled by a third-party library.
    Previously, this part was responsible for much of the code complexity and bugs in bibtexparser,
    and leaving this to an established solution is intended to make the use of bibtexparser much more stable,
    even if it comes at the cost of slightly reduced functionality and performance.
    See the migration docs, if you are migrating from bibtexparser v1.

Write your own Middleware
^^^^^^^^^^^^^^^^^^^^^^^^^

Functions working on blocks individually
::::::::::::::::::::::::::::::::::::::::

Should extend the :class:`bibtexparser.middlewares.BlockMiddleware` class.
This includes functionalities similar to
:ref:`middleware_encoding`, :ref:`middleware_references`, and :ref:`middleware_names`.

*   Basic example:

    .. code-block:: python

        from bibtexparser.middlewares import BlockMiddleware

        class MyMiddleware(BlockMiddleware):
            def transform_entry(self, entry, *args, **kwargs):
                # Do something with the entry, e.g.
                entry["title"] = entry["title"].lower()
                # Return the transformed entry
                return entry

*   Initialize the middleware with some parameters:

    .. code-block:: python

        from bibtexparser.middlewares import BlockMiddleware

        class MyMiddleware(BlockMiddleware):
            def __init__(self, my_param):
                self.my_param = my_param
                super().__init__()

            def transform_entry(self, entry, *args, **kwargs):
                # Do something with the entry, e.g.
                entry["title"] = entry["title"].lower()
                # Return the transformed entry
                return entry

Library-wide transformations
::::::::::::::::::::::::::::

Should extend the :class:`bibtexparser.middlewares.LibraryMiddleware` class.
This includes functionalities similar to sorting blocks
(e.g. :mod:`bibtexparser.middlewares.SortBlocksByTypeAndKeyMiddleware`).

.. note::
    For custom sorting, you usually don't have to write your own middleware:
    Pass a sort-key function to :class:`bibtexparser.middlewares.SortBlocksMiddleware`
    instead (see :ref:`middleware_sorting`).

Warning
:::::::

:class:`bibtexparser.middlewares.BlockMiddleware` and :class:`bibtexparser.middlewares.LibraryMiddleware`
have two default arguments:

*   ``allow_parallel_execution=True``, see :py:meth:`bibtexparser.middlewares.Middleware.allow_inplace_modification`.
*   ``allow_inplace_modification=True``, see :py:meth:`bibtexparser.middlewares.Middleware.allow_parallel_execution`.

If you want to change these defaults, specify them in the call to the super constructor. E.g.:

.. code-block:: python

    from bibtexparser.middlewares import BlockMiddleware

    class MyMiddleware(BlockMiddleware):
        def __init__(self, my_param):
            self.my_param = my_param
            super().__init__(
                allow_parallel_execution = False,
                allow_inplace_modification = False,
            )

        def transform_entry(self, entry, *args, **kwargs):
            # Do something with the entry, e.g.
            entry["title"] = entry["title"].lower()
            # Return the transformed entry
            return entry

Community-Provided Middleware
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

We encourage users to provide their own middleware layers and share them with the community.
We are happy to provide a list of community-provided middleware layers here, so please let us know if you have written one!
See ``CONTRIBUTING.md`` for suggestions how to contribute.

Metadata Fields
^^^^^^^^^^^^^^^

All blocks have a :code:`metadata` attribute, which is a dictionary of arbitrary middleware-value pairs.
This is intended for middleware layers to store metadata about the transformation made by them,
which in turn can be used by other middleware layers (e.g. to reverse the transformation).

The metadata attribute and its exact specification is still experimental and subject to breaking changes
even within minor/path versions. Even when not experimental anymore, it is not intended to be used by users directly,
and may be changed as needed by the corresponding middleware maintainers.

.. _value_enclosing:

Enclosing of Values when Writing
--------------------------------

When writing a library, the :class:`bibtexparser.middlewares.AddEnclosingMiddleware`
(part of the default write stack) decides for each value whether to enclose it
in curly braces or quotes. By default, values are enclosed in curly braces
(integers in common int-fields can be left unenclosed, see the middleware's docstring).

Values that must not be enclosed — as enclosing would change their semantics —
demand this via the ``enclosing`` attribute on the ``Field`` (or ``String``) instance,
which takes precedence over all other enclosing rules. This applies for example to
bibtex string references and concatenation expressions, such as month macros:

.. code-block:: python

    library = bibtexparser.parse_string('@article{k, month = {1}, year = {2000}}')
    bib_str = bibtexparser.write_string(
        library,
        prepend_middleware=[bibtexparser.middlewares.MonthAbbreviationMiddleware()],
    )
    # The month abbreviation middleware demands `month.enclosing = "no-enclosing"`,
    # hence the written entry contains `month = jan` (a string reference)
    # and not `month = {jan}` (a literal).

Note that ``write_string`` / ``write_file`` never modify the passed library
(``library.entries[0]["month"]`` is still ``"1"`` above), unless *every* middleware
in the unparse stack allows in-place modification, e.g.
``unparse_stack=default_unparse_stack(allow_inplace_modification=True)``.

You may also set the demand manually, e.g. ``entry.fields_dict["title"].enclosing = '"'``
to enforce quotes for a specific field. Allowed values are ``'{'``, ``'"'`` and
``'no-enclosing'``; ``None`` (the default) leaves the choice to the middleware.
Note that assigning a new ``value`` to a field resets its ``enclosing`` to ``None``.

.. _writing_formatting:

Formatting Options for Writing
------------------------------

Basic formatting options (e.g. indentation, line breaks, etc.) have no influence on the :class:`bibtexparser.bparser.Library`
representation and should not / cannot therefore be specified as middleware layers.
These options are instead specified as arguments to the :code:`bibtexparser.write` function.
Specifically, a user may pass a :class:`bibtexparser.BibtexFormatter` object to the :code:`bibtex_format` argument of :code:`bibtexparser.write`.

.. code-block:: python

    bibtex_format = bibtexparser.BibtexFormat()
    bibtex_format.indent = '    '
    bibtex_format.block_separator = '\n\n'
    bib_str = bibtexparser.write_string(library, bibtex_format=bibtex_format)

A few more options are provided and we refer to the docstrings of :class:`bibtexparser.BibtexFormat` for details.
Note: Sorting of blocks and fields is done with the corresponding middleware, as described above.
