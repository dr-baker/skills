---
name: coding-principles
description: Use whenever writing, refactoring, or reviewing code, tests, configs, CLI tools, or docs. Applies Daniel's coding principles on self-documenting types over comments, compiled subsystem configs over magic numbers, committed data, cache cleanup, decoupled lifecycles, and fast cross-boundary lints.
---

# Coding principles

Apply every relevant principle below when writing, refactoring, or reviewing code and repository tooling.

## Principles

1. **Write self-documenting code and avoid prose, including comments.** Follow this waterfall when establishing rules and invariants:
   1. Clear names, enums, structs, and access control so invalid states fail to compile.
   2. Fast lints or unit tests when the compiler cannot check across files or targets.
   3. Runtime assertions or startup guards when the rule depends on live inputs or OS state.
   4. Comments or Markdown only when none of the above can express the rule, or when encoding it in types or checks would noticeably slow down builds or compile times.

2. **No magic numbers, just magic configs.** Put every tunable threshold, timeout, preset, and catalog into one central config file per subsystem rather than scattering constants across implementation files or markdown:
   1. Author configs as clean data files so humans, agents, settings UIs, CLI flags, and eval sweeps can read and edit one source of truth. Organize so devs can make easy tweaks (see pt 3).
   2. Validate and compile every config file into statically typed, bundle-free code at build time so failures happen at compilation and ship with zero runtime file-lookup failure modes. If the language cannot statically type and embed config files natively, build a solution! rather than falling back to untyped runtime file reads.
   3. Support an explicit flag in debug builds, CLI tools, and evals so knobs can be tuned live without recompiling, while release builds use the compiled defaults directly.
   4. Keep state machines and conditional logic in code.

3. **Only keep expensive data.** Commit a data file only when used frequently or regenerating it takes human effort or more than a couple minutes.

4. **Clear temporary files and stale caches once their job is done.** Use scratch files, debug dumps, and local caches wherever they make the work easier, preferring gitignored paths when practical. Delete outputs you created once they are no longer needed, even if Git ignores them. Preserve files still in use, unique work, and evidence needed for review or reproduction. Give persistent caches a practical way to remove stale entries, such as an age cap, count cap, or prune command.

5. **Separate core logic from app shells and make heavy lifecycles explicit.** Design modules and types so commands, tests, and teardowns cannot trigger unwanted startup work by accident:
   1. Keep domain logic and CLI commands in plain modules outside the GUI target so tests and CLI tools run without entering app startup, user settings, or OS permission flows.
   2. Keep imports and `init` free of I/O, network calls, settings writes, and hardware allocation. Start heavy resources such as GUI, audio, or GPU only in an explicit `start` or `load` step.
   3. Put `unload` and `close` on the loaded resource handle or `.loaded` state rather than a global cache or stateless manager, so cleaning up an unused resource does nothing by construction.

6. **Check cross-boundary rules with fast lints.** When a change relies on agreement across files, modules, tools, or external specifications, first use types or generated code to establish that agreement. For rules the compiler cannot check, add a repository lint when local files contain enough information to decide whether the rule holds:
   1. Check a concrete rule, such as matching schema versions, required package contents, or keeping network and environment access inside one module. Parse code when text scans cannot separate allowed calls from violations.
   2. Use hashes or version IDs to detect edits to external specifications, formal models, or benchmark inputs. A match establishes identity only, so validate behavior and measured results with the relevant tests or benchmark runs.
   3. Keep routine lints deterministic and offline, aiming for under a second. Each failure should name the violated rule and affected file.

## Review bar

Before finishing, review every file changed for the task and account for every output the task created, including ignored files. Preserve unrelated work.

- Apply Principles 1 through 6 to the diff. Replace avoidable prose with types or checks, and move scattered tunables into the subsystem config.
- Check that each newly tracked data file meets Principle 3, resolves its internal paths, and replaces machine-local paths with portable references.
- Delete temporary outputs that have served their purpose. Note why any retained outputs are still needed, and verify the cleanup path for any new persistent cache.
- Verify that new logic stays outside GUI and hardware targets unless it needs them, `init` performs no hidden I/O or hardware setup, and teardown acts only on an already-loaded handle.
- Run the relevant repository checks. For each new lint, verify that a concrete violation fails and valid input passes.
