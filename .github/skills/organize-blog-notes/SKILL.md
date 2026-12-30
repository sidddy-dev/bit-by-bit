---
name: organize-blog-notes
description: Place a user-specified technical blog or interview-preparation note in the most appropriate public folder. Use when the user supplies a file to organize.
---

# Organize blog notes

Place the single file supplied by the user where readers would expect to find it. Keep the public notebook easy to browse and useful for technical interview preparation.

## Boundaries

- Never open, search, list the contents of, move, modify, or otherwise access `content/_Acquia/`. Exclude it explicitly from recursive searches, inventories, link checks, and any other operation. Do not copy or publish its contents.
- The user supplies one file path as the parameter. If no path is supplied, ask for it. If multiple files are supplied, ask the user to select one.
- Organize only the supplied public Markdown file. You may create public folders or subfolders for its destination, but do not move, edit, create, or delete other files, including related assets and other notes. You may inspect relevant public folders and notes to choose a destination and identify broken references.
- Do not assume untracked or modified files are disposable; preserve the user's work. Do not commit or push unless asked.
- Never move company-reference material into the public tree. If it is unclear whether material is intended for publication, ask before proceeding.

## Choose a home

1. Verify the supplied path is a public Markdown file and is not inside `content/_Acquia/`, including through a symbolic link. If it is outside the public content tree or its intended visibility is unclear, ask before proceeding. Inspect the note's title and content, then inspect the relevant public folders and nearby notes. For recursive exploration, explicitly prune `content/_Acquia/` rather than searching the whole content tree.
2. Classify by the primary concept a reader would look for, not by a technology mentioned incidentally. At each level, consider whether an existing folder is specific enough to group related future notes; a broad topic folder is not automatically the best final destination.
3. Create a new top-level topic folder or subfolder under `content/` when it establishes a clear, reusable home for related current or reasonably anticipated notes, even if it initially contains only the supplied file. Prefer an existing folder when it captures the same specific subject. Avoid speculative or overly narrow categories, unnecessary nesting, duplicate taxonomies, and folders named only for an interview company.
4. For cross-cutting posts, choose one canonical home. Suggest links from related public notes when useful, rather than duplicating content. Explain reasonable alternatives when the boundary is ambiguous.
5. For interview preparation, keep fundamentals, architecture, trade-offs, troubleshooting, and practical examples discoverable under their actual subjects. Do not create a separate interview-only copy.

### Starting points

Use the current public tree as the source of truth; these are guidelines, not an exhaustive taxonomy:

- `content/AI/`: AI concepts, models, and AI-specific tools.
- `content/AWS/`: AWS services and AWS-specific practices.
- `content/DevOps/`: delivery workflows, Git, containers, and infrastructure as code.
- `content/Kubernetes/`: Kubernetes concepts, operations, networking, scaling, and troubleshooting.
- `content/Linux/`: Linux internals and system behavior.
- `content/Networking/`: general networking concepts and protocols.
- `content/Observability/`: monitoring, logging, metrics, and reliability practices.
- `content/Security/`: general security concepts and security tooling.
- `content/Software Engineering/`: broader software engineering, architecture, practices, and system design.
- Other existing language or technology folders: notes primarily about that technology.

For example, a general DNS explanation belongs under Networking; Kubernetes service discovery belongs under Kubernetes networking; an AWS-specific networking service belongs under AWS networking. A system-design discussion that uses Kubernetes merely as an example belongs under Software Engineering, not automatically under Kubernetes. An LLM gateway design can belong under `content/AI/LLM Infrastructure/`, a reusable home for related future posts, rather than directly under the broad AI folder.

## Place the supplied file

- Choose a destination and move the supplied file there. Leave it in place only if its current folder is specific enough for the subject and related future notes. If multiple destinations are equally reasonable, ask the user to choose before moving it.
- Suggest a concise, descriptive `.md` filename that reflects the note's subject and follows nearby naming conventions. Keep the existing filename when moving the file; do not rename it unless the user explicitly asks. If the note is empty or its subject is unclear, ask for enough detail before suggesting a name.
- Respect the site's conventions: Markdown lives under `content/`; folder names appear in the sidebar; numeric filename prefixes control order and are hidden from display; names starting with `_` or `.` are not published. Keep existing titles and front matter unless a change is requested or necessary.
- Before a move, check the exact source and destination and public references to the note. Moving a file changes its generated URL hash, can break external bookmarks, and can affect its displayed date because the build derives fallback dates from Git history. Do not promise redirects that the site does not provide.
- Preserve the note and do not overwrite an existing destination. Adjust relative Markdown links and image paths inside the supplied file when necessary; leave the referenced files where they are. Do not modify incoming links in other notes: report them to the user instead.
- Validate the changed path, its relative links, and its compatibility with the site's build and routing rules using read-only checks. Do not run a build that writes other files. Report the resulting path, suggested filename, a short reason, any affected incoming links or bookmarks, and checks that could not be completed. Note that applying a suggested rename later will also change the generated URL.
