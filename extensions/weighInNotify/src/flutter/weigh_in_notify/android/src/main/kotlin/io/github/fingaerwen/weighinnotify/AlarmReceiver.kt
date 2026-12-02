package io.github.fingaerwen.weighinnotify

import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** Runs when an alarm goes off: shows the notification and, for a repeating one, schedules the next. */
class AlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val title = intent.getStringExtra(WeighInScheduler.extraTitle) ?: ""
        val body = intent.getStringExtra(WeighInScheduler.extraBody) ?: ""
        when (val kind = intent.getStringExtra(WeighInScheduler.extraKind) ?: WeighInScheduler.kindOneOff) {
            WeighInScheduler.kindWeekly -> {
                WeighInScheduler.showNotification(context, title, body, WeighInScheduler.weeklyRequestCode)
                WeighInScheduler.markFired(context, WeighInScheduler.kindWeekly) // never fire one slot twice
                WeighInScheduler.rescheduleWeeklyFromPrefs(context)
            }
            WeighInScheduler.kindDaily -> {
                WeighInScheduler.showNotification(context, title, body, WeighInScheduler.dailyRequestCode,
                    WeighInScheduler.dailyChannelId, WeighInScheduler.dailyChannelName)
                WeighInScheduler.markFired(context, WeighInScheduler.kindDaily)
                WeighInScheduler.rescheduleDailyFromPrefs(context)
            }
            WeighInScheduler.kindShake -> {
                WeighInScheduler.showNotification(context, title, body, WeighInScheduler.shakeRequestCode,
                    WeighInScheduler.shakeChannelId, WeighInScheduler.shakeChannelName)
                WeighInScheduler.markFired(context, WeighInScheduler.kindShake)
                WeighInScheduler.rescheduleShakeFromPrefs(context)
            }
            WeighInScheduler.kindRest -> WeighInScheduler.showNotification(context, title, body,
                WeighInScheduler.restRequestCode, WeighInScheduler.restChannelId, WeighInScheduler.restChannelName,
                NotificationManager.IMPORTANCE_HIGH) // pops up over whatever is on screen
            WeighInScheduler.kindLeft, WeighInScheduler.kindCook -> {
                val slot = WeighInScheduler.momentSlots.first { it.kind == kind }
                WeighInScheduler.showNotification(context, title, body, slot.requestCode, slot.channelId,
                    slot.channelName, slot.importance)
                WeighInScheduler.momentFired(context, slot)
            }
            else -> WeighInScheduler.showNotification(context, title, body, WeighInScheduler.oneOffRequestCode)
        }
    }
}
