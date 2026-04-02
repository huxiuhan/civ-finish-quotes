# GitHub Release Prep

## Repository Metadata

### Suggested Description

Civilization-style completion quotes for Codex, Claude Code, and other agent runtimes.

### Suggested Topics

```text
ai, agent, skill, codex, claude-code, opencode, prompt-engineering, quotes, developer-tools
```

### Suggested Homepage

Leave empty for now, or set it to the repository URL until a dedicated project page exists.

## Suggested Release

### Tag

`v0.1.0`

### Title

`v0.1.0 - Initial public release`

### Release Notes

```md
## Civ Finish Quotes

Initial public release of `civ-finish-quotes`, a platform-neutral skill and toolkit for adding Civilization-style completion quotes to real finished work.

### Highlights

- installable skill with a bundled approved quote library
- local renderer and selector scripts
- English and Simplified Chinese READMEs
- showcase screenshots for Chinese and English outputs
- local 24-hour anti-repeat quote history
- repo-local history fallback for restricted environments
- tests for selection, rendering, and anti-repeat behavior

### Runtime model

This project is GitHub-first and runtime-neutral. It is designed to be adaptable across Codex, Claude Code, OpenCode, and similar agent environments that can run local commands and pass structured task metadata.

### Notes

- the runtime uses the checked-in approved quote library
- quote history is kept locally and is not committed
- the final completion quote must come from the renderer output
```

## Publish Checklist

- Confirm repository visibility and README rendering on GitHub
- Add the repository description and topics
- Create tag `v0.1.0`
- Paste the release notes above into the GitHub release form
- Verify screenshots render correctly in both README files
