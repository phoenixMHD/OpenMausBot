import AppKit
import ImageIO
import UniformTypeIdentifiers

func line(_ text: String, rect: CGRect, size: CGFloat, bold: Bool) throws {
    let paragraph = NSMutableParagraphStyle()
    paragraph.alignment = .center
    paragraph.baseWritingDirection = .natural
    let arabic = text.unicodeScalars.contains { (0x0600...0x06ff).contains($0.value) }
    var pointSize = size
    var styled: NSMutableAttributedString!
    repeat {
        let font = arabic ? (NSFont(name: bold ? "GeezaPro-Bold" : "GeezaPro", size: pointSize) ?? NSFont.systemFont(ofSize: pointSize)) : NSFont.systemFont(ofSize: pointSize, weight: bold ? .semibold : .regular)
        styled = NSMutableAttributedString(string: text, attributes: [.font: font, .foregroundColor: NSColor.white, .paragraphStyle: paragraph])
        let units = try NSRegularExpression(pattern: "\\b[0-9]+(?:\\.[0-9]+)?\\s*(?:GB|TB)\\b")
        for match in units.matches(in: text, range: NSRange(text.startIndex..., in: text)) {
            styled.addAttribute(.writingDirection, value: [NSNumber(value: NSWritingDirection.leftToRight.rawValue | NSWritingDirectionFormatType.override.rawValue)], range: match.range)
        }
        if styled.size().width <= rect.width { break }
        pointSize -= 2
    } while pointSize >= 30
    guard styled.size().width <= rect.width else { throw NSError(domain: "Shorten the video text to fit", code: 1) }
    styled.draw(in: rect)
}

do {
    guard CommandLine.arguments.count == 3 else { throw NSError(domain: "Usage: render-cards PLAN.json OUTPUT_DIRECTORY", code: 1) }
    let data = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1]))
    guard data.count <= 32768, let plan = try JSONSerialization.jsonObject(with: data) as? [String: Any], let scenes = plan["scenes"] as? [[String: Any]], scenes.count == 3 else { throw NSError(domain: "Invalid bounded storyboard", code: 1) }
    var paths: [String] = []
    let motion = plan["style"] as? String == "motion_graphics"
    for (index, scene) in scenes.enumerated() {
        guard let headline = scene["headline"] as? String, let subline = scene["subline"] as? String, !headline.isEmpty, headline.count <= 120, subline.count <= 120 else { throw NSError(domain: "Invalid video text", code: 1) }
        guard let context = CGContext(data: nil, width: 1080, height: 1920, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { throw NSError(domain: "Cannot create video card", code: 1) }
        context.clear(CGRect(x: 0, y: 0, width: 1080, height: 1920))
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
        if motion {
            let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: [CGColor(gray: 0, alpha: 0.75), CGColor(gray: 0, alpha: 0)] as CFArray, locations: [0, 1])!
            context.drawLinearGradient(gradient, start: CGPoint(x: 0, y: 1920), end: CGPoint(x: 0, y: 1000), options: [])
            NSColor(calibratedRed: 0.36, green: 0.90, blue: 0.92, alpha: 1).setFill()
            NSBezierPath(rect: NSRect(x: 480, y: 1640, width: 120, height: 5)).fill()
            try line(String(format: "%02d / 03", index + 1), rect: CGRect(x: 90, y: 1670, width: 900, height: 50), size: 24, bold: false)
            try line(headline, rect: CGRect(x: 80, y: 1440, width: 920, height: 140), size: 82, bold: true)
            try line(subline, rect: CGRect(x: 100, y: 1330, width: 880, height: 85), size: 40, bold: false)
            NSColor(calibratedRed: 0.36, green: 0.90, blue: 0.92, alpha: 0.5).setStroke()
            let stage = NSBezierPath(ovalIn: CGRect(x: 200, y: 350, width: 680, height: 100))
            stage.lineWidth = 2
            stage.stroke()
        } else {
            let panel = NSBezierPath(roundedRect: NSRect(x: 70, y: 1470, width: 940, height: 300), xRadius: 24, yRadius: 24)
            NSColor(calibratedWhite: 0.04, alpha: 0.75).setFill()
            panel.fill()
            NSColor(calibratedWhite: 1, alpha: 0.18).setStroke()
            panel.lineWidth = 1
            panel.stroke()
            try line(headline, rect: CGRect(x: 110, y: 1605, width: 860, height: 115), size: 64, bold: true)
            try line(subline, rect: CGRect(x: 110, y: 1505, width: 860, height: 85), size: 44, bold: false)
        }
        NSGraphicsContext.restoreGraphicsState()
        guard let image = context.makeImage() else { throw NSError(domain: "Could not render title card", code: 1) }
        let path = (CommandLine.arguments[2] as NSString).appendingPathComponent("\(index).png")
        guard !FileManager.default.fileExists(atPath: path), let destination = CGImageDestinationCreateWithURL(URL(fileURLWithPath: path) as CFURL, UTType.png.identifier as CFString, 1, nil) else { throw NSError(domain: "Use new title-card paths", code: 1) }
        CGImageDestinationAddImage(destination, image, nil)
        guard CGImageDestinationFinalize(destination) else { throw NSError(domain: "Could not save title card", code: 1) }
        paths.append(path)
    }
    print(String(data: try JSONSerialization.data(withJSONObject: ["cards": paths]), encoding: .utf8)!)
} catch {
    FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
    exit(1)
}
