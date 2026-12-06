import 'package:flet/flet.dart';
import 'package:flutter/services.dart';

/// Receives method calls from Python and forwards them unchanged to the Kotlin plugin (or the Swift one on an iPhone).
/// Nothing is logged here: "save" carries the secret, and "load" returns it.
class SecureStoreService extends FletService {
  SecureStoreService({required super.control});

  // Channel name must match SecureStorePlugin.kt and SecureStorePlugin.swift.
  static const _channel = MethodChannel('io.github.fingaerwen/secureStore');

  @override
  void init() {
    super.init();
    control.addInvokeMethodListener(_invokeMethod);
  }

  /// Passes the call (name + arguments) to the phone and returns its answer to Python.
  Future<dynamic> _invokeMethod(String name, dynamic args) async {
    return await _channel.invokeMethod(name, args);
  }

  @override
  void dispose() {
    control.removeInvokeMethodListener(_invokeMethod);
    super.dispose();
  }
}
