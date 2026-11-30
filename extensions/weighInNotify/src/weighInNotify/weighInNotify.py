"""Python side of the weighInNotify extension.

Each method sends a named request to the Dart side (src/flutter/weigh_in_notify),
which forwards it to the Kotlin plugin running on Android."""

import flet as ft

__all__ = ["WeighInNotify"]


@ft.control("WeighInNotify")
class WeighInNotify(ft.Service):
    """Schedules and shows local notifications on Android. Add one to the page, then call its methods."""

    async def requestPermission(self) -> bool:
        """Asks the user to allow notifications (needed on Android 13+). Returns True if allowed."""
        return await self._invoke_method(method_name="requestPermission")

    async def showNow(self, title: str, body: str) -> bool:
        """Shows a notification immediately (quick test that notifications work at all)."""
        return await self._invoke_method(method_name="showNow", arguments={"title": title, "body": body})

    async def scheduleInSeconds(self, seconds: int, title: str, body: str) -> str:
        """Shows a one-off notification after `seconds`, even if the app is closed. Returns the planned time."""
        return await self._invoke_method(
            method_name="scheduleInSeconds",
            arguments={"seconds": seconds, "title": title, "body": body},
        )

    async def scheduleRest(self, seconds: int, title: str, body: str) -> str:
        """The rest timer's alert: a notification after `seconds`, on the dot (alarm-clock mode), in its own
        "Rest timer" channel that pops up. Setting it again replaces it. Returns the planned time."""
        return await self._invoke_method(
            method_name="scheduleRest",
            arguments={"seconds": seconds, "title": title, "body": body},
        )

    async def cancelRest(self) -> bool:
        """Cancels the rest timer's alert, and takes away its notification if it's showing."""
        return await self._invoke_method(method_name="cancelRest")

    async def scheduleWeekly(self, isoWeekday: int, hour: int, minute: int, title: str, body: str) -> str:
        """Repeats a notification every week. isoWeekday: 1 = Monday … 7 = Sunday (Friday = 5).
        Survives app restarts, phone reboots and app updates. Returns the next planned time."""
        return await self._invoke_method(
            method_name="scheduleWeekly",
            arguments={"isoWeekday": isoWeekday, "hour": hour, "minute": minute, "title": title, "body": body},
        )

    async def cancelWeekly(self) -> bool:
        """Stops the weekly notification."""
        return await self._invoke_method(method_name="cancelWeekly")

    async def scheduleDaily(self, hour: int, minute: int, title: str, body: str) -> str:
        """Repeats a notification every day at hour:minute (its own slot, apart from the weekly one).
        Survives app restarts, phone reboots and app updates. Returns the next planned time."""
        return await self._invoke_method(
            method_name="scheduleDaily", arguments={"hour": hour, "minute": minute, "title": title, "body": body})

    async def cancelDaily(self) -> bool:
        """Stops the daily notification."""
        return await self._invoke_method(method_name="cancelDaily")

    async def scheduleLeft(self, atMillis: int, title: str, body: str) -> str | None:
        """Ambrosia's evening reminder of the food left today (AM14.3): one notification at `atMillis` (milliseconds
        since 1970), in its own "Food left today" channel. Setting it again replaces it, and takes away the last one
        if it's showing. Survives a reboot until it goes off. Returns the planned time, or None if it's past."""
        return await self._invoke_method(
            method_name="scheduleLeft", arguments={"atMillis": atMillis, "title": title, "body": body})

    async def cancelLeft(self) -> bool:
        """Stops the evening reminder, and takes away its notification if it's showing."""
        return await self._invoke_method(method_name="cancelLeft")

    async def scheduleCook(self, atMillis: int, title: str, body: str) -> str | None:
        """Ambrosia's cooking reminder, an hour before the next meal (AM16): one notification at `atMillis`
        (milliseconds since 1970), in its own "Time to cook" channel that pops up. Setting it again replaces it, and
        takes away the last one if it's showing. Survives a reboot until it goes off. Returns the planned time, or
        None if it's past."""
        return await self._invoke_method(
            method_name="scheduleCook", arguments={"atMillis": atMillis, "title": title, "body": body})

    async def cancelCook(self) -> bool:
        """Stops the cooking reminder, and takes away its notification if it's showing."""
        return await self._invoke_method(method_name="cancelCook")

    async def getStatus(self) -> dict:
        """Returns permission state, exact-alarm ability and each slot's next planned time (for debugging)."""
        return await self._invoke_method(method_name="getStatus")
