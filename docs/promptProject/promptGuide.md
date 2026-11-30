# How to build a prompt from my rough one

*Written to Claude. Based on Anthropic's prompting guide (platform.claude.com, "Prompting best practices") and on
what has worked with my Claude Code sessions.*

## What makes a prompt work

- **Clear and direct.** Picture someone smart who has never seen my request. If they'd have to guess what I want,
  Claude will guess too. Say exactly what should happen, what it should look like and where it shows.
- **Say why when it matters.** One line of reason lets the AI handle cases I didn't list ("so I can see when I last
  ate", "because I only weigh on Fridays").
- **Use real examples with real numbers.** "Finished at 12:10, gap 3 h, next meal at 15:10" pins a rule down better
  than a paragraph does. Use my numbers when I gave them. When I didn't, an example can show the rule, but it
  must not set a value I never chose.
- **Structure it when there's more than one thing.** A title line, then numbered items with short bullets. Put
  steps in a numbered list when their order matters. Only use XML tags like `<log>` or `<file>` around long
  material I paste in, so it doesn't get mixed up with the instructions.
- **Say what to do, not only what not to do.** "Keep the old entries as they are" works better than "don't break
  anything".

## The shape of a prompt for Claude Code

1. **A title line** naming the app and the kind of thing: `Changes for Ambrosia.`, `Bug in Talon.`, `Question
   about the release script.`
2. **Numbered items**, each with a short heading and bullets:
   - what I want, in my words
   - a worked example with real numbers or times if it's a rule or a calculation
   - the edge cases I mentioned (doing it twice, past days, the PC view, the phone being off)
   - where it shows: the phone, the PC view or both, which tab or card
3. **Check-first steps**, for things Claude Code should look up in the code and report before building:
   "Check how the plan stores meal timing. If it doesn't have a gap between meals, tell me and ask how to add it
   before building anything."
4. **Approval gates**, only where I want to decide something myself: "Before writing code, tell me how X would work
   and ask me before choosing an approach."
5. **What done means**, only when it isn't obvious: "it has to arrive with the app closed", "the PC view shows it
   too".

A bug prompt is different: what I did, what happened, what I expected instead, where (phone or PC view, and the
version from ⋮ → Problems if I gave it), and how often. If I want the cause explained before anything is changed,
say so.

A question or a look-into prompt says "don't change anything yet" when that's what I want, and what kind of answer
I want back (a short explanation, the options with a recommendation, a yes or no).

## Prompts for my gym project

That project writes my Talon training plans and my Ambrosia targets files, and it has its own briefs for both
formats. A prompt to it says which one I want (a new plan, a change to the current plan, new targets, a question
about my training or diet), gives the facts I mentioned (days, injuries, goals, numbers, dates), and asks for the
whole file in the brief's format when I want something to import. It asks questions first if something important
is missing.

## Prompts for a normal chat

Say what I want, give the context it needs (what it's for, what I already know, what I tried) and the shape of the
answer. School work: say the course or topic, what the assignment asks, and how long the answer should be.

## Leave out

- Things Claude Code already does on its own (listed in myProjects.md), unless I want something different this
  time.
- How to build it, unless I said how. Claude Code reads the code and picks the way.
- File names, functions or decision IDs I didn't give, unless they're in myProjects.md and clearly the right ones.
- General quality talk ("write clean code", "follow best practices", "be thorough"). It adds nothing.
- Features, settings or numbers I didn't ask for, even good ideas. Mention an idea under the code block instead,
  as a question to me.
- Politeness filler and saying the same thing twice.

## Words

Use the names the apps use (myProjects.md has them): Today, Week, Targets, the PC view, Finish meal, the day strip.
Exact times, amounts and units ("1 hour before", "600 ml", "every Friday at 07:00").

## Before you hand it over

- Could someone new act on it without asking me anything I didn't mean to leave open?
- Is every decision in it something I said?
- Is everything I left open marked as a question for Claude Code to ask me?
- Does anything contradict myProjects.md?
- No em-dashes, no semicolons, no exclamation marks.
