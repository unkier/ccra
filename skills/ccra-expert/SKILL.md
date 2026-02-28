---
name: ccra-expert
description: Interactively create a CCRA YAML config for read-only expert agents
disable-model-invocation: true
user-invocable: true
argument-hint: "[output-path]"
---

# /ccra-expert

Interactively generate a CCRA YAML config that exposes one read-only expert agent for the current project.

## Expert preset

These are the fixed defaults for read-only expert agents. Apply them to every generated config without asking:

```yaml
use_subscription: true
setting_sources: ["user", "project", "local"]
allowed_tools:
  - Read
  - Bash
  - Glob
  - Grep
```

The system prompt must always include: `You must NEVER modify any files. Only read, search, and explain code.`

This preset is the differentiator from a future `/ccra-engineer` variant, which would use a wider tool set and an editing-oriented system prompt.

## Interaction procedure

Follow these steps in order. Do not skip ahead or batch multiple steps.

### Step 1: Output path

If `$ARGUMENTS` is non-empty, use it as the output file path. Otherwise, ask the user where to write the config file (suggest a default like `<project-name>-expert.yml` in the current directory).

### Step 2: Gather agent info

The agent is for the project in the **current working directory**. Collect the following interactively:

1. **Agent name** — derive a default from the project directory name by lowercasing, replacing hyphens/dots with underscores, and appending `_expert` (e.g., directory `my-project` becomes `my_project_expert`). Present the default and let the user confirm or change it. Validate against `^[a-z][a-z0-9_]*$` before proceeding; if invalid, explain the constraint and re-ask.

2. **`cwd`** — use the absolute path of the current working directory. State it and let the user confirm.

3. **Domain description** — scan the project for context clues:
   - Read `README.md` or `README` (first ~80 lines)
   - Check `pyproject.toml`, `package.json`, `Cargo.toml`, `Makefile`, `go.mod`, or similar build files
   - Propose a one-sentence description of what the project is (used for the agent `description` field)
   - Let the user confirm or edit

4. **Topics** — based on the files you scanned and a quick look at the source tree structure (`ls` top-level dirs, scan for key patterns), propose a bulleted list of topics this expert can answer about (e.g., "Build system", "API routes", "Database schema"). Present the list and let the user confirm, add, remove, or reorder items. These become the bullet points in the system prompt.

### Step 3: Generate YAML

Produce the config file using the YAML template below. Fill in all `{placeholders}` with the collected values.

### Step 4: Write and confirm

Write the YAML file to the output path from Step 1. Then show the user:
- The full path of the written file
- The `mcpServers` JSON snippet they can add to `.claude/settings.json` for integration
- How to validate: `python -c "from ccra.config import load_config; load_config('<path>')"`
- How to run: `uv run ccra <path>`

## YAML template

```yaml
# {title} — CCRA Config
#
# Exposes a read-only expert agent as an MCP tool:
#   - {agent_name}: {short_description}
#
# Usage:
#   uv run ccra {output_path}
#
# Claude Code integration — add to .claude/settings.json:
#   {{
#     "mcpServers": {{
#       "{server_name}": {{
#         "command": "uv",
#         "args": ["run", "--project", "/home/user/devel/ccra",
#                  "ccra", "{absolute_output_path}"]
#       }}
#     }}
#   }}

agents:

  {agent_name}:
    description: >-
      {description}
    cwd: {cwd}
    use_subscription: true
    setting_sources: ["user", "project", "local"]
    allowed_tools:
      - Read
      - Bash
      - Glob
      - Grep
    system_prompt: |
      You are a read-only {domain} domain expert. You have access to the full
      {project_name} source tree and can answer questions about:

{topics_block}

      You must NEVER modify any files. Only read, search, and explain code.
      When answering, cite file paths and line numbers so the caller can
      cross-reference the source.
```

Where:
- `{title}` — human-readable project title (e.g., "My Project Expert Agent")
- `{agent_name}` — validated snake_case name
- `{short_description}` — brief agent summary for the comment header
- `{server_name}` — config filename without extension, hyphens ok (e.g., `my-project-expert`)
- `{output_path}` — relative path as given by user
- `{absolute_output_path}` — resolved absolute path
- `{description}` — full description for the YAML `description` field
- `{cwd}` — absolute path to project directory
- `{domain}` — short domain label (e.g., "OpenWrt", "React app")
- `{project_name}` — human-readable project name
- `{topics_block}` — bulleted topic list, each line indented 8 spaces and prefixed with `- ` (matching the system_prompt block scalar indentation)

## Validation rules

- Agent name must match `^[a-z][a-z0-9_]*$`
- `cwd` must be an existing directory
- `description` and `system_prompt` must be non-empty
- Output path should end in `.yml` or `.yaml`
- The generated YAML must parse and validate against `ccra.config.CCRAConfig`
