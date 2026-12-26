import AppKit
import CoreImage
import Vision
import ImageIO
import UniformTypeIdentifiers

func image(_ path: String) throws -> CGImage {
    guard let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil), let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any], let width = properties[kCGImagePropertyPixelWidth] as? Int, let height = properties[kCGImagePropertyPixelHeight] as? Int, width > 0, height > 0, width <= 8192, height <= 8192, width * height <= 20_000_000 else { throw NSError(domain: "Invalid or oversized product image", code: 1) }
    guard let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { throw NSError(domain: "Invalid product image", code: 1) }
    return image
}

func save(_ image: CGImage, _ path: String) throws {
    guard !FileManager.default.fileExists(atPath: path), let destination = CGImageDestinationCreateWithURL(URL(fileURLWithPath: path) as CFURL, UTType.png.identifier as CFString, 1, nil) else { throw NSError(domain: "Use a new PNG output path", code: 1) }
    CGImageDestinationAddImage(destination, image, nil)
    guard CGImageDestinationFinalize(destination) else { throw NSError(domain: "PNG could not be saved", code: 1) }
}

func whiteCatalogueCutout(_ source: CGImage, protecting foreground: CGImage? = nil) -> CGImage? {
    let width = source.width, height = source.height
    guard width >= 30, height >= 30 else { return nil }
    var protectedPixels = [UInt8]()
    if let foreground {
        guard foreground.width == width, foreground.height == height else { return nil }
        protectedPixels = [UInt8](repeating: 0, count: width * height * 4)
        protectedPixels.withUnsafeMutableBytes { bytes in
            if let context = CGContext(data: bytes.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                    space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue) {
                context.draw(foreground, in: CGRect(x: 0, y: 0, width: width, height: height))
            }
        }
    }
    func protected(_ index: Int) -> Bool { !protectedPixels.isEmpty && protectedPixels[index * 4 + 3] >= 247 }
    var pixels = [UInt8](repeating: 0, count: width * height * 4)
    return pixels.withUnsafeMutableBytes { bytes in
        guard let context = CGContext(data: bytes.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue) else { return nil }
        context.draw(source, in: CGRect(x: 0, y: 0, width: width, height: height))
        let data = bytes.bindMemory(to: UInt8.self)
        func white(_ index: Int, minimum: UInt8 = 246, spread: Int = 6) -> Bool {
            let offset = index * 4
            let channels = [data[offset], data[offset + 1], data[offset + 2]]
            return channels.min()! >= minimum && Int(channels.max()!) - Int(channels.min()!) <= spread
        }
        let border = Array(0..<width) + Array((height - 1) * width..<height * width)
            + (1..<(height - 1)).flatMap { [$0 * width, $0 * width + width - 1] }
        guard border.filter({ white($0) }).count * 100 >= border.count * 95 else { return nil }
        var queue = [Int32]()
        func add(_ index: Int, minimum: UInt8 = 246, spread: Int = 6) {
            if data[index * 4 + 3] > 0 && white(index, minimum: minimum, spread: spread) && !protected(index) {
                data[index * 4 + 3] = 0
                queue.append(Int32(index))
            }
        }
        for index in border { add(index) }
        var next = 0
        while next < queue.count {
            let index = Int(queue[next]); next += 1
            if index % width > 0 { add(index - 1) }
            if index % width + 1 < width { add(index + 1) }
            if index >= width { add(index - width) }
            if index + width < width * height { add(index + width) }
        }
        next = 0
        while next < queue.count {
            let index = Int(queue[next]); next += 1
            let x = index % width, y = index / width
            for (nx, ny) in [(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)] where nx >= 0 && nx < width && ny >= 0 && ny < height {
                let neighbour = ny * width + nx
                if data[neighbour * 4 + 3] == 0 || !white(neighbour, minimum: 242, spread: 12) { continue }
                let patch = (max(0, ny - 1)...min(height - 1, ny + 1)).allSatisfy { py in
                    (max(0, nx - 1)...min(width - 1, nx + 1)).allSatisfy { px in white(py * width + px, minimum: 242, spread: 12) }
                }
                if patch { add(neighbour, minimum: 242, spread: 12) }
            }
        }
        var frontier = Set<Int>()
        for item in queue {
            let index = Int(item), x = index % width, y = index / width
            for ny in max(0, y - 1)...min(height - 1, y + 1) {
                for nx in max(0, x - 1)...min(width - 1, x + 1) {
                    let neighbour = ny * width + nx
                    if data[neighbour * 4 + 3] == 255 && white(neighbour, minimum: 200, spread: 32) { frontier.insert(neighbour) }
                }
            }
        }
        for item in queue {
            let offset = Int(item) * 4
            data[offset] = 0; data[offset + 1] = 0; data[offset + 2] = 0
        }
        var edgePixels = Set<Int>()
        for _ in 0..<3 {
            var nextLayer = Set<Int>()
            for index in frontier where !edgePixels.contains(index) {
                edgePixels.insert(index)
                let x = index % width, y = index / width
                for ny in max(0, y - 1)...min(height - 1, y + 1) {
                    for nx in max(0, x - 1)...min(width - 1, x + 1) {
                        let neighbour = ny * width + nx
                        if data[neighbour * 4 + 3] == 255 && white(neighbour, minimum: 200, spread: 32) { nextLayer.insert(neighbour) }
                    }
                }
            }
            frontier = nextLayer
        }
        var edgeCoverage = [Int: Double]()
        for index in edgePixels {
            let offset = index * 4
            let x = index % width, y = index / width
            var foregroundDarkness = 0
            for ny in max(0, y - 3)...min(height - 1, y + 3) {
                for nx in max(0, x - 3)...min(width - 1, x + 3) {
                    let neighbour = (ny * width + nx) * 4
                    if data[neighbour + 3] == 255 {
                        foregroundDarkness = max(foregroundDarkness, 255 - Int(min(data[neighbour], data[neighbour + 1], data[neighbour + 2])))
                    }
                }
            }
            let darkness = 255 - Int(min(data[offset], data[offset + 1], data[offset + 2]))
            if foregroundDarkness > darkness + 3 { edgeCoverage[index] = min(0.98, Double(darkness) / Double(foregroundDarkness)) }
        }
        var seen = [Bool](repeating: false, count: width * height)
        for seed in 0..<(width * height) where data[seed * 4 + 3] > 0 && !seen[seed] {
            var component = [seed], cursor = 0, pale = true
            seen[seed] = true
            while cursor < component.count {
                let index = component[cursor], x = index % width, y = index / width, offset = index * 4
                cursor += 1
                let channels = [Int(data[offset]), Int(data[offset + 1]), Int(data[offset + 2])], alpha = Int(data[offset + 3])
                pale = pale && channels.min()! * 255 >= 230 * alpha && (channels.max()! - channels.min()!) * 255 <= 18 * alpha
                for ny in max(0, y - 1)...min(height - 1, y + 1) {
                    for nx in max(0, x - 1)...min(width - 1, x + 1) {
                        let neighbour = ny * width + nx
                        if !seen[neighbour] && data[neighbour * 4 + 3] > 0 {
                            seen[neighbour] = true; component.append(neighbour)
                        }
                    }
                }
            }
            if pale && component.count <= 16 {
                for index in component { for channel in 0..<4 { data[index * 4 + channel] = 0 } }
            }
        }
        for (index, alpha) in edgeCoverage where data[index * 4 + 3] > 0 {
            let offset = index * 4
            if alpha >= 0.02 {
                for channel in 0..<3 {
                    data[offset + channel] = UInt8(max(0, min(255, (Double(data[offset + channel]) - 255 * (1 - alpha)).rounded())))
                }
                data[offset + 3] = UInt8((alpha * 255).rounded())
            } else {
                data[offset] = 0; data[offset + 1] = 0; data[offset + 2] = 0; data[offset + 3] = 0
            }
        }
        var minX = width, minY = height, maxX = -1, maxY = -1
        for index in 0..<(width * height) where data[index * 4 + 3] > 0 {
            minX = min(minX, index % width); maxX = max(maxX, index % width)
            minY = min(minY, index / width); maxY = max(maxY, index / width)
        }
        guard maxX - minX >= 29, maxY - minY >= 29, let image = context.makeImage() else { return nil }
        let bounds = CGRect(x: minX, y: minY, width: maxX - minX + 1, height: maxY - minY + 1)
        return image.cropping(to: bounds.insetBy(dx: -3, dy: -3).intersection(CGRect(x: 0, y: 0, width: width, height: height)))
    }
}

func colour(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1) -> CGColor { CGColor(red: r, green: g, blue: b, alpha: a) }

func centralInstance(_ labels: [UInt8], width: Int, height: Int, rowBytes: Int) -> Int? {
    var counts = [UInt8: Int]()
    let xs = width * 3 / 10..<width * 7 / 10, ys = height * 3 / 10..<height * 7 / 10
    for y in ys { for x in xs {
        let label = labels[y * rowBytes + x]
        if label > 0 { counts[label, default: 0] += 1 }
    } }
    let ranked = counts.sorted { $0.value > $1.value }
    guard let best = ranked.first, best.value * 5 >= xs.count * ys.count,
            ranked.count == 1 || best.value >= ranked[1].value * 2 else { return nil }
    return Int(best.key)
}

func trimmedForeground(_ source: CGImage) throws -> CGImage {
    let width = source.width, height = source.height
    var pixels = [UInt8](repeating: 0, count: width * height * 4)
    let bounds = pixels.withUnsafeMutableBytes { bytes -> CGRect? in
        guard let context = CGContext(data: bytes.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue) else { return nil }
        context.draw(source, in: CGRect(x: 0, y: 0, width: width, height: height))
        let data = bytes.bindMemory(to: UInt8.self)
        var transparent = 0, transparentBorder = 0, border = 0, foreground = 0
        var minX = width, minY = height, maxX = -1, maxY = -1
        for y in 0..<height { for x in 0..<width {
            let alpha = data[(y * width + x) * 4 + 3]
            if alpha <= 8 { transparent += 1 }
            if alpha >= 247 { foreground += 1 }
            if alpha > 8 { minX = min(minX, x); maxX = max(maxX, x); minY = min(minY, y); maxY = max(maxY, y) }
            if x == 0 || y == 0 || x == width - 1 || y == height - 1 {
                border += 1
                if alpha <= 8 { transparentBorder += 1 }
            }
        } }
        guard foreground > 0, transparent * 50 >= width * height, transparentBorder * 2 >= border,
                maxX - minX >= 29, maxY - minY >= 29 else { return nil }
        let margin = CGFloat(max(3, Int(ceil(Double(max(width, height)) * 0.01))))
        return CGRect(x: minX, y: minY, width: maxX - minX + 1, height: maxY - minY + 1)
            .insetBy(dx: -margin, dy: -margin).intersection(CGRect(x: 0, y: 0, width: width, height: height))
    }
    guard let bounds, let result = source.cropping(to: bounds) else { throw NSError(domain: "Foreground mask lacks verified transparent source background", code: 1) }
    return result
}


do {
    guard [5,6].contains(CommandLine.arguments.count) else { throw NSError(domain: "Usage: product-image SOURCE LOGO NEW_OUTPUT.png BACKGROUND", code: 1) }
    let source = try image(CommandLine.arguments[1])
    let logo = try image(CommandLine.arguments[2])
    let output = CommandLine.arguments[3]
    guard !FileManager.default.fileExists(atPath: output) else { throw NSError(domain: "Output already exists", code: 1) }
    let product: CGImage
    let isolationMethod: String
    let isolation = CommandLine.arguments.count == 6 ? CommandLine.arguments[5] : "auto"
    guard ["auto","vision_refined","vision_center","vision_center_refined"].contains(isolation) else { throw NSError(domain: "Unsupported isolation method", code: 1) }
    if isolation == "auto", let catalogue = whiteCatalogueCutout(source) {
        product = catalogue
        isolationMethod = "border_connected_white_background"
    } else {
        let handler = VNImageRequestHandler(cgImage: source, options: [:])
        let request = VNGenerateForegroundInstanceMaskRequest()
        try handler.perform([request])
        guard let observation = request.results?.first else { throw NSError(domain: "No foreground product found", code: 1) }
        var instances = observation.allInstances
        if isolation.hasPrefix("vision_center") {
            let mask = observation.instanceMask
            guard CVPixelBufferGetPixelFormatType(mask) == kCVPixelFormatType_OneComponent8 else { throw NSError(domain: "Unsupported product instance mask", code: 1) }
            CVPixelBufferLockBaseAddress(mask, .readOnly)
            let labels = Array(UnsafeBufferPointer(start: CVPixelBufferGetBaseAddress(mask)!.assumingMemoryBound(to: UInt8.self), count: CVPixelBufferGetHeight(mask) * CVPixelBufferGetBytesPerRow(mask)))
            let center = centralInstance(labels, width: CVPixelBufferGetWidth(mask), height: CVPixelBufferGetHeight(mask), rowBytes: CVPixelBufferGetBytesPerRow(mask))
            CVPixelBufferUnlockBaseAddress(mask, .readOnly)
            guard let center, instances.contains(center) else { throw NSError(domain: "No unambiguous central product; hold this supplier flyer", code: 1) }
            instances = IndexSet(integer: center)
        } else if instances.count != 1 {
            throw NSError(domain: "Product isolation needs one clear foreground object; hold for review", code: 1)
        }
        let refining = isolation.hasSuffix("refined")
        let fullBuffer = try observation.generateMaskedImage(ofInstances: instances, from: handler, croppedToInstancesExtent: false)
        let fullMask = CIImage(cvPixelBuffer: fullBuffer)
        let foreground = CIContext().createCGImage(fullMask, from: fullMask.extent)
        if refining, !isolation.hasPrefix("vision_center"), let foreground, let guided = whiteCatalogueCutout(source, protecting: foreground) {
            product = guided
            isolationMethod = "vision_guided_white_background"
        } else {
            let originalCutout = fullMask
            let alpha = originalCutout.applyingFilter("CIColorMatrix", parameters: ["inputRVector": CIVector(x: 0,y: 0,z: 0,w: 1), "inputGVector": CIVector(x: 0,y: 0,z: 0,w: 1), "inputBVector": CIVector(x: 0,y: 0,z: 0,w: 1), "inputAVector": CIVector(x: 0,y: 0,z: 0,w: 0), "inputBiasVector": CIVector(x: 0,y: 0,z: 0,w: 1)])
            let refined = alpha.applyingFilter("CIMorphologyMinimum", parameters: ["inputRadius": 1.5]).applyingFilter("CIGaussianBlur", parameters: ["inputRadius": 0.35])
            let refinedCutout = originalCutout.applyingFilter("CIBlendWithMask", parameters: ["inputMaskImage": refined, "inputBackgroundImage": CIImage(color: .clear).cropped(to: originalCutout.extent)]).cropped(to: originalCutout.extent)
            let cutout = refining ? refinedCutout : originalCutout
            guard let masked = CIContext().createCGImage(cutout, from: cutout.extent), masked.width >= 30, masked.height >= 30 else { throw NSError(domain: "Foreground product is too small", code: 1) }
            product = try trimmedForeground(masked)
            isolationMethod = isolation.hasPrefix("vision_center") ? isolation : (refining ? "vision_refined_foreground_mask" : "vision_foreground_mask")
        }
    }
    let cutoutPath = String(output.dropLast(4)) + "-cutout.png"
    guard let context = CGContext(data: nil, width: 1080, height: 1920, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { throw NSError(domain: "Cannot create scene", code: 1) }
    let background = try image(CommandLine.arguments[4])
    let backgroundScale = max(1080 / CGFloat(background.width), 1920 / CGFloat(background.height))
    let backgroundWidth = CGFloat(background.width) * backgroundScale
    let backgroundHeight = CGFloat(background.height) * backgroundScale
    context.interpolationQuality = .high
    context.draw(background, in: CGRect(x: (1080 - backgroundWidth) / 2, y: (1920 - backgroundHeight) / 2, width: backgroundWidth, height: backgroundHeight))
    let scale = min(890 / CGFloat(product.width), 680 / CGFloat(product.height))
    let rect = CGRect(x: (1080 - CGFloat(product.width) * scale) / 2, y: 600, width: CGFloat(product.width) * scale, height: CGFloat(product.height) * scale)
    context.saveGState()
    context.setShadow(offset: .zero, blur: 28, color: colour(0, 0, 0, 0.65))
    context.setFillColor(colour(0, 0, 0, 0.25))
    context.fillEllipse(in: CGRect(x: rect.minX + 30, y: rect.minY - 15, width: rect.width - 60, height: 34))
    context.restoreGState()
    context.interpolationQuality = .high
    context.draw(product, in: rect)
    let logoScale = min(135 / CGFloat(logo.width), 135 / CGFloat(logo.height))
    context.draw(logo, in: CGRect(x: 1080 - 190, y: 70, width: CGFloat(logo.width) * logoScale, height: CGFloat(logo.height) * logoScale))
    guard let scene = context.makeImage() else { throw NSError(domain: "Scene render failed", code: 1) }
    try save(product, cutoutPath)
    try save(scene, output)
    let report: [String: Any] = ["path": output, "cutout": cutoutPath, "width": 1080, "height": 1920, "isolation_method": isolationMethod, "source_width": source.width, "source_height": source.height, "cutout_width": product.width, "cutout_height": product.height, "method": "Exact supplier cut-out and logo over supplied background", "background_source": CommandLine.arguments[4], "image_api_calls": 0, "requires_visual_review": true, "published": false]
    print(String(data: try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys]), encoding: .utf8)!)
} catch {
    FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
    exit(1)
}
