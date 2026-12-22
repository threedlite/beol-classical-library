# Copyright policy

translate_kit is for translating **public-domain** texts. The kit enforces what it can;
the rest is your responsibility. This is not legal advice: check the law that applies
to you.

## Before you start

1. **The work itself must be in the public domain** where you publish (in many
   jurisdictions, the author died more than 70 years ago; works published long ago are
   generally safe).
2. **The edition matters.** A modern critical edition, its introduction and its notes can
   be protected even when the text it edits is not. Some jurisdictions also grant rights in
   scholarly editions of old texts. Prefer old printed editions, or transcriptions that
   contain only the author's text.
3. Record the source, the edition and the reason it is public domain in the work's
   `work.json` (`source.notes`).

## What the kit enforces

- **Only the author's text is translated.** The Wikisource adapter strips footnotes,
  reference lists and editorial templates. For plain-text sources, remove apparatus before
  feeding them in.
- **No published translation is ever an input.** No prompt, glossary or context contains
  any existing translation, in any language.
- **Every translating prompt forbids reproducing or recalling a published translation.**
  The reviewers flag any ADDITION without basis in the source, which is how memorized
  passages from another translation would show up.
- **The glossary is chosen by the models from the work's own text,** not copied from any
  translation's term list.

## What it cannot guarantee

Language models may have read published translations during training. The safeguards
above make reproduction unlikely and detectable, but cannot rule it out completely. For a
work with a famous modern translation, spot-check a few well-known passages before
publishing.
