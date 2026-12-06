# Ambrosia

The diet app: what you eat, counted against the daily targets from your targets file, with your Talon workouts and weigh-ins read from Talon.

## Language

### Meals

**Meal**:
One of the day's five, in order: the **Workout meal**, Breakfast, Lunch, Dinner and Snacks.

**Workout meal**:
The **Meal** before Breakfast, for what you have around a **Talon workout**.
_Avoid_: workout on its own

**Talon workout**:
A day's training as Talon logs it.
_Avoid_: session, workout on its own

### Water

**Water**:
The day's total in millilitres: what you added by hand, plus what adds itself from protein shakes, a finished **Talon workout** and **Drinks**.

**Drink**:
An entry in millilitres with almost no protein or fat, like a soda, an energy drink or black coffee. Its millilitres add to **Water**, except under the **Workout meal**. Milk logged in millilitres isn't one.
_Avoid_: soft drink, beverage

### Finishing a meal

**Finish time**:
When you tapped Finish meal on a **Meal**. A meal has at most one a day. Not the same as a finished **Talon workout**.

**Between meals**:
The time from a **Finish time** to the **Next meal**, set by the targets file.
_Avoid_: meal gap, interval

**Next meal**:
The newest **Finish time** plus **Between meals**.

### Reminders

**Cooking reminder**:
The notification before the **Next meal**, an hour before it with your **Settings file**.
_Avoid_: meal reminder

**Evening reminder**:
The notification with the food left today, at 20:00 with your **Settings file**.
_Avoid_: meal reminder

### Settings

**Settings file**:
The app's own values for its reminders and the **Water** that adds itself, kept next to the app's code. Changing it means a new build.
_Avoid_: config, preferences

**Own settings**:
A fork's changes to the **Settings file**, kept in a file of their own beside it.
_Avoid_: overrides, local settings
