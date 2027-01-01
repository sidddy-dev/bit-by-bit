---
title: "Exam day"
date: 2027-01-01
tags: cka, exam, checklist
---

You can lose the CKA before the first question: an ID with another spelling of your name, a company laptop that blocks the secure browser, a second monitor. This page is for avoiding that.

The details were checked on 1 January 2027. Rules change, so read the [official instructions](https://docs.linuxfoundation.org/tc-docs/certification/tips-cka-and-ckad) again when you book and in the week of the exam.

## Two weeks before

- Run the [system check](https://syscheck.bridge.psiexams.com/) on the computer and network you will use.
- Prefer a **personal** computer. Work laptops often have security software that blocks the exam browser. A virtual machine is not allowed.
- Compare your ID with the name in your exam profile. They must match exactly. The ID must be original, valid and issued by a government, with a photo and, in most cases, a signature.
- Use your two killer.sh sessions. Each lasts 36 hours from the moment you activate it. They are meant to be difficult, so study the solutions more than the score.
- Check which Kubernetes version the exam uses, and look at the documentation for that version.

## The day before

- Clear the desk completely, and the floor under it. No paper, pens, phones, books or extra screens.
- One active monitor only. 15 inches or more with 1080p is recommended.
- The room must be private, quiet and well lit, with the door closed and no papers on the walls.
- The webcam must be movable, because you will show the room.
- Keep the charger connected, and use a cable for the network if you can.

Do not learn anything new. Read the [cheat sheet](06-Cheat-Sheet.md) once and sleep.

## Starting

Begin the check-in early. You download the PSI Secure Browser when you launch the exam, then show your ID and the room. You need a computer on which you may install software and close other programs.

## The exam environment

| Thing | Remember |
|---|---|
| Your start | A remote Linux desktop with a terminal and Firefox |
| Each task | Gives an `ssh` command. Work there, then `exit` |
| Root | `sudo -i` on the host |
| Ready on the hosts | `kubectl`, the alias `k` with completion, `yq`, `curl`, `wget` and `man` |
| Copy and paste in the terminal | `Ctrl+Shift+C` and `Ctrl+Shift+V` |
| Copy and paste elsewhere | `Ctrl+C` and `Ctrl+V` |
| Instead of `Ctrl+W` | `Ctrl+Alt+W`, because `Ctrl+W` can close the browser tab |
| `Insert` key | Not allowed; in `vi` press `i` |
| The base machine | Never reboot it |

Copy names from the task instead of typing them. One wrong letter in a namespace costs the whole task.

## Time

Two hours, 15 to 20 tasks, 66% to pass.

1. **First pass, about 80 minutes.** Do every task you know. Flag anything that is unclear after two minutes, or unfinished after eight.
2. **Second pass, about 30 minutes.** Return to the flagged tasks, those with the most points first.
3. **Last 10 minutes.** Check names, namespaces and files. Start nothing new.

Partial work can earn points, so leave a half-finished task in a working state. You can fail a third of the exam and still pass: let a bad task go.

## Reading a task

Underline these in your mind before typing:

- which host and which namespace,
- exact names and file paths,
- "only", "without changing", "do not delete", "must survive a restart",
- whether it asks for an object, a file, or both.

## If something goes wrong

- **The desktop is slow or freezes:** tell the proctor in the chat. They cannot help with content, but can help with the platform.
- **You broke a cluster:** each task has its own host in most cases, so go on with the others.
- **Your mind is blank:** `kubectl get`, `kubectl describe`, `kubectl explain`. Those three restart most thoughts.

## Afterwards

The result comes by email within 24 hours. The certificate is valid for two years. The purchase includes one free retake, so a first failure is not the end. If you need it, write down what you remember about your weak **topics** on the same day.

Do not share the tasks. The agreement you accept forbids it, and a certificate can be withdrawn.

Back to [the course page](../00-Start-Here.md).

## Further reading

- [Candidate handbook](https://docs.linuxfoundation.org/tc-docs/certification/lf-handbook2)
- [Frequently asked questions](https://docs.linuxfoundation.org/tc-docs/certification/faq-cka-ckad-cks)
- [Resources allowed during the exam](https://docs.linuxfoundation.org/tc-docs/certification/certification-resources-allowed)
