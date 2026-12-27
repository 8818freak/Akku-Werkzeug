// QR-Code in einem Bild mit macOS Vision dekodieren (nur für Tests).
// Decode a QR code in an image with macOS Vision (tests only).
// Aufruf / usage: swift qr_dekodieren.swift <bild.png>
// Ausgabe: payloadStringValue jedes gefundenen QR-Codes, eine Zeile je Code, als
// "QR:<Base64 von UTF-8>" – Vision schreibt selbst manchmal Meldungen auf stdout.
// Output: payloadStringValue of each QR code found, one line per code, as
// "QR:<base64 of UTF-8>" – Vision itself sometimes writes messages to stdout.
// Lizenz: GPL v2 oder später / License: GPL v2 or later
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count >= 2 else {
    FileHandle.standardError.write("Aufruf / usage: qr_dekodieren.swift <bild.png>\n".data(using: .utf8)!)
    exit(2)
}
let url = URL(fileURLWithPath: args[1])
let anfrage = VNDetectBarcodesRequest()       // Strichcode-Erkennung / barcode detection
anfrage.symbologies = [.qr]
// Mac-App 0.4.1: zweites Argument „datamatrix“ → DataMatrix lesen / second argument "datamatrix" → read DataMatrix
if args.count >= 3 && args[2] == "datamatrix" { anfrage.symbologies = [.dataMatrix] }
let handler = VNImageRequestHandler(url: url, options: [:])
do {
    try handler.perform([anfrage])
} catch {
    FileHandle.standardError.write("Fehler / error: \(error)\n".data(using: .utf8)!)
    exit(1)
}
let ergebnisse = anfrage.results ?? []
if ergebnisse.isEmpty { exit(3) }             // nichts gefunden / nothing found
for e in ergebnisse {
    if let text = e.payloadStringValue { print("QR:" + Data(text.utf8).base64EncodedString()) }
}
