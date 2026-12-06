# Talon

The gym app: your training plan, the workouts you log against it, your weigh-ins and your steps.

## Language

### Settings

**Settings file**:
The app's own values for its reminders and whether to read Apple Health on an iPhone, kept next to the app's code. Changing it means a new build.
_Avoid_: config, preferences

**Own settings**:
A fork's changes to the **Settings file**, kept in a file of their own beside it.
_Avoid_: overrides, local settings

### Reminders

**Workout shake reminder**:
The notification on each day the training plan has a session, at the time and with the text in the **Settings file**.

**Weigh-in reminder**:
The Friday notification to weigh in. Its time is in the **Settings file**, its day is always Friday.
