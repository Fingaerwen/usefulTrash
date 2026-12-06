# The iPhone half of nativeGoogleSignIn (IP1): Google's own iOS sign-in, one version exactly (IP2.5).
Pod::Spec.new do |s|
  s.name             = 'native_google_sign_in'
  s.version          = '0.1.0'
  s.summary          = 'usefulTrash: Google sign-in and the Drive permission on iPhone.'
  s.homepage         = 'https://github.com/Fingaerwen/usefulTrash'
  s.license          = { :type => 'None', :text => 'No license, all rights reserved.' }
  s.author           = { 'usefulTrash' => 'https://github.com/Fingaerwen/usefulTrash' }
  s.source           = { :path => '.' }
  s.source_files     = 'Classes/**/*.swift'
  s.dependency 'Flutter'
  # The newest that runs on iOS 13 like the app (10 needs iOS 15). CocoaPods has been read-only since 2 Dec 2026, so
  # the versions of what it brings along can't change anymore either.
  s.dependency 'GoogleSignIn', '9.2.0'
  s.static_framework = true  # built the way Flutter's own Google sign-in plugin is
  s.platform         = :ios, '13.0'
  s.swift_version    = '5.0'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
