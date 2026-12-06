# The iPhone half of secureStore (IP1): small secrets in the iPhone's Keychain, this device only, no extra pods.
Pod::Spec.new do |s|
  s.name             = 'secure_store'
  s.version          = '0.1.0'
  s.summary          = 'usefulTrash: small secrets kept in the iPhone Keychain.'
  s.homepage         = 'https://github.com/Fingaerwen/usefulTrash'
  s.license          = { :type => 'None', :text => 'No license, all rights reserved.' }
  s.author           = { 'usefulTrash' => 'https://github.com/Fingaerwen/usefulTrash' }
  s.source           = { :path => '.' }
  s.source_files     = 'Classes/**/*.swift'
  s.dependency 'Flutter'
  s.frameworks       = 'Security'
  s.platform         = :ios, '13.0'
  s.swift_version    = '5.0'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
