---
name: skill-mirror
description: Mirrors user-level (global) Claude Code skills into the current project's `.claude/skills/` directory via symlink, so the user can visually confirm in their project tree which global skills are active. Use whenever creating a new global skill, modifying an existing global skill, opening a project for the first time, or when the user asks to "sync skills", "mirror skills", "install skills locally" or expresses uncertainty about whether a global skill is active in the current project.
---

# Skill Mirror

Mirrors **global** Claude Code skills (those in `~/.claude/skills/`) into the **current project**'s `.claude/skills/` directory using **symlinks** — so the user can `ls` their project tree and visually confirm which global skills are active, with **zero risk of drift** between the global file and the project copy.

## Source of truth

- **Canonical location:** `~/.claude/skills/<skill-name>/` — this is where every global skill lives.
- **Project mirror:** `<project>/.claude/skills/<skill-name>` — a **symlink** pointing back to the canonical path.

Because the project entry is a symlink, editing the file from either side modifies the same underlying file. No copies, no sync command, no drift.

## When to mirror

Trigger this skill in any of these situations:

1. **A new global skill was just created** (`~/.claude/skills/<new-skill>/SKILL.md` exists). Mirror it to the current project immediately.
2. **The user explicitly asks** to "sync skills", "mirror skills to this project", "install skills locally", or asks "is skill X active here?".
3. **First time touching `.claude/` in a project** that has no skills mirrored yet — offer to mirror the relevant global skills.
4. **A global skill was edited or renamed** — re-verify the symlink still resolves.

## How to mirror — step-by-step

### Step 1: Detect the project root

Use the current working directory. The project root is the directory you're working in (where `agent.py`, `package.json`, `pyproject.toml`, `.git`, or similar markers exist). If the working dir is a subfolder, walk up until you find one of those markers.

### Step 2: Ensure the project's skills directory exists

```bash
mkdir -p "<project-root>/.claude/skills"
```

### Step 3: Create the symlink

```bash
ln -sfn "$HOME/.claude/skills/<skill-name>" "<project-root>/.claude/skills/<skill-name>"
```

- `-s` — symbolic link
- `-f` — overwrite if a stale symlink exists
- `-n` — when the target is a directory symlink, replace it instead of following into it

**Always quote paths** — project folders frequently contain spaces.

### Step 4: Verify

```bash
ls -la "<project-root>/.claude/skills/"
```

Expected output:
```
lrwxr-xr-x   1 user  staff   46 May 22 18:30 <skill-name> -> /Users/<user>/.claude/skills/<skill-name>
```

The `l` at the start of the permissions and the `->` arrow confirm the symlink is in place.

### Step 5: Tell the user what was mirrored

Mention the absolute path of the symlink and what it points to so the user knows it's present. Example:
> "Mirroreé `default-llm-model` en `<project>/.claude/skills/` (symlink → `~/.claude/skills/default-llm-model`). Si ejecutas `ls -la .claude/skills/` lo ves activo."

## Mirroring multiple skills at once

When the user says "mirror todas mis skills globales aquí" or similar, iterate:

```bash
for skill in ~/.claude/skills/*/; do
  name=$(basename "$skill")
  ln -sfn "$HOME/.claude/skills/$name" "<project-root>/.claude/skills/$name"
done
```

Then `ls -la` the project skills directory and report the full list.

## Edge cases

- **A real folder (not symlink) already exists at the destination:** Do NOT silently overwrite — that could be a project-specific skill the user wrote. Ask the user whether to replace it.
- **The global skill doesn't exist:** Don't create a dangling symlink. Tell the user to create the global skill first.
- **The project has no `.claude/` directory:** Create it (`mkdir -p .claude/skills`).
- **Windows path style requested:** This skill assumes macOS/Linux symlinks. On Windows, suggest the user use a junction (`mklink /J`) or copies instead.
- **Project is under git:** Symlinks are committed as link references, not as full content. Mention to the user that anyone else cloning the repo on a machine without the global skill will have a dangling link — for shared projects, consider an actual project-level skill or document the requirement in the README.

## Relationship with project-specific skills

This skill only mirrors **global** skills (from `~/.claude/skills/`). It does **not** touch project-native skills that live only in `<project>/.claude/skills/` and have no global counterpart. Those are independent and stay as-is.

## How to apply

- Apply automatically right after a global skill is created or modified. Don't wait to be asked.
- When the user explicitly asks "¿está activa la skill X aquí?", check `<project>/.claude/skills/X` — if missing, mirror it.
- Always tell the user what you mirrored — they want visual certainty, so make the change visible.
