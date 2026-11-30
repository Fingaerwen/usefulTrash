"""What the Today screen shows (plan 6, SC2.1): the day's session and its weekday, the exercises with
their targets and what's been logged, rest days, a deload week, the week's count and the day's steps.

Pure logic: no screen, database, network or clock. "today" and every fact are passed in. Targets come
from progression (progression.py): each exercise's target on the day whose targets it uses (WD2.3,
WD3.10), and in a deload week half the sets, 3 reps short (WD3.5).
"""

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from usefulShared.training.facts import ImportedPlan, LoggedExercise, SetDone
from usefulShared.training.planFile import PlanExercise, dropPart
from gym.rules.progression import Deload, Training, deloadReps, deloadSets
from usefulShared.training.schedule import LoggedWorkout, daySchedule, weekdayNames
from usefulShared.training.sessions import SessionExercise, sessionExercises
from gym.rules.stats import kgText, unit, workoutVolumeKg
from gym.rules.week import weeklyTarget, workoutsInWeek

__all__ = ["ExerciseLine", "ImportedPlan", "LoggedExercise", "SetDone", "TodayView", "clockText", "dayWords",
           "deloadText", "headerParts", "headerText", "kilogramsUnit", "nextSet", "restAlertText", "restLeft",
           "restOverText", "setsLeftText", "targetText", "todayView", "workoutProgress"]

upcomingDays = 7  # a deload starting within this many days shows on Today


@dataclass(frozen=True, slots=True)
class ExerciseLine:
    """One line on Today: the exercise, its target, and what's been logged."""

    exercise: PlanExercise
    targetSets: int | None
    targetReps: int | None
    targetWeightKg: float | None
    targetMinutes: int | None
    status: str  # "todo", "done", "skipped", or "autoSkipped" (untouched in a finished workout, 19.1b-1)
    logged: LoggedExercise | None
    trackDay: int | None = None  # the day whose targets it uses and updates (WD2.3). None if it has none
    stepKg: float | None = None  # its weight step: set in the app, else the plan's (WD2.1)
    needsWeight: bool = False  # only the plan's 1 kg placeholder (PF3): "@ ? kg", no target weight, ✓ opens ▾ sets
    isNew: bool = False  # the target is a step up from the last weight: marked "new", with Undo (UN1.1)
    declined: bool = False  # Undo pressed: today's target is the last weight at repsMax, with redo (UN1.1)
    dropReps: int | None = None  # a drop set (DS1.1): the lighter part's rep target and weight. None without one
    dropWeightKg: float | None = None
    dropNeedsWeight: bool = False  # no drop logged anywhere yet: "drop 15 @ ? kg", and ✓ opens ▾ sets (PF3)

    @property
    def asksWeight(self) -> bool:
        """A weight to type before the first tick (PF3): the exercise's or its drop's is only a placeholder."""
        return self.needsWeight or self.dropNeedsWeight

    @property
    def setsDone(self) -> int:
        """The sets logged so far (TK1.1). 0 when it's skipped or nothing is logged."""
        logged = self.logged
        return len(logged.sets) if logged is not None and not logged.skipped else 0

    @property
    def setsLeft(self) -> int | None:
        """The sets still to do against the target (TK1.1). None without a set target (cardio, or an exercise
        that isn't in the day's session)."""
        return None if self.targetSets is None else max(0, self.targetSets - self.setsDone)


@dataclass(frozen=True, slots=True)
class TodayView:
    """Everything the Today screen draws."""

    date: dt.date
    hasPlan: bool  # False: "Import your plan in the PC view" (first launch, 10)
    title: str  # the session's title from your plan, like "Push" or "Rest"
    weekday: str  # "Monday"
    makesUp: str | None  # the flex day doing a missed session: whose ("Monday"), for "Saturday, for Monday"
    isRestDay: bool  # a rest day with nothing logged
    nextWorkoutTitle: str  # on a rest day: what comes next ("Rest day · next: Upper"), "" if nothing does
    planImportId: str | None  # the plan and session new logs belong to
    stepIndex: int | None  # whose session it is (0 = Monday's)
    exercises: tuple[ExerciseLine, ...]
    workoutExists: bool  # something is logged today (one workout per day, DT1.1)
    finished: bool
    weekDone: int  # workouts this week ("week 2/4")
    weekTarget: int | None
    stepsToday: int | None  # "Steps today: 14,000" (CA1.1)
    deload: Deload | None = None  # the deload week today is in (WD2.4)
    nextDeload: Deload | None = None  # one starting within a week
    volumeKg: float = 0  # the workout's volume so far (plan 8)


def todayView(
    plans: Sequence[ImportedPlan],
    workouts: Sequence[LoggedWorkout],
    logsToday: Mapping[str, LoggedExercise],
    knownExercises: Mapping[str, PlanExercise],
    stepsToday: int | None,
    today: dt.date,
    training: Training | None = None,
    asOf: dt.date | None = None,
) -> TodayView:
    """Works out Today from the facts. Without `training`, targets are the plan's starting ones. With asOf, the
    day is another day of the week seen from asOf, the real today (the day strip, DY1.1)."""
    starts = [imported.start for imported in plans]
    plansById = {imported.start.planImportId: imported.plan for imported in plans}
    day = daySchedule(starts, workouts, today, asOf if asOf is not None and asOf < today else None)
    weekDone, weekTarget = workoutsInWeek(workouts, today), weeklyTarget(starts, today)
    deload = training.deloadOn(today) if training else None
    upcoming = training.upcomingDeload(today) if training and deload is None else None
    if upcoming is not None and upcoming.start > today + dt.timedelta(days=upcomingDays):
        upcoming = None
    common = {"date": today, "weekday": weekdayNames[today.weekday()].capitalize(), "weekDone": weekDone,
              "weekTarget": weekTarget, "stepsToday": stepsToday, "deload": deload, "nextDeload": upcoming}

    if day.planImportId is None and day.workout is None:
        return TodayView(hasPlan=False, title="", makesUp=None, isRestDay=False, nextWorkoutTitle="",
                         planImportId=None, stepIndex=None, exercises=(), workoutExists=False, finished=False,
                         **common)

    workout = day.workout
    plan = plansById.get(day.planImportId)
    steps = plan.steps if plan else ()
    nextIndex = day.nextWorkoutIndex
    nextTitle = steps[nextIndex].title if plan and nextIndex is not None and nextIndex < len(steps) else ""
    stepIndex = day.stepIndex
    step = steps[stepIndex] if stepIndex is not None and 0 <= stepIndex < len(steps) else None
    makesUp = weekdayNames[day.makesUp].capitalize() if day.makesUp is not None else None

    if day.isRest:
        return TodayView(hasPlan=True, title=step.title if step else "Rest", makesUp=None, isRestDay=True,
                         nextWorkoutTitle=nextTitle, planImportId=day.planImportId, stepIndex=stepIndex, exercises=(),
                         workoutExists=False, finished=False, **common)

    finished = workout is not None and workout.finished
    entries = sessionExercises(plan, today.weekday(), stepIndex, day.flexMakesUp) if step else []
    lines = [_line(entry, logsToday.get(entry.exercise.exerciseId), finished, training, deload is not None)
             for entry in entries]
    # Anything logged today that isn't in the session (logged from another device or plan) still shows.
    shown = {line.exercise.exerciseId for line in lines}
    for exerciseId, logged in logsToday.items():
        if exerciseId not in shown and (logged.done or logged.skipped):  # an Undo alone isn't an entry
            exercise = knownExercises.get(exerciseId) or PlanExercise(exerciseId, exerciseId, "strength")
            lines.append(ExerciseLine(exercise, None, None, None, None, "skipped" if logged.skipped else "done",
                                      logged))
    return TodayView(hasPlan=True, title=step.title if step else "Workout", makesUp=makesUp, isRestDay=False,
                     nextWorkoutTitle=nextTitle, planImportId=day.planImportId, stepIndex=stepIndex,
                     exercises=tuple(lines), workoutExists=workout is not None, finished=finished,
                     volumeKg=workoutVolumeKg(logsToday, knownExercises), **common)


def _line(entry: SessionExercise, logged: LoggedExercise | None, finished: bool, training: Training | None,
          inDeload: bool) -> ExerciseLine:
    """A planned exercise with its target from progression. In a deload, half the sets, 3 reps short."""
    exercise = entry.exercise
    if exercise.isCardio:
        return ExerciseLine(exercise, None, None, None, exercise.minutes, _status(logged, finished, None), logged,
                            entry.trackDay)
    needsWeight = isNew = declined = False
    if training is not None:
        target = training.target(exercise, entry.trackDay)
        weightKg, reps, stepKg = target.weightKg, target.reps, training.stepKg(exercise)
        needsWeight = training.needsWeight(exercise, entry.trackDay)
        if target.steppedUpFrom is not None and not inDeload:  # ↑new, or Undo pressed on it (UN1.1)
            declined = logged is not None and logged.declinedSuggestion
            isNew = not declined
            if declined:
                weightKg, reps = target.steppedUpFrom, exercise.repsMax
    else:
        weightKg, reps, stepKg = exercise.weightKg, exercise.repsMin, exercise.incrementKg
    if needsWeight:
        weightKg = None  # the plan's weight is only a placeholder (PF2)
    sets = exercise.sets
    if inDeload and sets is not None and reps is not None:
        sets, reps = deloadSets(sets), deloadReps(reps)
    if exercise.equipment == "bodyweight":
        weightKg, stepKg = None, None
    dropReps, dropKg, dropNeedsWeight = _dropTarget(exercise, entry.trackDay, training, inDeload)
    return ExerciseLine(exercise, sets, reps, weightKg, None, _status(logged, finished, sets), logged, entry.trackDay,
                        stepKg, needsWeight, isNew, declined, dropReps, dropKg, dropNeedsWeight)


def _dropTarget(exercise: PlanExercise, trackDay: int, training: Training | None,
                inDeload: bool) -> tuple[int | None, float | None, bool]:
    """A drop set's lighter part (DS1.1): its rep target, its weight (None while it's only a placeholder), and
    whether it still needs one. In a deload, 3 reps short like the rest."""
    if not exercise.hasDrop or exercise.equipment == "bodyweight":
        return None, None, False
    drop = dropPart(exercise)
    if training is None:
        return drop.repsMin, None, True
    target, needsWeight = training.target(drop, trackDay), training.needsWeight(drop, trackDay)
    reps = deloadReps(target.reps) if inDeload else target.reps
    return reps, None if needsWeight else target.weightKg, needsWeight


def _status(logged: LoggedExercise | None, finished: bool, targetSets: int | None) -> str:
    """An exercise's status: "done" once every target set is logged (TK1.1), or once the workout is finished with
    anything logged. Before that it's "todo", with or without some sets ticked. An Undo alone isn't an entry
    (UN1.1)."""
    if logged is not None and logged.skipped:
        return "skipped"
    if logged is not None and logged.done:
        partDone = targetSets is not None and len(logged.sets) < targetSets
        return "todo" if partDone and not finished else "done"
    return "autoSkipped" if finished else "todo"


def targetText(line: ExerciseLine) -> str:
    """The target as Today writes it: "4×8 @ 80 kg", "4×8 @ 20 kg/side" (plates per side, WD1.3), "4×8 @ ? kg" (no
    weight of yours yet, PF3), "3×8" (bodyweight) or "15 min". A step up (UN1.1) is marked beside it."""
    if line.targetMinutes is not None:
        return f"{line.targetMinutes} min"
    if line.targetSets is None or line.targetReps is None:
        return ""
    text = f"{line.targetSets}×{line.targetReps}"
    if line.needsWeight:
        text += f" @ ? {unit(line.exercise)}"
    elif line.targetWeightKg is not None:
        text += f" @ {kgText(line.targetWeightKg)} {unit(line.exercise)}"
    return text + _dropText(line, line.dropWeightKg)


def _dropText(line: ExerciseLine, weightKg: float | None) -> str:
    """A drop set's lighter part after the target (DS1.1): ", drop 15 @ 5 kg", or "@ ? kg" with no weight yet."""
    if line.dropReps is None:
        return ""
    return f", drop {line.dropReps} @ {'?' if weightKg is None else kgText(weightKg)} {unit(line.exercise)}"


def setsLeftText(line: ExerciseLine) -> str:
    """A part-done exercise (TK1.1): "1 of 3 done · 2×12 @ 20 kg left", a drop set with its drop (DS1.1). The
    weights are the last set's, which the next tick uses too. "" when none or all of its sets are logged."""
    left = line.setsLeft
    if not left or not line.setsDone or line.targetReps is None:
        return ""
    last = line.logged.sets[-1] if line.logged is not None else SetDone(0)
    weight = f" @ {kgText(last.weightKg)} {unit(line.exercise)}" if last.weightKg is not None else ""
    drop = _dropText(line, last.dropKg if last.dropKg is not None else line.dropWeightKg)
    return f"{line.setsDone} of {line.targetSets} done · {left}×{line.targetReps}{weight}{drop} left"


def kilogramsUnit(exercise: PlanExercise) -> str:
    """"kg/side" for a lift logged as the plates on one side (WD1.3), else "kg"."""
    return unit(exercise)


def headerText(view: TodayView) -> str:
    """The top line (SC2.1, WD1.1): "Upper · Monday · week 2/5", or on the flex day doing a missed
    session "Upper · Saturday, for Monday · week 4/5"."""
    if not view.hasPlan:
        return "Today"
    parts = [view.title, view.weekday + (f", for {view.makesUp}" if view.makesUp else "")]
    if view.weekTarget is not None:
        parts.append(f"week {view.weekDone}/{view.weekTarget}")
    return " · ".join(parts)


def headerParts(view: TodayView, today: dt.date | None = None) -> tuple[str, str]:
    """The top as two lines (SC2.3): the session's title big, and under it the weekday with the week's count:
    ("Upper", "Monday · 2 of 5 this week"), or on the flex day ("Upper", "Saturday, for Monday · 4 of 5 this
    week"). Another day of the week than today says how far it is (DY1.1): "Tuesday · tomorrow · 2 of 5 this
    week"."""
    if not view.hasPlan:
        return ("Today", "") if today is None or today == view.date else (view.weekday, dayWords(view.date, today))
    parts = [view.weekday + (f", for {view.makesUp}" if view.makesUp else "")]
    if today is not None and today != view.date:
        parts.append(dayWords(view.date, today))
    if view.weekTarget is not None:
        parts.append(f"{view.weekDone} of {view.weekTarget} this week")
    return view.title, " · ".join(parts)


def dayWords(date: dt.date, today: dt.date) -> str:
    """How far a day is from today: "today", "tomorrow", "yesterday", "in 3 days", "3 days ago"."""
    days = (date - today).days
    if days == 0:
        return "today"
    if abs(days) == 1:
        return "tomorrow" if days > 0 else "yesterday"
    return f"in {days} days" if days > 0 else f"{-days} days ago"


def workoutProgress(view: TodayView) -> tuple[int, int, int]:
    """Today's progress bar (SC2.4): the exercises done, skipped, and in all."""
    done = sum(1 for line in view.exercises if line.status == "done")
    skipped = sum(1 for line in view.exercises if line.status in ("skipped", "autoSkipped"))
    return done, skipped, len(view.exercises)


def restLeft(until: dt.datetime, now: dt.datetime) -> int:
    """The rest timer's whole seconds left, rounded up, never below 0 (RT1.1)."""
    left = (until - now).total_seconds()
    return max(0, int(left) + (1 if left > int(left) else 0))


restOverText = "Time for your next set."  # the rest alert's words when the next set has no reps to name (RT1.3)


def nextSet(view: TodayView, after: ExerciseLine) -> ExerciseLine | None:
    """The exercise whose set comes after a rest (RT1.3): the one rested after while it's still to do, else the
    next one still to do in the day's order, from the top again after the last. None when nothing is left."""
    lines = view.exercises
    ids = [line.exercise.exerciseId for line in lines]
    start = ids.index(after.exercise.exerciseId) if after.exercise.exerciseId in ids else 0
    return next((line for line in lines[start:] + lines[:start] if line.status == "todo"), None)


def restAlertText(view: TodayView, after: ExerciseLine) -> str:
    """What the phone's alert says when the rest is over (RT1.3): "Time for your next set: Bench Press, 8 reps.",
    a drop set with its drop (", drop 15"). An exercise timed in minutes, or one without a rep target, keeps the
    plain words."""
    line = nextSet(view, after)
    if line is None or line.targetMinutes is not None or line.targetReps is None:
        return restOverText
    reps = f"{line.targetReps} rep{'' if line.targetReps == 1 else 's'}"
    drop = f", drop {line.dropReps}" if line.dropReps is not None else ""
    return f"Time for your next set: {line.exercise.name}, {reps}{drop}."


def clockText(seconds: int) -> str:
    """90 as "1:30"."""
    return f"{seconds // 60}:{seconds % 60:02d}"


def deloadText(view: TodayView) -> str:
    """The deload line on Today (WD2.4): this week's, or one coming up within a week."""
    reasons = {"backwards": "two compound lifts went backwards", "week8": "week 8", "manual": "started by hand"}
    if view.deload is not None:
        end = view.deload.end
        return (f"Deload week until {weekdayNames[end.weekday()][:3].capitalize()} {end.day} {end:%b}: half the "
                "sets, 3 reps short of your usual target, same weights.")
    if view.nextDeload is not None:
        start = view.nextDeload.start
        when = "tomorrow" if start == view.date + dt.timedelta(days=1) else (
            f"{weekdayNames[start.weekday()][:3].capitalize()} {start.day} {start:%b}")
        return f"Deload week from {when} ({reasons.get(view.nextDeload.reason, view.nextDeload.reason)})."
    return ""
