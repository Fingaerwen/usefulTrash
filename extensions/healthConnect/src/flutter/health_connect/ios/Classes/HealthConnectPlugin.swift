import Flutter
import HealthKit
import UIKit

/// The iPhone half of healthConnect (IP1): the same four requests as HealthConnectPlugin.kt, on the same channel,
/// answered from Apple Health. Talon only reads, never writes: each local day's steps, and its total calories as
/// active plus resting energy (an Apple Watch writes both). Apple Health's day totals don't count overlapping
/// sources twice.
///
/// Apple Health is switched on by `appleHealth` in Talon's settings file, which needs a paid Apple developer account.
/// Only a build with it on carries Apple Health's permission text in Info.plist, so without that text `status`
/// answers "unavailable" and nothing here touches Apple Health.
public class HealthConnectPlugin: NSObject, FlutterPlugin {
    private let store = HKHealthStore()

    private var readTypes: Set<HKObjectType> {
        var types = Set<HKObjectType>()
        for id in [HKQuantityTypeIdentifier.stepCount, .activeEnergyBurned, .basalEnergyBurned] {
            if let type = HKObjectType.quantityType(forIdentifier: id) { types.insert(type) }
        }
        return types
    }

    public static func register(with registrar: FlutterPluginRegistrar) {
        let channel = FlutterMethodChannel(name: "io.github.fingaerwen/healthConnect", // same name as in Dart
                                           binaryMessenger: registrar.messenger())
        registrar.addMethodCallDelegate(HealthConnectPlugin(), channel: channel)
    }

    public func handle(_ call: FlutterMethodCall, result: @escaping FlutterResult) {
        let args = call.arguments as? [String: Any] ?? [:]
        switch call.method {
        case "status":
            result(status())
        case "hasPermissions":
            hasPermissions(result)
        case "requestPermissions":
            requestPermissions(result)
        case "readDays":
            readDays(args["from"] as? String, args["to"] as? String, result)
        default:
            result(FlutterMethodNotImplemented)
        }
    }

    /// "available" or "unavailable" (Apple Health never asks for an update first, unlike Health Connect).
    private func status() -> String {
        let switchedOn = Bundle.main.object(forInfoDictionaryKey: "NSHealthShareUsageDescription") != nil
        return switchedOn && HKHealthStore.isHealthDataAvailable() ? "available" : "unavailable"
    }

    /// Apple Health never tells an app whether it may read (so a refusal can't be guessed from it), only whether it
    /// has asked. Once asked, Talon reads, and a day you didn't allow comes back with nothing in it.
    private func hasPermissions(_ result: @escaping FlutterResult) {
        guard status() == "available" else {
            result(false)
            return
        }
        store.getRequestStatusForAuthorization(toShare: [], read: readTypes) { answer, problem in
            DispatchQueue.main.async {
                if let problem = problem {
                    result(FlutterError(code: "healthConnect", message: self.describe(problem), details: nil))
                } else {
                    result(answer == .unnecessary)
                }
            }
        }
    }

    /// Apple Health's own sheet asks for steps and both kinds of calories. True once it has been answered.
    private func requestPermissions(_ result: @escaping FlutterResult) {
        guard status() == "available" else {
            result(false)
            return
        }
        store.requestAuthorization(toShare: [], read: readTypes) { asked, problem in
            DispatchQueue.main.async {
                if let problem = problem {
                    result(FlutterError(code: "healthConnect", message: self.describe(problem), details: nil))
                } else {
                    result(asked)
                }
            }
        }
    }

    /// Each local day from `from` to `to` (both included) as {"date", "steps", "totalKcal"}, nil for what Apple
    /// Health has nothing of.
    private func readDays(_ from: String?, _ to: String?, _ result: @escaping FlutterResult) {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone.current
        let dayText = DateFormatter()
        dayText.locale = Locale(identifier: "en_US_POSIX")
        dayText.calendar = calendar
        dayText.timeZone = calendar.timeZone
        dayText.dateFormat = "yyyy-MM-dd"
        guard let fromText = from, let toText = to,
              let firstDay = dayText.date(from: fromText), let lastDay = dayText.date(from: toText),
              let end = calendar.date(byAdding: .day, value: 1, to: calendar.startOfDay(for: lastDay)),
              calendar.startOfDay(for: firstDay) < end,
              let steps = HKQuantityType.quantityType(forIdentifier: .stepCount),
              let active = HKQuantityType.quantityType(forIdentifier: .activeEnergyBurned),
              let resting = HKQuantityType.quantityType(forIdentifier: .basalEnergyBurned) else {
            result(FlutterError(code: "healthConnect", message: "Unreadable days: \(from ?? "") to \(to ?? "")",
                                details: nil))
            return
        }

        let start = calendar.startOfDay(for: firstDay)
        var totals: [HKQuantityType: [String: Double]] = [:]
        var firstProblem: Error?
        let group = DispatchGroup()
        let lock = NSLock()
        for (type, unit) in [(steps, HKUnit.count()), (active, HKUnit.kilocalorie()), (resting, HKUnit.kilocalorie())] {
            group.enter()
            let query = HKStatisticsCollectionQuery(
                quantityType: type,
                quantitySamplePredicate: HKQuery.predicateForSamples(withStart: start, end: end, options: .strictStartDate),
                options: .cumulativeSum,
                anchorDate: start,
                intervalComponents: DateComponents(day: 1))
            query.initialResultsHandler = { _, collection, problem in
                var byDay: [String: Double] = [:]
                collection?.enumerateStatistics(from: start, to: end) { statistics, _ in
                    if let sum = statistics.sumQuantity() {
                        byDay[dayText.string(from: statistics.startDate)] = sum.doubleValue(for: unit)
                    }
                }
                lock.lock()
                totals[type] = byDay
                // No data at all (Apple's code 11) is an empty answer, not a problem.
                if let problem = problem, firstProblem == nil,
                   !((problem as NSError).domain == HKErrorDomain && (problem as NSError).code == 11) {
                    firstProblem = problem
                }
                lock.unlock()
                group.leave()
            }
            store.execute(query)
        }

        group.notify(queue: .main) {
            if let problem = firstProblem {
                result(FlutterError(code: "healthConnect", message: self.describe(problem), details: nil))
                return
            }
            var days: [[String: Any]] = []
            var day = start
            while day < end {
                let date = dayText.string(from: day)
                let stepCount = totals[steps]?[date]
                let activeKcal = totals[active]?[date]
                let restingKcal = totals[resting]?[date]
                var entry: [String: Any] = ["date": date, "steps": NSNull(), "totalKcal": NSNull()]
                if let count = stepCount { entry["steps"] = Int(count.rounded()) }
                if activeKcal != nil || restingKcal != nil { entry["totalKcal"] = (activeKcal ?? 0) + (restingKcal ?? 0) }
                days.append(entry)
                guard let next = calendar.date(byAdding: .day, value: 1, to: day) else { break }
                day = next
            }
            result(days)
        }
    }

    /// A problem in a few words for the app's log: its kind and message, never any health data.
    private func describe(_ problem: Error) -> String {
        return String("\(type(of: problem)): \(problem.localizedDescription)".prefix(200))
    }
}
