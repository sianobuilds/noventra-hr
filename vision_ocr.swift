import Foundation
import Vision
import Darwin

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

guard CommandLine.arguments.count == 2 else { fail("Usage: vision_ocr.swift IMAGE") }
if #available(macOS 10.15, *) {
    do {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        if let latest = VNRecognizeTextRequest.supportedRevisions.last { request.revision = latest }
        let supported = try VNRecognizeTextRequest.supportedRecognitionLanguages(for: .accurate, revision: request.revision)
        guard let korean = supported.first(where: { $0.hasPrefix("ko") }) else { fail("KOREAN_UNAVAILABLE") }
        var langs = [korean]
        if let english = supported.first(where: { $0.hasPrefix("en") }) { langs.append(english) }
        request.recognitionLanguages = langs
        request.usesLanguageCorrection = true
        let handler = VNImageRequestHandler(url: URL(fileURLWithPath: CommandLine.arguments[1]), options: [:])
        try handler.perform([request])
        for observation in request.results ?? [] {
            if let candidate = observation.topCandidates(1).first { print(candidate.string) }
        }
    } catch { fail(String(describing: error)) }
} else { fail("macOS 10.15 or newer required") }
