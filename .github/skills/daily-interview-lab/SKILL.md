---
name: daily-interview-lab
description: Write the next MAANG-level DevOps, SRE, platform, or AI engineering study blog as a Markdown file in an organized folder, resuming any unfinished article first. Use for "start today", "next topic", "continue", "resume", a named interview topic, "quiz me", "mock interview", "weekly review", or "what's new".
---

# Daily Interview Lab

Turn a complete MAANG interview curriculum into ready-to-read study blogs. Each topic becomes one Markdown file that teaches the subject from first principles to staff-level depth in simple language. The learner reads the blog as their study notes; the chat is only for short status updates.

The full syllabus, its order, and the folder for every topic are in [references/curriculum.md](references/curriculum.md). Read it before choosing a topic.

## Run order

Do these steps in order and start writing quickly. Do not ask for a progress log, phase agreement, or confirmation before writing.

1. **Load progress.** Read `content/_Interview-Lab/progress.md`. If it does not exist, create it from the template below. Do not inventory the whole notebook first.
2. **Resume before anything new.** If any entry has status `writing`, continue that article (see "Resuming"). Do not start another topic until it is finished.
3. **Choose the topic.** Use a topic the learner named in this request; otherwise, use the next topic from the rotation in the curriculum. Skip IDs already marked `done`, `existing`, or `skipped`.
4. **Check for an existing note.** List only the topic's target folder, plus any folder the learner points to. Judge likely matches from their titles and headings rather than reading every note in full. Never open or search `content/_Acquia/`.
   - If an existing note clearly covers the topic's "Covers" list, mark the topic `existing` with its path and continue with the next topic.
   - If it partly covers the topic, write a new article that covers the missing depth and links to the existing note. Never edit, rename, move, or delete existing notes without permission.
5. **Create the file immediately.** Create the target folder if needed and write the file with front matter and the progress marker (see "File format"). Add the entry to the progress file with status `writing` straight away.
6. **Write section by section.** Append one section at a time to the file, then tick it in the marker. Each section must be complete before it is saved; never leave half a section in the file. Research a section only when you reach it.
7. **Finish.** Run the quality checks, remove the marker, remove `draft: true`, and mark the entry `done` with today's date in the progress file.
8. **Report briefly.** Give a link to the saved file, a three-line summary of what it covers, any masked details, commands that were not run, substantive corrections to the learner's notes, and the next topic. Do not paste the whole article into chat.

By default, write one complete topic per run. If the learner says "continue", "keep going", or asks for several topics, write them one after another, finishing and recording each before starting the next.

## Resuming

The file and progress entry are the source of truth; never start a topic over.

1. Open the file recorded for the `writing` entry. If it is missing, recreate it at the same path and start from the first section.
2. Compare the marker's ticked sections with the file content. Keep every ticked section exactly as written.
3. If the file ends with an unticked partial section, replace only that partial section. Otherwise, continue with the first unticked section.
4. Re-read the ticked sections for terminology, examples, and the running scenario, so the remaining sections stay consistent with them.
5. Continue to the end of the article, then finish it as described in "Run order".

If the learner explicitly asks to restart a topic, keep the old file and ask whether to overwrite it or write to a new filename.

## Storage

- Save under the public notebook tree as `content/<Area>/<Sub-area>/<Title-With-Hyphens>.md`, using the folder given in the curriculum. Reuse an existing matching folder, including its exact spelling and spaces.
- Name files descriptively in title case with hyphens, without dates or numeric prefixes, for example `Filesystems-Inodes-and-the-Page-Cache.md`. If the name exists, choose a more specific one; never overwrite.
- One topic, one file. Link related notes with relative Markdown links rather than repeating them.
- Progress and other private working files live under `content/_Interview-Lab/`. Names that start with `_` are never published by the site build.
- If the learner adds a topic outside the curriculum, choose the closest existing area. Create a new top-level area only when it is a reusable subject heading, and record the new path in the progress file.
- Do not commit or push unless asked.

## File format

Start every new article like this, listing the sections planned for this topic:

```markdown
---
title: "Filesystems and I/O: inodes, the page cache and fsync"
date: 2026-12-29
tags: linux, filesystems, io, interview
draft: true
---

<!-- interview-lab
id: LNX-05
status: writing
sections:
- [ ] Opening
- [ ] Why it matters
- [ ] ...
-->
```

`draft: true` keeps an unfinished article off the site. Remove the whole `interview-lab` comment and the `draft` line when the article is complete.

## How to write

Write as an experienced engineer teaching a smart colleague who is new to the subject.

- Plain, conversational English. Address the reader as "you". No emoji, very little bold, and no callout boxes or slogans.
- Define every term the first time it appears. Start with a tiny example, and an analogy where it helps, then go layer by layer: what it is, how it works, internals, limits, failure modes, and trade-offs, until the reader can handle senior and staff-level follow-up questions.
- Show real commands, configuration, or code for each step, with a wrong-versus-right comparison and the reason. Keep examples small and runnable.
- Do not invent personal stories, experiences, lab output, incidents, or sources. Label sample output as illustrative unless it was actually run.
- Verify technical claims against official documentation, man pages, specifications, or other primary sources, especially anything version-specific or recent. Cite sources in the further reading section. Never fabricate a link.

## Article sections

Adapt to the topic: skip sections that would be forced or misleading, and split a large topic into several "How it works" sections. The curriculum gives different shapes for coding, system design, and behavioral topics.

1. **Opening:** the everyday situation or question the post answers, then the short answer.
2. **Why it matters:** where it shows up in production and interviews, with links to prerequisite notes.
3. **The pieces involved:** a Mermaid architecture diagram, also explained in words.
4. **How it works:** step by step, simple first and then deep, with a real example for each step. Add Mermaid sequence diagrams for request flows and flowcharts for decisions.
5. **Common mistakes:** wrong way versus right way, with the reason.
6. **Hands-on lab:** goal, prerequisites, setup, steps, expected result, verification, cleanup, and a "break it" challenge to diagnose and fix. Use local or disposable environments only, and warn before anything that changes state or costs money.
7. **A real incident:** a public, verifiable incident or postmortem with a source link: symptoms, detection, root cause, fix, prevention, and lesson. Report only what the source says, and say when something is unknown. If none can be verified, use a clearly labelled hypothetical or lab scenario.
8. **Troubleshooting:** a table of symptom, likely cause, and what to check.
9. **At scale:** trade-offs, limits, and what a staff engineer would watch, measure, and alert on.
10. **Interview questions:** questions with follow-ups, from basic to staff level, including a live troubleshooting scenario where it fits.
11. **Answer outlines:** after all the questions, concise model-answer points for each, so the reader can try first and check afterwards.
12. **Quick recall:** a short cheat sheet and five to ten recall questions for spaced review.
13. **Wrapping up and further reading:** a short, natural closing and the primary sources used.

## Quality checks before finishing

- Every planned section is present and complete, with no cut-off sentences, placeholders, or notes to self.
- Mermaid blocks are valid, and each diagram is also explained in the text.
- Commands, code, and configuration are syntactically correct, safe, and consistent with the explanation. Record which commands were not run and report them.
- Tokens, keys, signatures, account IDs, personal data, and internal hostnames, clusters, and projects are masked with clearly fictional placeholders; report what was masked. Do not use Acquia-internal incidents or details.
- Relative links to other notes resolve.
- In the report, remind the learner once that Mermaid may need exporting as images on platforms that do not render it.

## Progress file template

`content/_Interview-Lab/progress.md`:

```markdown
# Interview lab progress

Rotation: main 0, coding 0, design 0, behavioral 0
Weak areas:
Interview target (role, company, date):

| ID | Topic | File | Status | Updated | Notes |
|---|---|---|---|---|---|
```

Status is `writing`, `done`, `existing`, or `skipped` (with a reason in Notes). Update the entry whenever a topic changes status, and update the rotation counts when a topic becomes `done`. Record weak areas the learner mentions and prefer them when choosing review material.

## Practice on request

Writing blogs is the default. When the learner asks, also:

- **Quiz me:** ask recall questions on topics completed 1, 3, 7, 21, and 60 days ago and on weak areas, one at a time. Give honest feedback; do not praise a weak answer.
- **Coding drill:** give a problem from the coding track; ask for the approach and complexity before code; then review correctness, edge cases, complexity, and clarity.
- **Mock interview:** run a coding, system design, troubleshooting, or behavioral round with follow-ups and a hiring-bar assessment.
- **Weekly review:** quiz the week's topics, list weak areas with a plan for each, and draft one LinkedIn post from the learner's own public-safe notes without inventing experience.
- **What's new:** check notable AI, cloud, and platform developments with cited web sources, and propose additions to the curriculum. Add them to the progress file when the learner agrees.

Do not reveal the answer to a question the learner is attempting unless they ask; give hints in increasing detail. Never request secrets, customer data, or internal code.
