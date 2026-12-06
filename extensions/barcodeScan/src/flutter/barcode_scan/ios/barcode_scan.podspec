# The iPhone half of barcodeScan (IP1): Apple's own camera scanner (AVFoundation), no extra pods.
Pod::Spec.new do |s|
  s.name             = 'barcode_scan'
  s.version          = '0.1.0'
  s.summary          = 'usefulTrash: food barcodes with the iPhone camera.'
  s.homepage         = 'https://github.com/Fingaerwen/usefulTrash'
  s.license          = { :type => 'None', :text => 'No license, all rights reserved.' }
  s.author           = { 'usefulTrash' => 'https://github.com/Fingaerwen/usefulTrash' }
  s.source           = { :path => '.' }
  s.source_files     = 'Classes/**/*.swift'
  s.dependency 'Flutter'
  s.frameworks       = 'AVFoundation'
  s.platform         = :ios, '13.0'
  s.swift_version    = '5.0'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
