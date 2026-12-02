"""Find competing English PP attachments in Link Grammar's complete linkages."""

import ctypes as C
from collections import defaultdict
from contextlib import ExitStack, contextmanager
from ctypes.util import find_library


_ASCII_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})
_COORDINATING_CONJUNCTIONS = frozenset({"and", "but", "for", "nor", "or", "so", "yet"})


def _is_valid_host(text, start, end):
    """Reject empty spans, punctuation/symbol tokens, and coordinating conjunctions."""
    if not (0 <= start < end <= len(text)):
        return False
    token = text[start:end].strip()
    if not token or not any(ch.isalnum() for ch in token):
        return False
    return token.casefold() not in _COORDINATING_CONJUNCTIONS


def _library():
    path = find_library("link-grammar")
    if not path:
        raise OSError("Link Grammar's shared library was not found")
    lib = C.CDLL(path)
    handle, string, integer, index, boolean = C.c_void_p, C.c_char_p, C.c_int, C.c_size_t, C.c_bool
    signatures = {
        "linkgrammar_get_version": (string,),
        "linkgrammar_get_dict_version": (string, handle),
        "dictionary_create_lang": (handle, string),
        "dictionary_delete": (None, handle),
        "parse_options_create": (handle,),
        "parse_options_delete": (integer, handle),
        "parse_options_set_verbosity": (None, handle, integer),
        "parse_options_set_spell_guess": (None, handle, integer),
        "parse_options_set_repeatable_rand": (None, handle, boolean),
        "parse_options_set_linkage_limit": (None, handle, integer),
        "parse_options_set_max_parse_time": (None, handle, integer),
        "parse_options_reset_resources": (None, handle),
        "parse_options_resources_exhausted": (boolean, handle),
        "sentence_create": (handle, string, handle),
        "sentence_delete": (None, handle),
        "sentence_split": (integer, handle, handle),
        "sentence_length": (integer, handle),
        "sentence_parse": (integer, handle, handle),
        "sentence_num_linkages_found": (integer, handle),
        "sentence_num_valid_linkages": (integer, handle),
        "linkage_create": (handle, index, handle, handle),
        "linkage_delete": (None, handle),
        "linkage_get_num_links": (index, handle),
        "linkage_get_link_label": (string, handle, index),
        "linkage_get_link_lword": (index, handle, index),
        "linkage_get_link_rword": (index, handle, index),
        "linkage_get_word_char_start": (index, handle, index),
        "linkage_get_word_char_end": (index, handle, index),
    }
    for name, (result, *args) in signatures.items():
        try:
            function = getattr(lib, name)
        except AttributeError as error:
            raise OSError(f"Installed Link Grammar lacks {name}") from error
        function.argtypes = args
        function.restype = result
    return lib


@contextmanager
def attachment_parser(linkage_limit=64):
    """Load the optional native library and English dictionary once for a scan."""
    if not 1 <= linkage_limit <= 2**31 - 1:
        raise ValueError("linkage_limit must be a positive C integer")
    lib = _library()
    with ExitStack() as resources:
        opts = lib.parse_options_create()
        if not opts:
            raise OSError("Link Grammar could not create parse options")
        resources.callback(lib.parse_options_delete, opts)
        lib.parse_options_set_verbosity(opts, 0)
        lib.parse_options_set_spell_guess(opts, 0)
        lib.parse_options_set_repeatable_rand(opts, True)
        lib.parse_options_set_linkage_limit(opts, linkage_limit)
        lib.parse_options_set_max_parse_time(opts, 2)
        dictionary = lib.dictionary_create_lang(b"en")
        if not dictionary:
            raise OSError("Link Grammar could not load its English dictionary")
        resources.callback(lib.dictionary_delete, dictionary)
        parser = _Parser(lib, opts, dictionary, linkage_limit)
        try:
            yield parser
        finally:
            parser.dictionary = None


def _attachments(lib, linkage):
    """Yield a PP and host only when this linkage assigns one host and one object."""
    hosts, objects = defaultdict(set), defaultdict(set)
    for i in range(lib.linkage_get_num_links(linkage)):
        label = lib.linkage_get_link_label(linkage, i)
        if label.startswith((b"MVp", b"Mp")):
            host = lib.linkage_get_link_lword(linkage, i)
            prep = lib.linkage_get_link_rword(linkage, i)
            hosts[prep].add(host)
        elif label.startswith(b"J") and not label[1:2].isupper():
            prep = lib.linkage_get_link_lword(linkage, i)
            obj = lib.linkage_get_link_rword(linkage, i)
            objects[prep].add(obj)

    def span(word):
        return (lib.linkage_get_word_char_start(linkage, word),
                lib.linkage_get_word_char_end(linkage, word))

    for prep, targets in hosts.items():
        if len(targets) == 1 and len(objects[prep]) == 1:
            (host,), (obj,) = targets, objects[prep]
            yield (span(prep), span(obj)), span(host)


class _Parser:
    def __init__(self, lib, opts, dictionary, linkage_limit):
        self.lib = lib
        self.opts = opts
        self.dictionary = dictionary
        self.linkage_limit = linkage_limit
        self.version = lib.linkgrammar_get_version().decode()
        self.dictionary_version = (lib.linkgrammar_get_dict_version(dictionary) or b"unknown").decode()

    def analyze(self, text):
        """Return sentence-relative candidates and an optional coverage diagnostic."""
        if self.dictionary is None:
            raise RuntimeError("Link Grammar parser is closed")
        if "\0" in text:
            return [], {"reason": "invalid_input"}
        if len(text) > 4096:
            return [], {"reason": "length_limit", "character_limit": 4096}
        lib = self.lib
        sentence = lib.sentence_create(text.translate(_ASCII_QUOTES).encode("utf-8"), self.dictionary)
        if not sentence:
            return [], {"reason": "invalid_input"}
        try:
            lib.parse_options_reset_resources(self.opts)
            if lib.sentence_split(sentence, self.opts) < 0:
                return [], {"reason": "invalid_input"}
            if lib.sentence_length(sentence) > 82:  # Two virtual wall tokens.
                return [], {"reason": "length_limit", "token_limit": 80}
            parsed = lib.sentence_parse(sentence, self.opts)
            if lib.parse_options_resources_exhausted(self.opts):
                return [], {"reason": "resource_limit"}
            if parsed < 0:
                return [], {"reason": "parse_error"}
            found = lib.sentence_num_linkages_found(sentence)
            valid = lib.sentence_num_valid_linkages(sentence)
            alternatives = defaultdict(set)
            for i in range(valid):
                linkage = lib.linkage_create(i, sentence, self.opts)
                if not linkage:
                    return [], {"reason": "linkage_unavailable"}
                try:
                    for phrase, host in _attachments(lib, linkage):
                        alternatives[phrase].add(host)
                finally:
                    lib.linkage_delete(linkage)
        finally:
            lib.sentence_delete(sentence)

        candidates = []
        for ((start, prep_end), (_, end)), hosts in sorted(alternatives.items()):
            if not (0 <= start < prep_end <= end <= len(text)):
                continue
            valid_hosts = sorted((a, b) for a, b in hosts if _is_valid_host(text, a, b))
            if len(valid_hosts) > 1:
                targets = [{"text": text[a:b], "start": a, "end": b} for a, b in valid_hosts]
                candidates.append({"start": start, "end": end, "prep": text[start:prep_end],
                                   "targets": targets})
        diagnostic = None
        if found > self.linkage_limit:
            diagnostic = {"reason": "linkage_limit", "found": found, "examined": valid,
                          "limit": self.linkage_limit}
        elif not valid:
            diagnostic = {"reason": "no_complete_parse"}
        return candidates, diagnostic
