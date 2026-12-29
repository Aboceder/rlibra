import AppKit
import Foundation

struct IconSpec: Codable {
    let name: String
    let emoji: String
    let bg: String
}

let env = ProcessInfo.processInfo.environment
guard let specPath = env["RLIBRA_ICON_SPEC"], let outPath = env["RLIBRA_ICON_OUT"] else {
    fputs("RLIBRA_ICON_SPEC / RLIBRA_ICON_OUT not set\n", stderr)
    exit(2)
}

let specURL = URL(fileURLWithPath: specPath)
let outDir = URL(fileURLWithPath: outPath)
let specs = try JSONDecoder().decode([IconSpec].self, from: Data(contentsOf: specURL))
try FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)

func colorFromHex(_ hex: String) -> NSColor {
    let cleaned = hex.trimmingCharacters(in: CharacterSet(charactersIn: "# "))
    var value: UInt64 = 0
    Scanner(string: cleaned).scanHexInt64(&value)
    return NSColor(
        srgbRed: CGFloat((value >> 16) & 0xFF) / 255.0,
        green: CGFloat((value >> 8) & 0xFF) / 255.0,
        blue: CGFloat(value & 0xFF) / 255.0,
        alpha: 1.0
    )
}

for spec in specs {
    let canvas: CGFloat = 128
    let image = NSImage(size: NSSize(width: canvas, height: canvas))
    image.lockFocus()
    NSGraphicsContext.current?.imageInterpolation = .high

    let rect = NSRect(x: 6, y: 6, width: 116, height: 116)
    let path = NSBezierPath(roundedRect: rect, xRadius: 28, yRadius: 28)
    colorFromHex(spec.bg).setFill()
    path.fill()

    let font = NSFont(name: "Apple Color Emoji", size: 64) ?? NSFont.systemFont(ofSize: 64)
    let paragraph = NSMutableParagraphStyle()
    paragraph.alignment = .center
    let attributed = NSAttributedString(
        string: spec.emoji,
        attributes: [.font: font, .paragraphStyle: paragraph]
    )
    let bounds = attributed.boundingRect(
        with: NSSize(width: canvas, height: canvas),
        options: [.usesLineFragmentOrigin, .usesFontLeading]
    )
    let drawRect = NSRect(
        x: (canvas - bounds.width) / 2.0,
        y: (canvas - bounds.height) / 2.0,
        width: bounds.width,
        height: bounds.height
    )
    attributed.draw(with: drawRect, options: [.usesLineFragmentOrigin, .usesFontLeading])
    image.unlockFocus()

    if let tiff = image.tiffRepresentation,
       let rep = NSBitmapImageRep(data: tiff),
       let png = rep.representation(using: .png, properties: [:]) {
        try png.write(to: outDir.appendingPathComponent(spec.name))
    }
}