---
name: clarify-old
description: Read an English passage with the original six-feature rubric. The model identifies occurrences, judges each in context, and proposes a faithful rewrite.
---

# Clarity review

Apply [the review rubric](rubric.md) to the supplied passage. Use the audience the author gives you, or infer it from the passage. Return the feature inventory, the separate clarity judgments, and the complete proposed rewrite in the conversation. Edit the source only on request.

For shell use, run `~/.agents/skills/clarify-old/scripts/review [--audience "intended readers"] [file]`. It reads UTF-8 text from the file or standard input and sends it to the configured Codex CLI. Add `--prompt-only` to print the same review request for another model.

## Research basis

In comparisons with human writing, all nine models used more unusual word combinations and more inanimate subjects with verbs that usually describe living beings. Several other differences depended on model and genre. In conversation, most models also put related words farther apart, stacked more nouns, and omitted more relative markers. Newly coined verbs stood out in comparisons with translated paraphrases. Essay differences were generally smaller. Training a model to favor shorter answers shifted its choices even on constructions absent from training. This suggests one possible cause. The study measured linguistic features associated with effort. It did not measure how well people understood these passages. [Clark, Martin, and Mahowald, 2026, sections 3–4 and 7](https://arxiv.org/html/2610.29162v1)
