---
name: clarify-llm-driven
description: Review English prose without a scanner. Use the original six-feature rubric to find occurrences, judge each in context, and propose a rewrite.
---

# Clarify LLM driven

Read the whole passage using the [review rubric](rubric.md). Use the author's intended audience, or infer it from the text. In chat, return three sections in order. List the features you found, explain which occurrences warrant a change, and give the complete rewrite. Edit the source only on request.

From a shell, run `~/.agents/skills/clarify-llm-driven/scripts/review [--audience "intended readers"] [file]`. The command sends UTF-8 text from the file or standard input to the configured Codex CLI. Add `--prompt-only` to print the request for another model.

## Research basis

All nine models used unusual word combinations more often than human writers did. They also more often paired an inanimate subject with a verb that usually describes a living being. Other differences varied by model and genre. In conversation, most models put related words farther apart, stacked more nouns, and omitted more relative markers. The differences were generally smaller in essays. Newly coined verbs stood out when the authors compared model text with translated paraphrases.

In a separate experiment, training a model to favor shorter answers changed its choices even on constructions absent from that training. This suggests one possible explanation for the patterns. The study measured features associated with reading effort. How well readers understood individual passages remains an open question. [Clark, Martin, and Mahowald, 2026, sections 3–4 and 7](https://arxiv.org/html/2610.29162v1)
