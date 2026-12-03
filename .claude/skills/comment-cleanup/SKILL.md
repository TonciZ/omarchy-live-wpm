---
name: comment-cleanup
description: Sort the code comments in this repository into tautology, excuse, stale and decision record, then delete them, file issues or write ADRs. Use for /comment-cleanup, "delete comments", "clean up comments".
---

# Comment cleanup

Scope: the files or folder the user names, otherwise the whole repository.

1. Run `node scripts/comments.mjs list` to see every comment with its `file:line`. If there are many, do one folder at a time.
2. Sort each comment. Read the code around it first.
   - **Tautology**: repeats what the code already shows. Delete it.
   - **Stale**: refers to code or plans that are gone. Delete it.
   - **Excuse**: covers for a hacky implementation. Delete it and file an issue that says what to fix (`gh issue create`, or add it to `ISSUES.md` if there is no GitHub repository).
   - **Decision record**: an important choice the code cannot show. Move it into an ADR in `docs/adr`, one ADR per topic. Add to an existing ADR if it fits, and list new ones in `docs/adr/README.md`.
   - Keep text that a tool, script or test reads, such as a marker or a template placeholder.
3. Delete with `node scripts/comments.mjs delete <file:line> <file:line> ...`. Give all comments of one file in the same call, because line numbers change afterwards. Never delete by hand with a regex.
4. Run the tests and the linter of the project. An empty `catch` or an empty block may now fail the linter: fix the code, do not add a comment back.
5. Run `node scripts/comments.mjs`. It lowers the baseline in `.comment-baseline.json`. Never raise a number there by hand.
6. Report how many lines went away, the issues filed and the ADRs written.
