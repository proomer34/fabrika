// macOS Vision ile görüntüdeki insanları ve yüzleri bulur (ücretsiz, yerel).
// Kullanım: insan_bul kare1.jpg kare2.jpg ...  → JSON (koordinatlar 0-1, sol-üst köşe orijinli)
import Foundation
import Vision
import AppKit

func kutu(_ r: CGRect) -> [String: Double] {
    return ["x": Double(r.minX), "y": Double(1 - r.maxY), "w": Double(r.width), "h": Double(r.height)]
}

var sonuc: [[String: Any]] = []
for yol in CommandLine.arguments.dropFirst() {
    var kayit: [String: Any] = ["dosya": yol, "insanlar": [], "yuzler": []]
    guard let img = NSImage(contentsOfFile: yol),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        kayit["hata"] = "okunamadı"; sonuc.append(kayit); continue
    }
    let insan = VNDetectHumanRectanglesRequest()
    insan.upperBodyOnly = false
    let yuz = VNDetectFaceRectanglesRequest()
    let h = VNImageRequestHandler(cgImage: cg, options: [:])
    do {
        try h.perform([insan, yuz])
        kayit["insanlar"] = (insan.results ?? []).map { ["kutu": kutu($0.boundingBox), "guven": Double($0.confidence)] }
        kayit["yuzler"] = (yuz.results ?? []).map { ["kutu": kutu($0.boundingBox), "guven": Double($0.confidence)] }
    } catch { kayit["hata"] = "\(error)" }
    kayit["genislik"] = cg.width; kayit["yukseklik"] = cg.height
    sonuc.append(kayit)
}
let veri = try! JSONSerialization.data(withJSONObject: sonuc, options: [])
print(String(data: veri, encoding: .utf8)!)
