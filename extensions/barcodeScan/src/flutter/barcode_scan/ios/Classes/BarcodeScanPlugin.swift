import AVFoundation
import Flutter
import UIKit

/// The iPhone half of barcodeScan (IP1): "scanOpen" on the same channel as BarcodeScanPlugin.kt, with Apple's own
/// camera scanner (AVFoundation). The scanning happens on the phone, nothing goes over the network, and the iPhone
/// asks once for the camera (Ambrosia AM5.1). Answers are in the Kotlin's shape and format names, so Ambrosia can't
/// tell the two apart.
///
/// Every request gets exactly one reply, including "cancelled" and every error: Flet method calls have no default
/// timeout, so a missing reply would leave the scan button waiting forever.
public class BarcodeScanPlugin: NSObject, FlutterPlugin {
    private var pending: OneReply?

    public static func register(with registrar: FlutterPluginRegistrar) {
        let channel = FlutterMethodChannel(name: "io.github.fingaerwen/barcodeScan", // same name as in Dart
                                           binaryMessenger: registrar.messenger())
        registrar.addMethodCallDelegate(BarcodeScanPlugin(), channel: channel)
    }

    public func handle(_ call: FlutterMethodCall, result: @escaping FlutterResult) {
        let reply = OneReply(result)
        switch call.method {
        case "scanOpen":
            scanOpen(reply)
        default:
            reply.send(failure("unknownMethod", "No method called \(call.method)"))
        }
    }

    private func scanOpen(_ reply: OneReply) {
        // Only one scan at a time: an older request that never got its answer is answered now.
        pending?.send(failure("replaced", "A new scan started before this one finished"))
        pending = reply
        guard AVCaptureDevice.default(for: .video) != nil else {
            finish(reply, failure("noCamera", "This phone has no camera to scan with"))
            return
        }
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized:
            present(reply)
        case .notDetermined:
            AVCaptureDevice.requestAccess(for: .video) { granted in
                DispatchQueue.main.async {
                    if granted {
                        self.present(reply)
                    } else {
                        self.finish(reply, failure("noCamera", "The camera permission was refused"))
                    }
                }
            }
        default:
            finish(reply, failure("noCamera", "The camera permission was refused"))
        }
    }

    /// The scanner screen, on top of whatever the app shows.
    private func present(_ reply: OneReply) {
        guard let top = topScreen() else {
            finish(reply, failure("noScreen", "No app screen to open the scanner on"))
            return
        }
        let scanner = ScannerScreen()
        scanner.modalPresentationStyle = .fullScreen // no swipe down: Cancel is the way out, so it always answers
        scanner.done = { answer in self.finish(reply, answer) }
        top.present(scanner, animated: true)
    }

    private func finish(_ reply: OneReply, _ answer: [String: Any]) {
        reply.send(answer)
        if pending === reply { pending = nil }
    }

    private func topScreen() -> UIViewController? {
        let windows = UIApplication.shared.connectedScenes
            .compactMap { $0 as? UIWindowScene }
            .flatMap { $0.windows }
        var top = (windows.first { $0.isKeyWindow } ?? windows.first)?.rootViewController
        while let shown = top?.presentedViewController { top = shown }
        return top
    }
}

/// A failure reply in the shape Python expects.
private func failure(_ errorType: String, _ message: String) -> [String: Any] {
    return ["status": "error", "errorType": errorType, "message": message]
}

/// Answers a Flutter request exactly once: a second answer would crash the app, none would hang the button.
private final class OneReply {
    private let result: FlutterResult
    private var answered = false

    init(_ result: @escaping FlutterResult) { self.result = result }

    func send(_ value: Any?) {
        guard !answered else { return }
        answered = true
        result(value)
    }
}

/// The camera on the whole screen, a frame to hold the barcode in, the hint and Cancel. The first food barcode it
/// sees is the answer.
private final class ScannerScreen: UIViewController, AVCaptureMetadataOutputObjectsDelegate {
    var done: (([String: Any]) -> Void)?

    private let session = AVCaptureSession()
    private let sessionQueue = DispatchQueue(label: "io.github.fingaerwen.barcodeScan.camera")
    private var preview: AVCaptureVideoPreviewLayer?
    private let frameBox = UIView()
    private var problem: [String: Any]?
    private var answered = false

    /// The food barcodes ZXing looks for on Android (PRODUCT_CODE_TYPES), as Apple names them.
    private var foodTypes: [AVMetadataObject.ObjectType] {
        var types: [AVMetadataObject.ObjectType] = [.ean13, .ean8, .upce]
        if #available(iOS 15.4, *) { types.append(.gs1DataBar) }
        return types
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black
        guard let camera = AVCaptureDevice.default(for: .video),
              let input = try? AVCaptureDeviceInput(device: camera),
              session.canAddInput(input) else {
            problem = failure("cameraFailed", "The camera couldn't start")
            return
        }
        session.addInput(input)
        let output = AVCaptureMetadataOutput()
        guard session.canAddOutput(output) else {
            problem = failure("cameraFailed", "The camera couldn't start")
            return
        }
        session.addOutput(output)
        output.setMetadataObjectsDelegate(self, queue: .main)
        output.metadataObjectTypes = foodTypes.filter { output.availableMetadataObjectTypes.contains($0) }

        let preview = AVCaptureVideoPreviewLayer(session: session)
        preview.videoGravity = .resizeAspectFill
        view.layer.addSublayer(preview)
        self.preview = preview

        frameBox.layer.borderColor = UIColor.white.cgColor
        frameBox.layer.borderWidth = 2
        frameBox.layer.cornerRadius = 12
        view.addSubview(frameBox)

        let hint = UILabel()
        hint.text = "Hold the barcode inside the frame"
        hint.textColor = .white
        hint.font = .preferredFont(forTextStyle: .body)
        hint.textAlignment = .center
        hint.numberOfLines = 0
        hint.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(hint)

        let cancel = UIButton(type: .system)
        cancel.setTitle("Cancel", for: .normal)
        cancel.setTitleColor(.white, for: .normal)
        cancel.titleLabel?.font = .preferredFont(forTextStyle: .headline)
        cancel.addTarget(self, action: #selector(cancelTapped), for: .touchUpInside)
        cancel.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(cancel)

        NSLayoutConstraint.activate([
            hint.leadingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.leadingAnchor, constant: 24),
            hint.trailingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.trailingAnchor, constant: -24),
            hint.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 24),
            cancel.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            cancel.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -24),
        ])
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        preview?.frame = view.bounds
        let width = min(view.bounds.width - 48, 360)
        frameBox.frame = CGRect(x: (view.bounds.width - width) / 2, y: view.bounds.midY - width * 0.3,
                                width: width, height: width * 0.6)
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        if let problem = problem {
            answer(problem)
            return
        }
        sessionQueue.async { self.session.startRunning() }
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        sessionQueue.async { self.session.stopRunning() }
    }

    func metadataOutput(_ output: AVCaptureMetadataOutput, didOutput metadataObjects: [AVMetadataObject],
                        from connection: AVCaptureConnection) {
        guard !answered else { return }
        for object in metadataObjects {
            guard let code = object as? AVMetadataMachineReadableCodeObject,
                  let value = code.stringValue, !value.isEmpty else { continue }
            let (barcode, format) = asZxing(value, code.type)
            answer(["status": "ok", "barcode": barcode, "format": format])
            return
        }
    }

    /// Apple reads a UPC-A as an EAN-13 with a 0 in front. ZXing on Android gives the 12 digits as UPC_A, so the same
    /// pack has the same barcode on both phones (your own foods are found by it).
    private func asZxing(_ value: String, _ type: AVMetadataObject.ObjectType) -> (String, String) {
        switch type {
        case .ean13 where value.count == 13 && value.hasPrefix("0"):
            return (String(value.dropFirst()), "UPC_A")
        case .ean13:
            return (value, "EAN_13")
        case .ean8:
            return (value, "EAN_8")
        case .upce:
            return (value, "UPC_E")
        default:
            // GS1 DataBar: its GTIN-14 after the (01) in front, as ZXing gives it.
            let digits = value.filter { $0.isNumber }
            let gtin = digits.count == 16 && digits.hasPrefix("01") ? String(digits.dropFirst(2)) : digits
            return (gtin, "RSS_14")
        }
    }

    @objc private func cancelTapped() {
        answer(["status": "cancelled"])
    }

    private func answer(_ value: [String: Any]) {
        guard !answered else { return }
        answered = true
        sessionQueue.async { self.session.stopRunning() }
        dismiss(animated: true) { self.done?(value) }
    }
}
