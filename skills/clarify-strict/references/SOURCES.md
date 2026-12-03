# English reference

The scanner reads `english.json.gz` locally. It contains derived counts and lexical categories. To rebuild it with Python 3.12, run `python references/build.py /path/to/source-cache` from the skill directory. The builder verifies each input against its pinned SHA-256 digest and replaces the existing index after compression finishes.

| Source | Material used | Terms |
|---|---|---|
| [WikiText-2 v1](https://huggingface.co/datasets/Salesforce/wikitext), Stephen Merity and colleagues, from Wikipedia contributors | Training split, 1,599,308 alphabetic tokens from Wikipedia articles. The [pinned text](https://github.com/pytorch/examples/tree/acc295dc7b90714f1bf47f06004fc19a7fe235c4/word_language_model/data/wikitext-2) represents rare vocabulary as `<unk>`. | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |
| [UD English Web Treebank r2.16](https://github.com/UniversalDependencies/UD_English-EWT/tree/r2.16), Silveira and colleagues and subsequent UD contributors | Training split, 173,140 alphabetic tokens from reviews, email, blogs and other web writing. Its annotations also supply noun and verb counts. | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [Python 3.12.10 documentation](https://www.python.org/ftp/python/doc/3.12.10/), Python Software Foundation and contributors | 873,808 alphabetic tokens from the tutorial, language reference and library reference. Includes examples. Separate counts show when an unseen general-English pair occurs in Python material. | [PSF and accompanying notices](PYTHON-LICENSE) |
| [Noun2Verb](https://github.com/jadeleiyu/noun2verb/tree/1c51203b1031746465b8ef9c6691314a72db1f3b), Lei Yu and Yang Xu | Candidate noun bases from the adult English table. Excludes rows with identical target and paraphrasing predicate, forms without noun evidence and strongly verb-dominant forms in EWT. 431 distinct forms pass. A match can still have a different meaning in context. | [MIT](NOUN2VERB-LICENSE) |
| [Princeton WordNet 3.0](https://wordnet.princeton.edu/), Princeton University | 55,191 alphabetic noun lemmas with coarse semantic categories, 8,429 verb lemmas with counts of senses admitting only person-subject frames, and dictionary definitions that mention the same noun after an instrumental or locative expression. | [WordNet license](WORDNET-LICENSE) |

The derived combined corpus statistics are distributed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The dictionary and Python-derived data retain their source notices.

## What a phrase flag establishes

The general reference contains 1,772,448 alphabetic tokens and 482,993 distinct adjacent pairs. Words are case-folded. Punctuation, numbers, unknown-word markers and line or sentence boundaries in the source interrupt a sequence. Every unseen eligible pair receives a flag, including combinations with unfamiliar words. Separate evidence gives the counts of each component. An unseen pair can be ordinary wording or an established technical term.

The scanner marks an unseen pair as background evidence if it appears in the Python reference or the optional web lookup. It does the same if either word is missing from the general reference. A sample that lacks one of the words could never contain the pair. The inventory keeps all occurrences, and the editor reads every sentence.

The optional web lookup uses Peter Norvig’s list of 286,358 frequent two-word sequences from the Google Web 1T counts. Run `python3 scripts/web_pairs.py` from the skill directory to install the checksum-verified file in the local cache. Scans read this file offline and record its availability in the method. An absent entry carries no claim about frequency in the writer’s domain. [Norvig’s data and provenance](https://www.norvig.com/ngrams/)

The index stores observed three-word sequences when the first two words have at least 16 observed continuations. The scanner uses Witten–Bell interpolation to estimate how likely the third word is in context. It starts with the word’s observed relative frequency, then applies the same calculation for a one-word and a two-word context. Let `c` be the count for the target word after that context, `N` the total continuation count, `T` the number of distinct continuations, and `p` the probability from the shorter context. The estimate is `(c + T × p) / (N + T)`. The scanner flags a word at 12 bits of surprisal or more. We chose that threshold for editing. The paper used a separate corpus for each genre and reported aggregate perplexity with modified Kneser–Ney smoothing.

Among 17,119 adjacent alphabetic pairs in the held-out EWT r2.16 test split, 5,604 were unseen (32.7%). 1,147 of those included a word absent from the reference. The scanner found 1,637 qualifying trigrams. The test used the 2,077 supplied sentence texts and spaCy 3.8.7 with en_core_web_trf 3.8.0. The parser segmented them into 2,090 sentences. These figures measure flag volume on human writing. A labeled clarity study would be needed to measure the share that warrants revision.

## What a lexical flag establishes

A parsed verb can trigger a noun-origin flag in several ways. A source may list it as a candidate, or WordNet may list only the noun or use that noun to define a verb sense. Usage in EWT provides another check. It requires at least five noun uses and at least five times as many noun uses as verb uses. Three documented examples supplement the lexicons. Homonyms and inflection errors can change the result.

An active verb qualifies for an animacy check when at least two thirds of its WordNet senses have exclusively person-subject frames, or when it is one of the paper’s three examples. A subject qualifies through an inanimate WordNet noun sense, a possible inanimate pronoun or a code identifier. The evidence calls out mixed senses, as with “server.” A pronoun can refer to an animal, organizations can act through people, and WordNet frame counts represent dictionary senses rather than observed usage. Both the reader’s interpretation and the author’s intent still require judgment.
