import Flutter
import GoogleSignIn
import UIKit

/// The iPhone half of nativeGoogleSignIn (IP1): the same four requests as NativeGoogleSignInPlugin.kt, on the same
/// channel, with the same answers, through Google's own iOS sign-in (GoogleSignIn, pinned in the podspec).
///
/// Rules (plan AU1c + F9, as on Android):
/// - Every request gets exactly one reply, including "cancelled" and every error. Flet method calls have no default
///   timeout, so a missing reply would leave the sign-in button waiting forever.
/// - Tokens are only handed back to Python, never logged or saved here. Google's library keeps its own sign-in in the
///   app's Keychain, this phone only, so a Drive backup doesn't need Google's screen every time (IP2.5).
/// - No client secret: the app's iOS client ID (GIDClientID in Info.plist, set at build time) says which app is
///   asking, and the ID token is issued for the Web client ID given by Python, as on Android, so Supabase checks it
///   the same way.
/// - Google's library stops the whole app when the client ID or its URL scheme is missing from Info.plist, so both
///   are checked first, and a build without them gets an error answer instead.
public class NativeGoogleSignInPlugin: NSObject, FlutterPlugin {
    /// Drive permission limited to files this app creates (plan F14.1). Google rates it non-sensitive.
    private static let driveFileScope = "https://www.googleapis.com/auth/drive.file"
    private static let googleErrors = "com.google.GIDSignIn"  // kGIDSignInErrorDomain
    private static let tokenErrors = "org.openid.appauth.oauth_token"  // Google's token server said no
    /// After this long an unanswered request counts as lost: a bit more than Python's 300-second wait.
    private static let staleSeconds: TimeInterval = 310

    private var busy: (id: Int, since: Date)?  // Google's library at work on a request
    private var requests = 0
    private var refusedToken: String?  // the Drive token Google refused (clearDriveToken), in memory only

    public static func register(with registrar: FlutterPluginRegistrar) {
        let channel = FlutterMethodChannel(name: "io.github.fingaerwen/nativeGoogleSignIn", // same name as in Dart
                                           binaryMessenger: registrar.messenger())
        let instance = NativeGoogleSignInPlugin()
        registrar.addMethodCallDelegate(instance, channel: channel)
        registrar.addApplicationDelegate(instance)
    }

    /// Google's screen can come back through the app's URL scheme, which Google's library then reads.
    public func application(_ application: UIApplication, open url: URL,
                            options: [UIApplication.OpenURLOptionsKey: Any] = [:]) -> Bool {
        return GIDSignIn.sharedInstance.handle(url)
    }

    public func handle(_ call: FlutterMethodCall, result: @escaping FlutterResult) {
        let reply = OneReply(result)
        let args = call.arguments as? [String: Any] ?? [:]
        switch call.method {
        case "getIdToken":
            getIdToken(args["serverClientId"] as? String ?? "", args["hashedNonce"] as? String ?? "", reply)
        case "clearSignInState":
            GIDSignIn.sharedInstance.signOut()  // Google's sign-in on this phone, the Drive permission's included
            reply.send(["status": "ok"])
        case "getDriveAccess":
            getDriveAccess(args["interactive"] as? Bool ?? false, args["accountEmail"] as? String ?? "", reply)
        case "clearDriveToken":
            clearDriveToken(args["accessToken"] as? String ?? "", reply)
        default:
            reply.send(failure("unknownMethod", "No method called \(call.method)"))
        }
    }

    /// Shows Google's sign-in and replies with the ID token. The nonce goes into the token, so Supabase can check that
    /// the token was made for this sign-in.
    private func getIdToken(_ serverClientId: String, _ hashedNonce: String, _ reply: OneReply) {
        if serverClientId.isEmpty {
            reply.send(failure("missingClientId", "No Google Web client ID was given"))
            return
        }
        if hashedNonce.isEmpty {
            reply.send(failure("missingNonce", "No nonce was given (it's required: replay protection)"))
            return
        }
        guard let clientId = iosClientId() else {
            reply.send(notSetUp())
            return
        }
        guard let screen = topScreen() else {
            reply.send(failure("noScreen", "No app screen to show Google's sign-in on"))
            return
        }
        guard let started = start(reply) else { return }
        let signIn = GIDSignIn.sharedInstance
        signIn.configuration = GIDConfiguration(clientID: clientId, serverClientID: serverClientId)
        signIn.signIn(withPresenting: screen, hint: nil, additionalScopes: nil, nonce: hashedNonce) { result, error in
            self.finish(started)
            if let error = error {
                reply.send(self.describe(error))
                return
            }
            guard let idToken = result?.user.idToken?.tokenString, !idToken.isEmpty else {
                reply.send(self.failure("noToken", "Google returned no ID token"))
                return
            }
            reply.send(["status": "ok", "idToken": idToken])
        }
    }

    /// A Drive access token limited to files this app creates (check 7, plan F14.1), from Google's sign-in kept on
    /// this phone. The first time, and whenever Google needs to ask again, it shows Google's screen if interactive,
    /// otherwise it replies "needsConsent". accountEmail: the account the app is signed in with. Empty = any.
    private func getDriveAccess(_ interactive: Bool, _ accountEmail: String, _ reply: OneReply) {
        guard iosClientId() != nil else {
            reply.send(notSetUp())
            return
        }
        if let user = GIDSignIn.sharedInstance.currentUser {
            driveAccess(user, interactive, accountEmail, reply)
            return
        }
        guard let started = start(reply) else { return }
        GIDSignIn.sharedInstance.restorePreviousSignIn { user, error in
            self.finish(started)
            if let user = user {
                self.driveAccess(user, interactive, accountEmail, reply)
            } else if let error = error, !self.needsNewSignIn(error) {
                reply.send(self.describe(error))  // say no internet: it's tried again next time
            } else {
                self.signInForDrive(interactive, accountEmail, reply)  // no Google sign-in kept on this phone
            }
        }
    }

    private func driveAccess(_ user: GIDGoogleUser, _ interactive: Bool, _ accountEmail: String, _ reply: OneReply) {
        if !sameAccount(user, accountEmail) {
            signInForDrive(interactive, accountEmail, reply)  // Google's sign-in here is another account than the app's
            return
        }
        guard user.grantedScopes?.contains(Self.driveFileScope) == true else {
            addDrive(user, interactive, reply)
            return
        }
        // Google's library only renews a token in its last minute, so a refused one still running needs a new sign-in.
        if user.accessToken.tokenString == refusedToken, let ends = user.accessToken.expirationDate,
           ends.timeIntervalSinceNow > 60 {
            signInForDrive(interactive, accountEmail, reply)
            return
        }
        user.refreshTokensIfNeeded { fresh, error in
            if let error = error {
                if self.needsNewSignIn(error) {
                    self.signInForDrive(interactive, accountEmail, reply)
                } else {
                    reply.send(self.describe(error))
                }
                return
            }
            reply.send(self.driveAnswer(fresh ?? user))
        }
    }

    /// Asks for the Drive permission on top of the sign-in Google's library already has.
    private func addDrive(_ user: GIDGoogleUser, _ interactive: Bool, _ reply: OneReply) {
        guard interactive else {
            reply.send(["status": "needsConsent"])
            return
        }
        guard let screen = topScreen() else {
            reply.send(failure("noScreen", "No app screen to show Google's permission screen on"))
            return
        }
        guard let started = start(reply) else { return }
        user.addScopes([Self.driveFileScope], presenting: screen) { result, error in
            self.finish(started)
            if let error = error {
                reply.send(self.describe(error))
                return
            }
            guard let user = result?.user else {
                reply.send(self.failure("noToken", "Google returned no access token"))
                return
            }
            reply.send(self.driveAnswer(user))
        }
    }

    /// Google's sign-in with the Drive permission, for the app's account (Google's screen suggests it).
    private func signInForDrive(_ interactive: Bool, _ accountEmail: String, _ reply: OneReply) {
        guard interactive else {
            reply.send(["status": "needsConsent"])
            return
        }
        guard let clientId = iosClientId() else {
            reply.send(notSetUp())
            return
        }
        guard let screen = topScreen() else {
            reply.send(failure("noScreen", "No app screen to show Google's permission screen on"))
            return
        }
        guard let started = start(reply) else { return }
        let signIn = GIDSignIn.sharedInstance
        signIn.configuration = GIDConfiguration(clientID: clientId)
        signIn.signIn(withPresenting: screen, hint: accountEmail.isEmpty ? nil : accountEmail,
                      additionalScopes: [Self.driveFileScope]) { result, error in
            self.finish(started)
            if let error = error {
                reply.send(self.describe(error))
                return
            }
            guard let user = result?.user else {
                reply.send(self.failure("noToken", "Google returned no access token"))
                return
            }
            if !self.sameAccount(user, accountEmail) {
                GIDSignIn.sharedInstance.signOut()  // keep nothing for an account the app doesn't use
                reply.send(self.failure("wrongAccount", "Google's permission was given for another account than the app's"))
                return
            }
            reply.send(self.driveAnswer(user))
        }
    }

    /// Pulls the access token out of Google's answer and checks the Drive permission is really in it.
    private func driveAnswer(_ user: GIDGoogleUser) -> [String: Any] {
        let accessToken = user.accessToken.tokenString
        let grantedScopes = user.grantedScopes ?? []
        if accessToken.isEmpty {
            return failure("noToken", "Google returned no access token")
        }
        if !grantedScopes.contains(Self.driveFileScope) {
            return failure("notGranted", "The Drive permission wasn't granted")
        }
        if accessToken == refusedToken {
            return failure("refusedToken", "Google gave back the token Drive refused")
        }
        refusedToken = nil
        return ["status": "ok", "accessToken": accessToken, "grantedScopes": grantedScopes]
    }

    /// Google's library can't drop a single token, so the refused one is remembered, and the next getDriveAccess gets
    /// a new one instead of the same refused token.
    private func clearDriveToken(_ accessToken: String, _ reply: OneReply) {
        if accessToken.isEmpty {
            reply.send(failure("missingToken", "No token was given"))
            return
        }
        refusedToken = accessToken
        reply.send(["status": "ok"])
    }

    /// The app's iOS client ID from Info.plist, only when its URL scheme (the ID backwards) is there too.
    private func iosClientId() -> String? {
        guard let clientId = Bundle.main.object(forInfoDictionaryKey: "GIDClientID") as? String,
              !clientId.isEmpty else { return nil }
        let scheme = clientId.components(separatedBy: ".").reversed().joined(separator: ".").lowercased()
        let urlTypes = Bundle.main.object(forInfoDictionaryKey: "CFBundleURLTypes") as? [[String: Any]] ?? []
        let schemes = urlTypes.flatMap { $0["CFBundleURLSchemes"] as? [String] ?? [] }.map { $0.lowercased() }
        return schemes.contains(scheme) ? clientId : nil
    }

    private func notSetUp() -> [String: Any] {
        return failure("notSetUp", "This build has no Google iOS client ID with its URL scheme in Info.plist")
    }

    private func sameAccount(_ user: GIDGoogleUser, _ accountEmail: String) -> Bool {
        return accountEmail.isEmpty || user.profile?.email.lowercased() == accountEmail.lowercased()
    }

    /// Nothing kept on this phone, a sign-in that ran out, or one Google took back: only a new sign-in helps.
    private func needsNewSignIn(_ error: Error) -> Bool {
        let problem = error as NSError
        if problem.domain == Self.googleErrors {
            return problem.code == -4 || problem.code == -11  // nothing in the Keychain, the refresh token ran out
        }
        return problem.domain == Self.tokenErrors && problem.code == -10  // invalid_grant
    }

    /// Google's library works on one request at a time and only answers the last one it was given, so a request made
    /// while another runs is answered "busy" instead of never. One left longer than Python waits counts as lost, so a
    /// lost answer can't block the button until the app restarts.
    private func start(_ reply: OneReply) -> Int? {
        if let current = busy, Date().timeIntervalSince(current.since) < Self.staleSeconds {
            reply.send(failure("busy", "Google's sign-in is still busy with an earlier request"))
            return nil
        }
        requests += 1
        busy = (requests, Date())
        return requests
    }

    private func finish(_ id: Int) {
        if busy?.id == id { busy = nil }
    }

    /// The screen on top, to show Google's sign-in over.
    private func topScreen() -> UIViewController? {
        let windows = UIApplication.shared.connectedScenes
            .compactMap { $0 as? UIWindowScene }
            .flatMap { $0.windows }
        var top = (windows.first { $0.isKeyWindow } ?? windows.first)?.rootViewController
        while let shown = top?.presentedViewController { top = shown }
        return top
    }

    /// Turns a Google error into a reply. "Cancelled" = closed by you. Messages never contain tokens.
    private func describe(_ error: Error) -> [String: Any] {
        let problem = error as NSError
        if problem.domain == Self.googleErrors && problem.code == -5 {
            return ["status": "cancelled"]
        }
        if problem.domain == Self.googleErrors && problem.code == -9 {
            return failure("wrongAccount", "Google's permission was given for another account than the app's")
        }
        return failure("\(problem.domain) \(problem.code)", problem.localizedDescription)
    }

    /// A failure reply in the shape Python expects.
    private func failure(_ errorType: String, _ message: String) -> [String: Any] {
        return ["status": "error", "errorType": errorType, "message": message]
    }
}

/// Answers a Flutter request exactly once: a second answer would crash the app, none would hang the button. Everything
/// here runs on the main thread.
private final class OneReply {
    private var result: FlutterResult?

    init(_ result: @escaping FlutterResult) {
        self.result = result
    }

    func send(_ answer: [String: Any]) {
        guard let result = result else { return }
        self.result = nil
        result(answer)
    }
}
