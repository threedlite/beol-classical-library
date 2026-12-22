"""Source-language helpers for the translation kit.

Each language profile supplies what the engine needs to handle text it cannot read:
  units(s)        -> list of countable units (words; characters for CJK)
  join(units)     -> text from units
  norm(s)         -> normalized text for matching (diacritics, letter variants)
  tokens(s)       -> set of normalized tokens, with clitic-stripped variants
  script          -> regex matching the source script (to detect untranslated output)
  sent_end        -> regex splitting text after sentence-ending punctuation
  clause_start(prev, u, nxt=None) -> True if unit u plausibly begins a new clause (for
                     cutting over-long sentences); nxt is the following unit when known
Add a profile by subclassing Lang and registering it in PROFILES.
"""
import re, unicodedata


class Lang:
    script = re.compile(r"(?!x)x")          # matches nothing: source script = target script
    translit = "Use the standard scholarly form of names, spelled the same way every time."
    sent_end = re.compile(r"(?<=[.!?;:])\s+")
    clitics = None                          # regex of proclitics to strip, or None

    def units(self, s): return s.split()
    def join(self, us): return " ".join(us)
    def count(self, s): return len([u for u in self.units(s) if re.search(r"\w", u)])
    def norm(self, s):
        s = unicodedata.normalize("NFKD", s.lower())
        return "".join(ch for ch in s if not unicodedata.combining(ch))
    def tokens(self, s):
        out = set()
        for t in re.findall(r"\w+", self.norm(s)):
            out.add(t)
            if self.clitics:
                st = self.clitics.sub("", t)
                if len(st) >= 2: out.add(st)
        return out
    def clause_start(self, prev, u, nxt=None):
        return prev.endswith((",", ";"))
    # term matching: a text becomes a sequence of key-sets; a term matches where its
    # key sequence occurs (each term key in the corresponding token's key-set)
    def keys(self, word):
        k = self.norm(word)
        out = {k}
        if self.clitics:
            st = self.clitics.sub("", k)
            if len(st) >= 2: out.add(st)
        return out
    def seq(self, text, suffixes=True):
        return [self.keys(t) for t in re.findall(r"\w+", text)]
    def term_key(self, term):
        """Canonical key sequence for a glossary term (one key per word)."""
        return [min(self.keys(t), key=len) for t in re.findall(r"\w+", term)]
    # proper names: matched more strictly (see Arabic)
    def name_seq(self, text): return self.seq(text, suffixes=False)
    def name_key(self, term): return self.term_key(term)


def count_term(seq, key):
    """Occurrences of term key sequence `key` in text key-set sequence `seq`."""
    n, L = 0, len(key)
    if not L: return 0
    for i in range(len(seq) - L + 1):
        if all(key[j] in seq[i + j] for j in range(L)): n += 1
    return n


class Arabic(Lang):
    translit = ("Transliterate names in IJMES style, consistently: long vowels ā ī ū; ḥ ṣ ḍ ṭ ẓ; ʿ for ʿayn and ʾ "
                "for hamza; th, kh, dh, sh, gh; the article always al- (al-Rashīd, al-Shām); 'Ibn' inside names. "
                "Use the established English form only for very common places and peoples (Egypt, Iraq, the Arabs).")
    script = re.compile(r"[؀-ۿ]{2,}")
    sent_end = re.compile(r"(?<=[.!?؟:؛])\s+")
    _DIAC = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
    _CLITIC = re.compile(r"^(?:و|ف)?(?:ب|ل|ك)?(?:ال)?")

    def count(self, s): return len(re.findall(r"[ء-ي]+", s))
    def norm(self, s):
        s = self._DIAC.sub("", s)
        return s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ٱ", "ا").replace("ى", "ي")
    def tokens(self, s):
        out = set()
        for t in re.findall(r"[ء-ي]+", self.norm(s)):
            out.add(t)
            if t.startswith("لل"): out.add(t[2:])
            st = self._CLITIC.sub("", t)
            if len(st) >= 2: out.add(st)
        return out
    def clause_start(self, prev, u, nxt=None):
        # a word ending in ، or beginning with the conjunctions و / ف
        return prev.endswith(("،", ",")) or bool(re.match(r"^[وف]", u))
    _SUFFIX = re.compile(r"(هما|هم|هن|ها|نا|كم|كما|ه)$")
    def keys(self, word, suffixes=True):
        k = self.norm(word)
        out = {k}
        if k.startswith("لل"): out.add(k[2:])
        st = self._CLITIC.sub("", k)
        if len(st) >= 2: out.add(st)
        for base in (list(out) if suffixes else []):                     # possessive suffixes: عصبيتهم -> عصبية
            m = self._SUFFIX.search(base)
            if m and len(base) - len(m.group(1)) >= 3:
                b = base[: -len(m.group(1))]
                out.add(b); out.add(b[:-1] + "ة" if b.endswith("ت") else b)
        return out
    def seq(self, text, suffixes=True):
        # a separately written conjunction (و سلم) is a clitic, not a word; suffixes=False
        # for proper names, which never take possessive suffixes (أبوابه is not الأبواب)
        return [self.keys(t, suffixes) for t in re.findall(r"[\u0621-\u064A]+", self.norm(text)) if t not in ("و", "ف")]
    def term_key(self, term):
        out = []
        for t in re.findall(r"[\u0621-\u064A]+", self.norm(term)):
            if t in ("و", "ف"): continue
            k = self._CLITIC.sub("", t)
            out.append(k if len(k) >= 2 else t)
        return out
    # Names keep the article: a name written with al- (الأبواب, a place) must not match the
    # article-less common noun (أبواب الإمارة, "the branches of authority"). Only the
    # conjunction/preposition proclitics are stripped; لل becomes ال.
    _PROCLITIC = re.compile(r"^(?:و|ف)?(?:ب|ك)?")
    def _name_word(self, t):
        if re.match(r"^(?:و|ف)?لل", t): return "ال" + re.sub(r"^(?:و|ف)?لل", "", t)
        st = self._PROCLITIC.sub("", t)
        if st.startswith("ل") and st[1:].startswith("ال"): st = st[1:]
        return st if len(st) >= 2 else t
    def name_seq(self, text):
        return [{self._name_word(t), t} for t in re.findall(r"[\u0621-\u064A]+", self.norm(text)) if t not in ("و", "ف")]
    def name_key(self, term):
        return [self._name_word(t) for t in re.findall(r"[\u0621-\u064A]+", self.norm(term)) if t not in ("و", "ف")]


class Latin(Lang):
    """Latin-script European languages (French, German, Latin, Spanish, Italian …)."""
    def clause_start(self, prev, u, nxt=None):
        return prev.endswith((",", ";", ":")) or u.lower() in {
            "et", "and", "und", "y", "e", "mais", "but", "sed", "autem", "aber", "pero", "ma"}


# Greek letters: Greek and Coptic plus Greek Extended, without the spacing diacritics
# (keraia U+0374, tonos U+0384/5, ano teleia U+0387, question mark U+037E, the standalone
# breathings U+1FBD–1FC1 … used as elision apostrophes), so δ᾿ tokenises as δ and ιβʹ as ιβ.
_GL = ("Ͱ-ͳͶ-ͽͿ-ΆΈ-Ͽἀ-ᾼιῂ-ῌ"
       "ῐ-Ίῠ-Ῥῲ-ῼ")
_GWORD = re.compile(f"[{_GL}]+")


class Greek(Lang):
    """Ancient Greek, polytonic. The engine cannot read it, so: normalisation drops accents,
    breathings, iota subscript and length marks, folds final and lunate sigma and the letter
    variants; term keys are rule-based stems (one ending from a closed list, leaving at least
    three letters, four for a one-letter ending) so a glossary term matches its inflected
    forms; `-μα` nouns also key on the nominative (σώματος → σωμα). Augment, reduplication and
    crasis are not handled. Precision is below the Arabic profile's, so count-based glossary
    checks are advisory until measured on a pilot (GREEK_PLAN.md 4.2)."""
    translit = ("Use the established English form of a name where one exists (Plato, Thucydides, Athens, "
                "Aeschylus); otherwise transliterate directly and consistently: k not c, ch, ai, oi, ou, y for υ "
                "alone and u in diphthongs, long vowels unmarked, -os/-on/-e endings kept.")
    # untranslated Greek in the output: a whole word of two or more letters that is not a letter
    # numeral (ιβʹ, written with keraia, tonos, prime or apostrophe)
    script = re.compile(f"(?<![{_GL}])[{_GL}]{{2,}}(?![{_GL}ʹ΄ʹˊ'ʹ΄])")
    # . ; and the Greek question mark end sentences; · and : end clauses (clause_start)
    sent_end = re.compile("(?<=[.;;!?])\\s+")
    _VARIANTS = str.maketrans({"ς": "σ", "ϲ": "σ", "ϐ": "β", "ϑ": "θ", "ϰ": "κ", "ϱ": "ρ", "ϵ": "ε",
                               "ϖ": "π", ";": ";", "·": "·"})
    _NOMINAL = ("ματων ματος ματι ματα μασι ονος ονες ονι ονα εως εις οις ους ων ος ου ον οι ης ην αι ας "
                "αν ις ει ιν μα ω η α ε").split()
    _VERBAL = "ονται εσθαι οντος οντες ουσιν ουσι ομεν ουσα εται σθαι ειν ετε εις ει ων ον ω".split()
    # the lists are written with final ς; keys are compared after norm(), which folds it to σ
    _NOMINAL = [e.replace("ς", "σ") for e in _NOMINAL]
    _VERBAL = [e.replace("ς", "σ") for e in _VERBAL]
    _ALL = sorted(set(_NOMINAL) | set(_VERBAL), key=len, reverse=True)
    _NOM = sorted(set(_NOMINAL), key=len, reverse=True)
    _PREPOSITIVE = set("και αλλα ωστε επει επειδη οτι ει εαν ινα ως οτε οταν διοτι".split())
    _POSTPOSITIVE = set("δε γαρ μεν ουν τε δη αρα τοι".split())

    def count(self, s): return len(_GWORD.findall(s))
    def norm(self, s):
        s = unicodedata.normalize("NFD", s.lower())
        return "".join(ch for ch in s if not unicodedata.combining(ch)).translate(self._VARIANTS)
    def _stems(self, k, endings):
        out = {k}
        for e in endings:
            if k.endswith(e) and len(k) - len(e) >= (4 if len(e) == 1 else 3):
                st = k[: -len(e)]; out.add(st)
                if st.endswith("ματ"): out.add(st[:-1])             # σωματ-ος → σωμα
        return out
    def keys(self, word, endings=None):
        return self._stems(self.norm(word), endings or self._ALL)
    def tokens(self, s):
        out = set()
        for t in _GWORD.findall(s): out |= self.keys(t)
        return out
    def seq(self, text, suffixes=True):
        return [self.keys(t) for t in _GWORD.findall(text)]
    def term_key(self, term):
        return [min(self.keys(t), key=len) for t in _GWORD.findall(term)]
    def name_seq(self, text):
        return [self.keys(t, self._NOM) for t in _GWORD.findall(text)]
    def name_key(self, term):
        return [min(self.keys(t, self._NOM), key=len) for t in _GWORD.findall(term)]
    def clause_start(self, prev, u, nxt=None):
        # a clause begins after , · : ; — or at a prepositive conjunction — or one word before a
        # postpositive particle (ὁ δὲ …), which needs the next unit when the caller has it
        if prev.endswith((",", ":", ";", "·", "·", ";")): return True
        if self.norm(u) in self._PREPOSITIVE: return True
        return bool(nxt) and self.norm(nxt) in self._POSTPOSITIVE


class Persian(Arabic):
    pass


class CJK(Lang):
    """Chinese/Japanese: units are characters; no spaces between words."""
    script = re.compile(r"[぀-ヿ一-鿿]{2,}")
    sent_end = re.compile(r"(?<=[。！？；])")
    def units(self, s): return [ch for ch in s if not ch.isspace()]
    def join(self, us): return "".join(us)
    def count(self, s): return len(re.findall(r"[぀-ヿ一-鿿]", s))
    def tokens(self, s): return set(re.findall(r"[぀-ヿ一-鿿]", s))
    def clause_start(self, prev, u, nxt=None): return prev in "，、："


PROFILES = {"ar": Arabic, "fa": Persian, "la": Latin, "fr": Latin, "de": Latin, "es": Latin,
            "it": Latin, "en": Latin, "grc": Greek, "el": Greek, "zh": CJK, "ja": CJK}


def get(code):
    if code not in PROFILES:
        raise SystemExit(f"no language profile for '{code}'; add one in langs.py (have: {sorted(PROFILES)})")
    return PROFILES[code]()
