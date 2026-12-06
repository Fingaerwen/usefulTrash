# The iPhone half of healthConnect (IP1): steps and calories from Apple Health (HealthKit), only read, no extra pods.
Pod::Spec.new do |s|
  s.name             = 'health_connect'
  s.version          = '0.1.0'
  s.summary          = 'usefulTrash: steps and calories from Apple Health.'
  s.homepage         = 'https://github.com/Fingaerwen/usefulTrash'
  s.license          = { :type => 'None', :text => 'No license, all rights reserved.' }
  s.author           = { 'usefulTrash' => 'https://github.com/Fingaerwen/usefulTrash' }
  s.source           = { :path => '.' }
  s.source_files     = 'Classes/**/*.swift'
  s.dependency 'Flutter'
  s.frameworks       = 'HealthKit'
  s.platform         = :ios, '13.0'
  s.swift_version    = '5.0'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
