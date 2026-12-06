import Flutter
import Security
import UIKit

/// The iPhone half of secureStore (IP1): the same four requests as SecureStorePlugin.kt, on the same channel, with
/// the same answers, kept in the iPhone's Keychain instead of Android Keystore (plan T1.1).
///
/// - Each item is one Keychain password item under this store's service name, with the item name as its account.
///   The Keychain encrypts it with keys that never leave the phone.
/// - Items open after the phone's first unlock since it started, and only on this phone ("ThisDeviceOnly"): they
///   never go to iCloud Keychain, and a backup restored onto another phone leaves them behind.
/// - iOS keeps Keychain items when an app is deleted, unlike Android, so the first request after an install deletes
///   what an earlier install left. A reinstalled app starts signed out, as on Android.
/// - Values are never logged. All work runs in order on one background queue, and every request gets exactly one
///   reply on the main thread (Flet method calls have no default timeout).
public class SecureStorePlugin: NSObject, FlutterPlugin {
    private let service = "io.github.fingaerwen.secureStore"
    private let installMarker = "io.github.fingaerwen.secureStore.installed"  // in the app's own settings
    private let worker = DispatchQueue(label: "io.github.fingaerwen.secureStore")  // one job at a time, in order
    private let nameCharacters = Set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
    private var installChecked = false  // only touched on the worker queue

    public static func register(with registrar: FlutterPluginRegistrar) {
        let channel = FlutterMethodChannel(name: "io.github.fingaerwen/secureStore", // same name as in Dart
                                           binaryMessenger: registrar.messenger())
        registrar.addMethodCallDelegate(SecureStorePlugin(), channel: channel)
    }

    public func handle(_ call: FlutterMethodCall, result: @escaping FlutterResult) {
        let args = call.arguments as? [String: Any] ?? [:]
        let name = args["name"] as? String ?? ""
        let value = args["value"] as? String
        let method = call.method
        let unlocked = UIApplication.shared.isProtectedDataAvailable  // read here, on the main thread
        worker.async {
            self.forgetEarlierInstall(unlocked)
            let answer: [String: Any]
            switch method {
            case "save":
                answer = self.save(name, value)
            case "load":
                answer = self.load(name)
            case "delete":
                answer = self.delete(name)
            case "info":
                answer = self.info()
            default:
                answer = self.failure("unknownMethod", "No method called \(method)")
            }
            DispatchQueue.main.async { result(answer) }
        }
    }

    /// Saves value under name, replacing what was there. The Keychain swaps the whole item at once, so a crash
    /// leaves either the old item or the new one, never half of one.
    private func save(_ name: String, _ value: String?) -> [String: Any] {
        guard isValidName(name) else { return failure("invalidName", "Invalid item name") }
        guard let value = value else { return failure("missingValue", "No value was given") }
        let data = Data(value.utf8)
        let changes: [String: Any] = [
            kSecValueData as String: data,
            kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
        ]
        var status = SecItemUpdate(itemQuery(name) as CFDictionary, changes as CFDictionary)
        if status == errSecItemNotFound {
            let newItem = itemQuery(name).merging(changes) { _, new in new }
            status = SecItemAdd(newItem as CFDictionary, nil)
        }
        return status == errSecSuccess ? ["status": "ok"] : failure("keychain", describe(status))
    }

    /// Reads the item. An item that isn't text anymore can never be read, so it's deleted and reported as
    /// "unreadable", and the app simply signs in again. Other problems (say the phone hasn't been unlocked since it
    /// started) answer "error" and leave the item alone.
    private func load(_ name: String) -> [String: Any] {
        guard isValidName(name) else { return failure("invalidName", "Invalid item name") }
        var query = itemQuery(name)
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var found: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &found)
        switch status {
        case errSecSuccess:
            guard let data = found as? Data, let value = String(data: data, encoding: .utf8) else {
                SecItemDelete(itemQuery(name) as CFDictionary)
                return ["status": "unreadable", "message": "The saved item isn't text"]
            }
            return ["status": "ok", "value": value]
        case errSecItemNotFound:
            return ["status": "missing"]
        default:
            return failure("keychain", describe(status))
        }
    }

    /// Deletes the item (fine if it doesn't exist).
    private func delete(_ name: String) -> [String: Any] {
        guard isValidName(name) else { return failure("invalidName", "Invalid item name") }
        let status = SecItemDelete(itemQuery(name) as CFDictionary)
        return status == errSecSuccess || status == errSecItemNotFound
            ? ["status": "ok"] : failure("deleteFailed", describe(status))
    }

    /// Where the items live and how many there are, like Android's answer. Never returns values. The Keychain's own
    /// keys always exist, so there's no key of this store's to look for.
    private func info() -> [String: Any] {
        var query = serviceQuery()
        query[kSecReturnAttributes as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitAll
        var found: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &found)
        guard status == errSecSuccess || status == errSecItemNotFound else {
            return failure("keychain", describe(status))
        }
        let storedItems = (found as? [[String: Any]])?.count ?? 0
        return ["status": "ok", "keyExists": true, "keyLocation": "iPhone Keychain, this phone only",
                "storedItems": storedItems]
    }

    /// Runs before the first request after an install: deletes the items an earlier install of the app left behind.
    /// The marker lives in the app's own settings, which iOS deletes with the app. While the phone is locked those
    /// settings may not be readable, so the check waits for a request made while it's unlocked.
    private func forgetEarlierInstall(_ unlocked: Bool) {
        guard !installChecked, unlocked else { return }
        installChecked = true
        let settings = UserDefaults.standard
        guard !settings.bool(forKey: installMarker) else { return }
        let status = SecItemDelete(serviceQuery() as CFDictionary)
        if status == errSecSuccess || status == errSecItemNotFound {
            settings.set(true, forKey: installMarker)  // a failed delete is tried again at the next start
        }
    }

    /// All of this store's items, and nothing else in the app's Keychain (Google's sign-in keeps its own there).
    private func serviceQuery() -> [String: Any] {
        return [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service]
    }

    private func itemQuery(_ name: String) -> [String: Any] {
        var query = serviceQuery()
        query[kSecAttrAccount as String] = name
        return query
    }

    /// The same names Android accepts: letters, digits, "_" and "-", up to 64 characters.
    private func isValidName(_ name: String) -> Bool {
        return (1...64).contains(name.count) && name.allSatisfy { nameCharacters.contains($0) }
    }

    /// A Keychain problem in a few words for the app's log, never a value.
    private func describe(_ status: OSStatus) -> String {
        let words = SecCopyErrorMessageString(status, nil) as String? ?? "no description"
        return "OSStatus \(status): \(words)"
    }

    /// A failure reply in the shape Python expects.
    private func failure(_ errorType: String, _ message: String) -> [String: Any] {
        return ["status": "error", "errorType": errorType, "message": message]
    }
}
