// Passport photo (35x45 mm, 413x531 px @300 dpi) from a portrait: white background via Vision person
// segmentation, then a crop around the head. Usage:
//   swift research/passport_photo.swift <in.jpg> <out.jpg> <cropX> <cropY> <cropW> <cropH>   (crop in source pixels, top-left origin)
import AppKit
import CoreImage
import Vision

let a = CommandLine.arguments
guard a.count == 7, let img = CIImage(contentsOf: URL(fileURLWithPath: a[1])) else {
    print("usage: passport_photo.swift in out x y w h"); exit(1)
}
let (cx, cy, cw, ch) = (Double(a[3])!, Double(a[4])!, Double(a[5])!, Double(a[6])!)

let req = VNGeneratePersonSegmentationRequest()
req.qualityLevel = .accurate
req.outputPixelFormat = kCVPixelFormatType_OneComponent8
try VNImageRequestHandler(ciImage: img, options: [:]).perform([req])
guard let maskBuf = req.results?.first?.pixelBuffer else { print("no person found"); exit(2) }

// scale the mask to the image, soften the edge a little, composite the person over white
var mask = CIImage(cvPixelBuffer: maskBuf)
mask = mask.transformed(by: CGAffineTransform(scaleX: img.extent.width / mask.extent.width,
                                              y: img.extent.height / mask.extent.height))
mask = mask.applyingGaussianBlur(sigma: 1.2).cropped(to: img.extent)
let white = CIImage(color: .white).cropped(to: img.extent)
let comp = img.applyingFilter("CIBlendWithMask", parameters: [kCIInputBackgroundImageKey: white, kCIInputMaskImageKey: mask])

// CoreImage uses a bottom-left origin
let rect = CGRect(x: cx, y: img.extent.height - cy - ch, width: cw, height: ch)
let out = comp.cropped(to: rect).transformed(by: CGAffineTransform(translationX: -rect.minX, y: -rect.minY))
let scaled = out.transformed(by: CGAffineTransform(scaleX: 413 / cw, y: 531 / ch))

let ctx = CIContext()
guard let cg = ctx.createCGImage(scaled, from: CGRect(x: 0, y: 0, width: 413, height: 531)) else { exit(3) }
let rep = NSBitmapImageRep(cgImage: cg)
rep.size = NSSize(width: 413 * 72 / 300, height: 531 * 72 / 300)  // 300 dpi metadata
try rep.representation(using: .jpeg, properties: [.compressionFactor: 0.95])!.write(to: URL(fileURLWithPath: a[2]))
print("wrote \(a[2]) 413x531")
