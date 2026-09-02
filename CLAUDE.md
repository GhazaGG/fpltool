## Github
- Create a new branch for every new feature / fixing you will do, and do a commit in every "done" you finish, not just 1 commit in a branch.
- Push and pull frequently.

## Core Rule: Maintain Development History

Use the `.development-history` directory as the persistent project memory for completed work, decisions, findings, and verification results.

Before starting a task, review relevant development history. After completing the task, create a new report.

### Before Starting Work

Before making changes:

1. Check whether `.development-history` exists.
2. Review its contents for reports related to the current task.
3. Use relevant reports to understand:
   - previous changes;
   - technical decisions;
   - known issues;
   - failed approaches;
   - verification results;
   - unresolved follow-up work.
4. Confirm important historical information against the current project state before relying on it.

Do not read unrelated reports unnecessarily. Prioritize filenames, titles, keywords, affected files, and recent relevant entries.

Development history is supporting context, not proof of the current system state. The project may have changed since a report was created.

### After Completing Work

Create a development report inside:

`.development-history/`

Create the directory if it does not exist.

### File Naming

Use:

`YYYY-MM-DD-HH-mm-title.md`

Rules:
- Writing in english fully
- Use the project’s local time when available.
- Use a short and descriptive title.
- Use lowercase kebab-case.
- Do not use vague titles such as `update`, `changes`, or `work`.
- Do not overwrite an existing report.
- Add a unique suffix if a filename already exists.

### Required Report Content

Each report must include:

- Task summary
- Relevant previous context
- Changes made
- Files affected
- Technical decisions
- Verification performed
- Final result
- Known limitations
- Unresolved issues or follow-up work

### General Rules

- Record only work that was actually performed.
- Keep reports concise, factual, and specific.
- Do not claim success without verification.
- Do not include secrets, credentials, tokens, or sensitive data.
- If no files were changed, record meaningful investigation, findings, or decisions when relevant.
- Reference related history reports when they materially influenced the work.
- Never treat an old report as confirmation of the current state.
- Verify the current project state before acting on historical information.
- Preserve existing history files unless the task explicitly requires correcting them.

### Required Workflow

**Review Relevant History → Inspect Current State → Implement → Verify → Create Report → Final Response**

A task is not considered complete until the relevant history has been reviewed and the new development report has been created successfully.
