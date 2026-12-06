import Flutter
import UIKit
import UserNotifications

/// The iPhone half of weighInNotify (IP1): the same requests as WeighInNotifyPlugin.kt, on the same channel, with
/// Apple's local notifications. iOS keeps every waiting notification itself, so each one goes off with the app closed
/// and after a restart, and nothing has to be set again the way Android's alarms do.
///
/// Each reminder has its own identifier, so setting it again replaces it, and its own thread, so they group apart in
/// the notification list the way Android's channels keep them apart. iOS keeps at most 64 waiting, which these slots
/// stay well under.
public class WeighInNotifyPlugin: NSObject, FlutterPlugin, UNUserNotificationCenterDelegate {
    private let center = UNUserNotificationCenter.current()

    private let weeklyId = "weighIn"
    private let dailyId = "daily"
    private let restId = "rest"
    private let oneOffId = "oneOff"
    private let showNowId = "showNow"
    private let leftId = "foodLeft"
    private let cookId = "cook"
    private let shakePrefix = "workoutShake-"
    private let shakeDaysAhead = 28 // one-off shake reminders while a plan's days that start later are still to come

    private lazy var calendar: Calendar = {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone.current
        return calendar
    }()

    private lazy var timeText: DateFormatter = formatter("yyyy-MM-dd HH:mm")
    private lazy var dayText: DateFormatter = formatter("yyyy-MM-dd")

    public static func register(with registrar: FlutterPluginRegistrar) {
        let channel = FlutterMethodChannel(name: "io.github.fingaerwen/weighInNotify", // same name as in Dart
                                           binaryMessenger: registrar.messenger())
        let instance = WeighInNotifyPlugin()
        registrar.addMethodCallDelegate(instance, channel: channel)
        UNUserNotificationCenter.current().delegate = instance // so a reminder also shows while the app is open
    }

    public func handle(_ call: FlutterMethodCall, result: @escaping FlutterResult) {
        let args = call.arguments as? [String: Any] ?? [:]
        func text(_ key: String) -> String { args[key] as? String ?? "" }
        func number(_ key: String) -> Int {
            if let value = args[key] as? NSNumber { return value.intValue }
            if let value = args[key] as? String, let parsed = Int(value) { return parsed }
            return 0
        }
        func millis(_ key: String) -> Double {
            if let value = args[key] as? NSNumber { return value.doubleValue }
            if let value = args[key] as? String, let parsed = Double(value) { return parsed }
            return 0
        }

        switch call.method {
        case "requestPermission":
            center.requestAuthorization(options: [.alert, .sound, .badge]) { granted, _ in
                DispatchQueue.main.async { result(granted) }
            }
        case "showNow":
            add(showNowId, text("title"), text("body"), trigger: nil, thread: showNowId) { added in result(added) }
        case "scheduleInSeconds":
            let seconds = Double(max(1, number("seconds")))
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: seconds, repeats: false)
            add(oneOffId, text("title"), text("body"), trigger: trigger, thread: oneOffId) { added in
                result(added ? self.timeText.string(from: Date().addingTimeInterval(seconds)) : nil)
            }
        case "scheduleRest":
            remove([restId]) // a new rest replaces the last one, and takes its notification away
            let seconds = Double(max(1, number("seconds")))
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: seconds, repeats: false)
            add(restId, text("title"), text("body"), trigger: trigger, thread: restId) { added in
                result(added ? self.timeText.string(from: Date().addingTimeInterval(seconds)) : nil)
            }
        case "cancelRest":
            remove([restId])
            result(true)
        case "scheduleWeekly":
            var when = DateComponents()
            when.weekday = appleWeekday(number("isoWeekday"))
            when.hour = number("hour")
            when.minute = number("minute")
            repeating(weeklyId, when, text("title"), text("body"), result)
        case "cancelWeekly":
            remove([weeklyId])
            result(true)
        case "scheduleDaily":
            var when = DateComponents()
            when.hour = number("hour")
            when.minute = number("minute")
            repeating(dailyId, when, text("title"), text("body"), result)
        case "cancelDaily":
            remove([dailyId])
            result(true)
        case "scheduleShake":
            scheduleShake(text("days"), number("hour"), number("minute"), text("title"), text("body"), result)
        case "cancelShake":
            removeShake { result(true) }
        case "scheduleLeft", "scheduleCook":
            let id = call.method == "scheduleLeft" ? leftId : cookId
            remove([id]) // what it said may be out of date
            let at = Date(timeIntervalSince1970: millis("atMillis") / 1000)
            let seconds = at.timeIntervalSinceNow
            if seconds <= 0 {
                result(nil) // already past: the app sets the next one
                return
            }
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: seconds, repeats: false)
            add(id, text("title"), text("body"), trigger: trigger, thread: id) { added in
                result(added ? self.timeText.string(from: at) : nil)
            }
        case "cancelLeft", "cancelCook":
            remove([call.method == "cancelLeft" ? leftId : cookId])
            result(true)
        case "getStatus":
            status(result)
        default:
            result(FlutterMethodNotImplemented)
        }
    }

    // MARK: - Showing while the app is open

    public func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                       withCompletionHandler completionHandler:
                                       @escaping (UNNotificationPresentationOptions) -> Void) {
        if #available(iOS 14.0, *) {
            completionHandler([.banner, .list, .sound])
        } else {
            completionHandler([.alert, .sound])
        }
    }

    public func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                       withCompletionHandler completionHandler: @escaping () -> Void) {
        completionHandler() // a tap just opens the app
    }

    // MARK: - Helpers

    private func formatter(_ pattern: String) -> DateFormatter {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.timeZone = TimeZone.current
        formatter.dateFormat = pattern
        return formatter
    }

    /// ISO weekday (1 = Monday ... 7 = Sunday) as Apple counts them (1 = Sunday ... 7 = Saturday).
    private func appleWeekday(_ isoWeekday: Int) -> Int {
        return isoWeekday % 7 + 1
    }

    /// Apple's weekday of a date as ISO counts them.
    private func isoWeekday(_ date: Date) -> Int {
        return (calendar.component(.weekday, from: date) + 5) % 7 + 1
    }

    private func add(_ id: String, _ title: String, _ body: String, trigger: UNNotificationTrigger?, thread: String,
                     done: @escaping (Bool) -> Void) {
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        content.sound = UNNotificationSound.default
        content.threadIdentifier = thread
        let request = UNNotificationRequest(identifier: id, content: content, trigger: trigger)
        center.add(request) { problem in
            DispatchQueue.main.async { done(problem == nil) }
        }
    }

    /// Takes a slot away: waiting, and showing in the notification list.
    private func remove(_ ids: [String]) {
        center.removePendingNotificationRequests(withIdentifiers: ids)
        center.removeDeliveredNotifications(withIdentifiers: ids)
    }

    /// A reminder that repeats by itself at `when` (every day, or every week on its weekday). Answers its next time.
    private func repeating(_ id: String, _ when: DateComponents, _ title: String, _ body: String,
                           _ result: @escaping FlutterResult) {
        let trigger = UNCalendarNotificationTrigger(dateMatching: when, repeats: true)
        add(id, title, body, trigger: trigger, thread: id) { added in
            result(added ? trigger.nextTriggerDate().map { self.timeText.string(from: $0) } : nil)
        }
    }

    // MARK: - The workout shake reminder (NT1.4)

    /// `2026-11-30:1,2,3,4,5,6;2026-12-03:1,2,3,4,5` as (date, ISO weekdays), oldest date first. Unreadable parts are
    /// left out, like the Kotlin.
    private func shakeDays(_ text: String) -> [(String, Set<Int>)] {
        return text.split(separator: ";").compactMap { part -> (String, Set<Int>)? in
            let pieces = part.split(separator: ":", maxSplits: 1).map(String.init)
            guard pieces.count == 2, pieces[0].count == 10 else { return nil }
            let weekdays = pieces[1].split(separator: ",").compactMap { Int($0.trimmingCharacters(in: .whitespaces)) }
            return (pieces[0], Set(weekdays.filter { (1...7).contains($0) }))
        }.sorted { $0.0 < $1.0 }
    }

    private func removeShake(_ done: @escaping () -> Void) {
        center.getPendingNotificationRequests { requests in
            let ids = requests.map { $0.identifier }.filter { $0.hasPrefix(self.shakePrefix) }
            self.center.removePendingNotificationRequests(withIdentifiers: ids)
            DispatchQueue.main.async { done() }
        }
    }

    /// Once the newest plan's days have started, one repeating reminder per weekday with a session. While a plan that
    /// starts later is still to come, one-off reminders for the next four weeks instead, which the app sets again at
    /// every start. Answers the next time, or nil when no day has a session.
    private func scheduleShake(_ text: String, _ hour: Int, _ minute: Int, _ title: String, _ body: String,
                               _ result: @escaping FlutterResult) {
        let days = shakeDays(text)
        removeShake {
            let now = Date()
            let today = self.dayText.string(from: now)
            guard let newest = days.last else {
                result(nil)
                return
            }
            var planned: [(String, UNNotificationTrigger, Date?)] = []
            if newest.0 <= today {
                for weekday in newest.1.sorted() {
                    var when = DateComponents()
                    when.weekday = self.appleWeekday(weekday)
                    when.hour = hour
                    when.minute = minute
                    let trigger = UNCalendarNotificationTrigger(dateMatching: when, repeats: true)
                    planned.append(("\(self.shakePrefix)w\(weekday)", trigger, trigger.nextTriggerDate()))
                }
            } else {
                for ahead in 0..<self.shakeDaysAhead {
                    guard let day = self.calendar.date(byAdding: .day, value: ahead, to: now),
                          let at = self.calendar.date(bySettingHour: hour, minute: minute, second: 0, of: day),
                          at > now else { continue }
                    let date = self.dayText.string(from: at)
                    guard let weekdays = days.last(where: { $0.0 <= date })?.1,
                          weekdays.contains(self.isoWeekday(at)) else { continue }
                    let when = self.calendar.dateComponents([.year, .month, .day, .hour, .minute], from: at)
                    planned.append(("\(self.shakePrefix)\(date)",
                                    UNCalendarNotificationTrigger(dateMatching: when, repeats: false), at))
                }
            }
            if planned.isEmpty {
                result(nil)
                return
            }
            let group = DispatchGroup()
            var allAdded = true
            for (id, trigger, _) in planned {
                group.enter()
                self.add(id, title, body, trigger: trigger, thread: "workoutShake") { added in
                    allAdded = allAdded && added
                    group.leave()
                }
            }
            group.notify(queue: .main) {
                let next = planned.compactMap { $0.2 }.min()
                result(allAdded ? next.map { self.timeText.string(from: $0) } : nil)
            }
        }
    }

    // MARK: - Status

    private func status(_ result: @escaping FlutterResult) {
        center.getNotificationSettings { settings in
            self.center.getPendingNotificationRequests { requests in
                func next(_ match: (String) -> Bool) -> String? {
                    let dates = requests.filter { match($0.identifier) }.compactMap { request -> Date? in
                        if let trigger = request.trigger as? UNCalendarNotificationTrigger {
                            return trigger.nextTriggerDate()
                        }
                        if let trigger = request.trigger as? UNTimeIntervalNotificationTrigger {
                            return trigger.nextTriggerDate()
                        }
                        return nil
                    }
                    return dates.min().map { self.timeText.string(from: $0) }
                }
                let answer: [String: Any?] = [
                    "notificationsAllowed": settings.authorizationStatus == .authorized,
                    "exactAlarms": true,
                    "weeklyNext": next { $0 == self.weeklyId },
                    "dailyNext": next { $0 == self.dailyId },
                    "shakeNext": next { $0.hasPrefix(self.shakePrefix) },
                    "leftNext": next { $0 == self.leftId },
                    "cookNext": next { $0 == self.cookId },
                    "iosVersion": UIDevice.current.systemVersion,
                ]
                DispatchQueue.main.async { result(answer.compactMapValues { $0 }) }
            }
        }
    }
}
