# Examples

*Written to Claude. Example 1's finished prompt is one I really sent to Claude Code, and it worked well. The rough
prompts and the other examples are made up to show the pattern. They aren't requests.*

<examples>

<example>
<rough>
ambrosia: finish meal button on meals that saves when i tapped it and shows it. then next meal = finish + gap from my plan (done 12:10 + 3h = 15:10), show that too. push notif 1h before to start cooking, cancel the old one if i finish again. check first if the plan even has a gap and tell me how notifs would work on my oneplus nord 4 when the app is closed + what permissions, ask before picking how
</rough>
<prompt>
Changes for Ambrosia.

1. "Finish meal" button
- Add a button to each meal view that marks the meal as finished and saves a timestamp of when I tapped it.
- Show the finish time on the meal so I can see when I last ate.

2. Next meal time
- When a meal is finished, calculate the next meal time as: finish timestamp + the gap between meals from my Ambrosia plan.
- Example: finished at 12:10, plan gap is 3 h -> next meal at 15:10.
- Show the next meal time in the app.
- Check how the plan currently stores meal timing. If it doesn't have a gap between meals, tell me and ask how to add it before building anything.

3. Cooking reminder
- Send a push notification 1 hour before the next meal time telling me to start cooking.
- Example: next meal at 15:10 -> notification at 14:10.
- If I finish a meal again before the notification goes off, cancel the old notification and schedule a new one.

Before writing code: check what Ambrosia is built with and tell me how push notifications would work on my phone (OnePlus Nord 4, Android), including whether they still arrive when the app is closed and what permissions I need to give. Ask me before choosing an approach.
</prompt>
<notes>
Split into three numbered changes with the examples you gave. The gap and the notification approach are left as questions for Claude Code, as you asked.
</notes>
</example>

<example>
<rough>
talon rest timer didnt ring yesterday with screen off, battery saver was on maybe
</rough>
<prompt>
Bug in Talon.

The rest timer didn't ring yesterday when the rest was over. The screen was off. Battery saver might have been on, I'm not sure.

- Expected: the rest timer rings when the rest is over, also with the screen off.
- How often: once that I noticed.

Find out why before changing anything and tell me what you think happened. If it's a phone setting, tell me which one.
</prompt>
<notes>
Added "find out why first" since you weren't sure about battery saver. If you know your Talon version (⋮ → Problems), add it.
</notes>
</example>

<example>
<rough>
make ambrosia better for eating out
</rough>
<reply>
Three quick questions first:
1. What goes wrong now when you eat out: finding the food, guessing the amount, or something else?
2. Do you eat at the same places often enough that saving those meals would help?
3. Phone only, or the PC view too?
</reply>
<notes>
Too open to write a prompt yet. Each answer changes what Claude Code would build, so this asks before writing anything.
</notes>
</example>

<example>
<rough>
new plan from monday, 5 days, more back, my left shoulder hurts on overhead press so swap it
</rough>
<prompt>
I want a new Talon training plan from next Monday.

- 5 training days a week.
- More back work than my current plan.
- My left shoulder hurts on the overhead press, so swap it for something easier on the shoulder.

Ask me first about anything you need that isn't here. Then give me the whole plan file in the planFormat.md format so I can import it.
</prompt>
<notes>
For the gym project. Read "from monday" as next Monday, change it if you meant today.
</notes>
</example>

<example>
<rough>
Talon: on the Week tab, show the total minutes of cardio for the week under the calendar. Only finished workouts count.
</rough>
<prompt>
Change for Talon.

On the Week tab, show the total minutes of cardio for the week under the calendar. Only finished workouts count.
</prompt>
<notes>
Already clear, only added the title line.
</notes>
</example>

</examples>
