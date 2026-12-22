---
title: Virtual Memory
date: 2026-11-10
---

Virtual memory is a technique operating systems use to give each program the illusion of having its own large, continuous block of memory, regardless of how much physical RAM the computer actually has.

```
Think of a hotel. Each guest is told "you have Room 1, Room 2, Room 3...", so every guest thinks they own a private set of rooms starting from Room 1. In reality, the hotel puts guests in different real rooms, and the front desk keeps a list that says "Guest A's Room 1 is actually Room 304."

Guest = a program
Room numbers the guest sees = virtual addresses
Real rooms = physical RAM
Front desk list = the page table the OS keeps
```