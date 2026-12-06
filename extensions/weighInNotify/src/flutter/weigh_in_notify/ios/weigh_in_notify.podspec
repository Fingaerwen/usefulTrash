# The iPhone half of weighInNotify (IP1): local notifications through Apple's UserNotifications, no extra pods.
Pod::Spec.new do |s|
  s.name             = 'weigh_in_notify'
  s.version          = '0.1.0'
  s.summary          = 'usefulTrash: reminders and the rest alert on iPhone.'
  s.homepage         = 'https://github.com/Fingaerwen/usefulTrash'
  s.license          = { :type => 'None', :text => 'No license, all rights reserved.' }
  s.author           = { 'usefulTrash' => 'https://github.com/Fingaerwen/usefulTrash' }
  s.source           = { :path => '.' }
  s.source_files     = 'Classes/**/*.swift'
  s.dependency 'Flutter'
  s.platform         = :ios, '13.0'
  s.swift_version    = '5.0'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
