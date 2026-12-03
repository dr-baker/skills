# What the clarity toolkit can detect

One sentence can have a rare phrase, an omitted “that,” and two possible readings. Deciding which of these matters takes an editor who knows the audience. Both scanner-based skills give the editor the whole passage. The simple skill returns a free rewrite. The diagram shows the structured review, where the editor reads every sentence and records each distinct problem once.

```mermaid
flowchart LR
  text[English prose] --> corpus[Published word counts]
  text --> parse[One local spaCy parse]
  corpus --> phrase[Unseen pairs and surprising triples]
  parse --> gap[Count words between linked endpoints]
  parse --> rel[Find unmarked object relative candidates]
  parse --> stack[Collect compounds of three or more nouns]
  parse --> noun[Check verbs against noun-use evidence]
  parse --> anim[Check subject senses and verb frames]
  parse -->|Preposition present| lg[Link Grammar]
  lg --> alt[Find competing attachments]
  phrase & gap & rel & stack & noun & anim & alt --> flags[One inventory with source spans]
  flags --> groups[Group cues by sentence and put weak pairs in the background]
  text --> groups
  groups --> editor{Clear for these readers?}
  editor -->|Yes| keep[Keep]
  editor -->|Meaning is clear but wording costs effort| revise[Propose a local edit]
  editor -->|Mechanical correction| copy[Copyedit]
  editor -->|Meaning is unresolved| clarify[Ask the author]
  keep & revise & copy & clarify --> full[Apply proposed edits to a copy]
```

## Detection and editorial judgment

| Feature | What a local scan establishes | Where judgment matters |
|---|---|---|
| Word combinations | The scanner looks for adjacent words absent as a pair from 1,772,448 words of WikiText-2 and English Web Treebank training text. It also flags a word that is surprising given the two before it. Python documentation and an optional list of frequent web pairs provide independent checks. | An unseen pair can be ordinary. “Coroutine object” is absent from the general sample and appears 15 times in the Python reference. A Python audience may prefer the exact term. |
| Long dependencies | The parser supplies two words and their grammatical relation. Counting six or more intervening words is exact for that parse. | Inspect the endpoints and whether moving them helps. A wrong parse can produce a convincing-looking number. |
| Reduced object relatives | The parse of “the report the board filed” supplies the modifying clause, its subject and a possible object gap. Each nested clause gets its own finding when parsed successfully. | Inserting “that” can mark the clause boundary. “The day we met” can instead describe when something happened. |
| Stacked nouns | Three or more nouns are connected in a parsed compound. The inventory keeps the whole stack even for an established term. | “Data retention policy” can be precise. A less familiar stack may need a preposition that states how the nouns relate. |
| Denominal verbs | Noun2Verb, WordNet and noun/verb usage counts provide evidence for a noun-derived use of a verb. | A lemma can have several senses. An editor can catch a coinage the lexicon or part-of-speech tagger missed. “Email me” usually earns Keep. |
| Inanimate subjects | A parsed active subject and verb match lexical evidence about noun senses and typical subject types. Pronouns and code identifiers can supply candidates. | The editor decides what the subject refers to and whether describing a system as acting obscures responsibility. |
| Attachment ambiguity | English Link Grammar can assign the same phrase and object to multiple hosts in complete alternative parses. Search bounds appear in scan output. This extends the paper. | “With the telescope” can describe how I saw someone or identify which engineer I saw. The full passage may settle that. If it does not, the rewrite leaves the choice to the author. |

## How much to trust the flags

On 2,077 held-out English Web Treebank sentences, 5,604 of 17,119 eligible adjacent pairs were unseen in the general reference (32.7%). Of those, 1,147 contained at least one word missing from the reference. This measures how frequently a literal lookup fires on human writing. It gives no estimate of how many edits a human editor would accept. [Tagged test data](https://github.com/UniversalDependencies/UD_English-EWT/blob/r2.16/en_ewt-ud-test.conllu)

For syntax, we ran spaCy on the raw text of those sentences and compared exact labeled word pairs against the human annotations. We restricted this check to active subjects and direct objects attached to lexical verbs, with at least six intervening nonpunctuation words. Each analysis had to meet the threshold independently. The annotations and spaCy use different grammatical conventions, especially around coordination.

| Long link | Small model · exact / flagged / annotated | Transformer (ONNX INT8) · exact / flagged / annotated | Transformer precision | Transformer recall |
|---|---:|---:|---:|---:|
| Active subject | 22 / 29 / 32 | 27 / 31 / 32 | 87% | 84% |
| Direct object | 4 / 14 / 9 | 4 / 8 / 9 | 50% | 44% |

The test set had only nine annotated long-object links, so the object score may differ substantially on other writing. The scanner shows both words and their grammatical relation alongside the distance so an editor can check the link. The medium model recovered the same 26 of 41 links as the small model and raised four additional flags. The transformer recovered 31 of 41 with fewer false flags (the original PyTorch FP32 runtime flagged 9 long direct objects at 44% precision; the quantized ONNX runtime flags 8 at 50% precision). We use it throughout the scanner. [English Web Treebank](https://universaldependencies.org/treebanks/en_ewt/) · [spaCy English models](https://spacy.io/models/en)

To avoid PyTorch’s startup time and 2.5 GiB deserialization spike, the scanner extracts the pinned `en_core_web_trf` weights once into a local ONNX cache (FP16 memory-mapped word embeddings, FP32 outer encoder layers, and symmetric INT8 middle layers) and compiles the corpus reference into a local SQLite index. The one-time cold build peaks around 1.7 GiB while extracting the wheel; once cached (about 480 MiB on disk), warm scans run at about 285–370 MiB peak RSS with zero idle resident memory. Across the nine saved benchmark passages, the ONNX runtime reproduces all 531 flags of the PyTorch baseline identically; across the 2,077 EWT test sentences, quantization produces different scanner syntax flags on 70 sentences while preserving the same 31/41 long-link recall and aligning with the paper’s parser. [Paper, Appendix B](https://arxiv.org/html/2610.29162v1#A2)

## Why keep this architecture

| Option | Gain | Cost |
|---|---|---|
| A single LLM prompt | Smallest implementation. Good at meaning, audience and paraphrase. | Inventories vary between runs. The model cannot establish corpus rarity from intuition, and an omitted feature can disappear from the review. |
| Local scan and human editor | Repeatable rules, source spans and measured phrase counts. The author controls every edit. | The reader must inspect noisy flags, supply missing semantic cases and write replacements. spaCy uses a trained parser. |
| Local scan and a free rewrite (`clarify`) | The editor sees the source and every flag. It can reorganize the passage in one pass. | The output is revised prose. A reader who wants a reason for each edit needs the structured review. |
| Local scan and a structured review (`clarify-strict`) | The editor records reasons, focused questions, and exact replacements. The renderer checks the IDs and assembles the rewrite. | Editorial decisions vary by reviewer. The CLI sends one request for the passage and may request one repair if validation fails. The editor still needs to check the meaning. |
| Reconcile two whole parses or force spaCy to adopt an LLM-selected tree | Useful when another system requires a single complete tree with prescribed attachments. | Here an editor needs only the competing words, the context and the resulting readings. Reconciliation adds a second representation and a place for an intended meaning to be silently assumed. |

The paper measured differences across collections of texts. Its genre-specific, smoothed trigram perplexity and sentence-length-standardized dependency statistics answer corpus questions. This toolkit exposes local counts, thresholds and candidates an editor can inspect one occurrence at a time. The lexical and parse checks have no general guarantee of completeness, and these tests do not establish a gain in human comprehension. [Paper, Appendix B](https://arxiv.org/html/2610.29162v1#A2)

To reproduce the syntax comparison, download the linked r2.16 test file and run `~/.cache/clarity-review/venv/bin/python references/evaluate.py en_ewt-ud-test.conllu` from the skill directory. [Evaluation code](evaluate.py) · [Corpus sources, licenses and phrase thresholds](SOURCES.md)
