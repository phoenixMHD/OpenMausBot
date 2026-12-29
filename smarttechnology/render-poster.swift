import AppKit
import ImageIO
import UniformTypeIdentifiers

func image(_ path: String) throws -> CGImage {
    guard let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
          let width = properties[kCGImagePropertyPixelWidth] as? Int, let height = properties[kCGImagePropertyPixelHeight] as? Int,
          width > 0, height > 0, width <= 8192, height <= 8192, width * height <= 20_000_000,
          let result = CGImageSourceCreateImageAtIndex(source, 0, nil) else { throw NSError(domain: "Invalid or oversized poster input", code: 1) }
    return result
}

func verifyCutout(_ product: CGImage) throws -> Double {
    let width = product.width, height = product.height
    var pixels = [UInt8](repeating: 0, count: width * height * 4)
    let fraction = pixels.withUnsafeMutableBytes { bytes -> Double in
        guard let context = CGContext(data: bytes.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue) else { return 0 }
        context.draw(product, in: CGRect(x: 0, y: 0, width: width, height: height))
        let data = bytes.bindMemory(to: UInt8.self)
        var transparent = 0, foreground = 0, transparentBorder = 0, border = 0
        for y in 0..<height {
            for x in 0..<width {
                let alpha = data[(y * width + x) * 4 + 3]
                if alpha <= 8 { transparent += 1 }
                if alpha >= 247 { foreground += 1 }
                if x == 0 || y == 0 || x == width - 1 || y == height - 1 {
                    border += 1
                    if alpha <= 8 { transparentBorder += 1 }
                }
            }
        }
        guard foreground > 0, transparentBorder * 2 >= border else { return 0 }
        return Double(transparent) / Double(width * height)
    }
    guard fraction >= 0.02 else { throw NSError(domain: "Product background removal is required: opaque photographs and white rectangular backdrops are rejected", code: 1, userInfo: [NSLocalizedDescriptionKey: "Product background removal is required: opaque photographs and white rectangular backdrops are rejected"]) }
    return fraction
}

func text(_ value: String, _ rect: CGRect, _ size: CGFloat, _ bold: Bool = false) throws {
    let paragraph = NSMutableParagraphStyle()
    paragraph.alignment = .center
    paragraph.baseWritingDirection = .natural
    let arabic = value.unicodeScalars.contains { (0x0600...0x06ff).contains($0.value) }
    var pointSize = size
    var styled: NSMutableAttributedString!
    repeat {
        let font = arabic ? (NSFont(name: bold ? "GeezaPro-Bold" : "GeezaPro", size: pointSize) ?? NSFont.systemFont(ofSize: pointSize)) : NSFont.systemFont(ofSize: pointSize, weight: bold ? .semibold : .regular)
        styled = NSMutableAttributedString(string: value, attributes: [.font: font, .foregroundColor: NSColor.white, .paragraphStyle: paragraph])
        let units = try NSRegularExpression(pattern: "[0-9]+(?:[,.][0-9]+)*(?:\\s*(?:GB|TB))?")
        for match in units.matches(in: value, range: NSRange(value.startIndex..., in: value)) {
            styled.addAttribute(.writingDirection, value: [NSNumber(value: NSWritingDirection.leftToRight.rawValue | NSWritingDirectionFormatType.override.rawValue)], range: match.range)
        }
        if styled.size().width <= rect.width && styled.size().height <= rect.height { break }
        pointSize -= 2
    } while pointSize >= 24
    guard styled.size().width <= rect.width && styled.size().height <= rect.height else { throw NSError(domain: "Shorten the poster text to fit", code: 1) }
    styled.draw(in: rect)
}

do {
    guard CommandLine.arguments.count == 6 else { throw NSError(domain: "Use BACKGROUND CUTOUT LOGO PLAN OUTPUT", code: 1) }
    let background = try image(CommandLine.arguments[1]), product = try image(CommandLine.arguments[2]), logo = try image(CommandLine.arguments[3])
    let transparentFraction = try verifyCutout(product)
    let data = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[4]))
    guard data.count <= 16384, let plan = try JSONSerialization.jsonObject(with: data) as? [String: Any],
          let headline = plan["headline"] as? String, let subline = plan["subline"] as? String,
          let specs = plan["specifications"] as? [[String: String]], (plan["presentation"] as? String == "electronics" ? (0...3).contains(specs.count) : [2, 3].contains(specs.count)),
          let price = plan["price"] as? [String: Any],
          let cta = plan["cta"] as? String else { throw NSError(domain: "Invalid poster plan", code: 1) }
    let manualQuote = price["mode"] as? String == "manual_quote"
    let number = Decimal(string: price["amount"] as? String ?? "")
    guard manualQuote ? (price["amount"] == nil && price["batch_only"] is Bool && price["delivery_included"] as? Bool == false) : number != nil else { throw NSError(domain: "Invalid price", code: 1) }
    let output = CommandLine.arguments[5]
    guard !FileManager.default.fileExists(atPath: output),
          let context = CGContext(data: nil, width: 1080, height: 1350, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { throw NSError(domain: "Use a new output path", code: 1) }
    let presentation = plan["presentation"] as? String ?? "studio"
    guard ["studio", "catalogue", "electronics"].contains(presentation) else { throw NSError(domain: "Invalid presentation", code: 1) }
    let stage = presentation == "catalogue" ? background.cropping(to: CGRect(x: 0, y: 0, width: background.width, height: max(1, background.height / 2))) ?? background : background
    let scale = max(1080 / CGFloat(stage.width), 1350 / CGFloat(stage.height))
    context.interpolationQuality = .high
    context.draw(stage, in: CGRect(x: (1080 - CGFloat(stage.width) * scale) / 2, y: (1350 - CGFloat(stage.height) * scale) / 2, width: CGFloat(stage.width) * scale, height: CGFloat(stage.height) * scale))
    let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: [CGColor(gray: 0.015, alpha: 0.88), CGColor(gray: 0.015, alpha: 0)] as CFArray, locations: [0, 1])!
    context.drawLinearGradient(gradient, start: CGPoint(x: 0, y: 0), end: CGPoint(x: 0, y: 390), options: [])
    context.drawLinearGradient(gradient, start: CGPoint(x: 0, y: 1350), end: CGPoint(x: 0, y: 970), options: [])
    let productScale = min(940 / CGFloat(product.width), 460 / CGFloat(product.height))
    let rect = CGRect(x: (1080 - CGFloat(product.width) * productScale) / 2, y: 450, width: CGFloat(product.width) * productScale, height: CGFloat(product.height) * productScale)
    if presentation != "catalogue" {
        context.saveGState()
        context.setShadow(offset: .zero, blur: 25, color: CGColor(gray: 0, alpha: 0.6))
        context.setFillColor(CGColor(gray: 0, alpha: 0.2))
        context.fillEllipse(in: CGRect(x: rect.minX + 20, y: rect.minY - 12, width: rect.width - 40, height: 25))
        context.restoreGState()
    }
    context.draw(product, in: rect)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
    try text(headline, CGRect(x: 65, y: 1140, width: 950, height: 110), 80, true)
    try text(subline, CGRect(x: 90, y: 1080, width: 900, height: 45), 26)
    let boxWidth = (950 - CGFloat(specs.count - 1) * 25) / CGFloat(max(1, specs.count))
    for (index, spec) in specs.enumerated() {
        let x = 65 + CGFloat(index) * (boxWidth + 25)
        let box = NSBezierPath(roundedRect: CGRect(x: x, y: 925, width: boxWidth, height: 125), xRadius: 20, yRadius: 20)
        NSColor(calibratedWhite: 0.08, alpha: 0.62).setFill(); box.fill()
        (presentation == "electronics" ? NSColor(calibratedRed: 0.1, green: 0.95, blue: 0.85, alpha: 0.7) : NSColor(calibratedRed: 0.77, green: 0.63, blue: 1, alpha: 0.6)).setStroke(); box.lineWidth = 1.5; box.stroke()
        try text(spec["label"] ?? "", CGRect(x: x + 15, y: 990, width: boxWidth - 30, height: 45), 30)
        try text(spec["value"] ?? "", CGRect(x: x + 15, y: 937, width: boxWidth - 30, height: 55), 40, true)
    }
    let formatter = NumberFormatter(); formatter.locale = Locale(identifier: "en_US"); formatter.numberStyle = .decimal; formatter.maximumFractionDigits = 0
    let displayed = manualQuote ? (price["batch_only"] as? Bool == true ? "تەنها فرۆشتن بە کۆمەڵ" : "بۆ نرخ پەیوەندیمان پێوە بکەن") : formatter.string(from: NSDecimalNumber(decimal: number!))! + " دینار"
    try text(displayed, CGRect(x: 85, y: 160, width: 760, height: 90), manualQuote ? 43 : 63, true)
    try text(price["delivery_included"] as? Bool == true ? "گەیاندن لەخۆ دەگرێت" : "نرخی گەیاندن بە جیا دیاری دەکرێت", CGRect(x: 85, y: 113, width: 760, height: 48), 31)
    try text(cta, CGRect(x: 85, y: 54, width: 760, height: 55), 35, true)
    let brandPlate = NSBezierPath(roundedRect: CGRect(x: 860, y: 55, width: 180, height: 180), xRadius: 22, yRadius: 22)
    NSColor(calibratedWhite: 0.015, alpha: 0.94).setFill(); brandPlate.fill()
    try text("SmartTechnology", CGRect(x: 865, y: 67, width: 170, height: 28), 20)
    NSGraphicsContext.restoreGraphicsState()
    let logoScale = min(120 / CGFloat(logo.width), 120 / CGFloat(logo.height))
    context.draw(logo, in: CGRect(x: 890, y: 90, width: CGFloat(logo.width) * logoScale, height: CGFloat(logo.height) * logoScale))
    let format = plan["format"] as? String ?? "feed"
    guard ["feed", "story"].contains(format), var result = context.makeImage() else { throw NSError(domain: "Invalid poster format", code: 1) }
    let height = format == "story" ? 1920 : 1350
    if format == "story" {
        guard let story = CGContext(data: nil, width: 1080, height: height, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { throw NSError(domain: "Story could not be composed", code: 1) }
        let surround = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: [CGColor(red: 0.045, green: 0.03, blue: 0.07, alpha: 1), CGColor(red: 0.12, green: 0.07, blue: 0.18, alpha: 1), CGColor(red: 0.045, green: 0.03, blue: 0.07, alpha: 1)] as CFArray, locations: [0, 0.5, 1])!
        story.drawLinearGradient(surround, start: .zero, end: CGPoint(x: 0, y: height), options: [])
        story.draw(result, in: CGRect(x: 0, y: 285, width: 1080, height: 1350))
        guard let image = story.makeImage() else { throw NSError(domain: "Story could not be composed", code: 1) }
        result = image
    }
    guard let destination = CGImageDestinationCreateWithURL(URL(fileURLWithPath: output) as CFURL, UTType.png.identifier as CFString, 1, nil) else { throw NSError(domain: "Poster could not be saved", code: 1) }
    CGImageDestinationAddImage(destination, result, nil)
    guard CGImageDestinationFinalize(destination) else { throw NSError(domain: "Poster could not be saved", code: 1) }
    print(String(data: try JSONSerialization.data(withJSONObject: ["path": output, "background_removed": true, "transparent_fraction": transparentFraction, "presentation": presentation, "width": 1080, "height": height, "safe_area_top": format == "story" ? 285 : 0, "safe_area_bottom": format == "story" ? 285 : 0, "requires_visual_review": true]), encoding: .utf8)!)
} catch {
    FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8)); exit(1)
}
