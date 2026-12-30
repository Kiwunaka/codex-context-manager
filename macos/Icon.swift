import AppKit

func render(edge: Int, url: URL) throws {
  guard
    let rep = NSBitmapImageRep(
      bitmapDataPlanes: nil, pixelsWide: edge, pixelsHigh: edge, bitsPerSample: 8,
      samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
      bytesPerRow: 0, bitsPerPixel: 0),
    let ctx = NSGraphicsContext(bitmapImageRep: rep)
  else { throw CocoaError(.fileWriteUnknown) }
  NSGraphicsContext.saveGraphicsState()
  NSGraphicsContext.current = ctx
  ctx.cgContext.scaleBy(x: CGFloat(edge) / 1024, y: CGFloat(edge) / 1024)
  func ink(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat) -> NSColor {
    NSColor(srgbRed: r / 255, green: g / 255, blue: b / 255, alpha: 1)
  }
  let tile = NSBezierPath(
    roundedRect: NSRect(x: 84, y: 84, width: 856, height: 856), xRadius: 198, yRadius: 198)
  NSGradient(starting: ink(45, 54, 93), ending: ink(13, 17, 40))?.draw(in: tile, angle: -70)
  tile.lineWidth = 7
  ink(63, 80, 113).setStroke()
  tile.stroke()
  for (offset, start, end) in [
    (0, ink(137, 105, 252), ink(75, 90, 232)), (145, ink(89, 203, 255), ink(57, 135, 241)),
    (290, ink(132, 255, 229), ink(20, 196, 186)),
  ] {
    let cy = CGFloat(369 + offset)
    let path = NSBezierPath()
    path.move(to: NSPoint(x: 239, y: cy + 22))
    path.line(to: NSPoint(x: 482, y: cy + 146))
    path.curve(
      to: NSPoint(x: 542, y: cy + 146), controlPoint1: NSPoint(x: 502, y: cy + 156),
      controlPoint2: NSPoint(x: 522, y: cy + 156))
    path.line(to: NSPoint(x: 785, y: cy + 22))
    path.curve(
      to: NSPoint(x: 785, y: cy - 22), controlPoint1: NSPoint(x: 806, y: cy + 10),
      controlPoint2: NSPoint(x: 806, y: cy - 10))
    path.line(to: NSPoint(x: 542, y: cy - 146))
    path.curve(
      to: NSPoint(x: 482, y: cy - 146), controlPoint1: NSPoint(x: 522, y: cy - 156),
      controlPoint2: NSPoint(x: 502, y: cy - 156))
    path.line(to: NSPoint(x: 239, y: cy - 22))
    path.curve(
      to: NSPoint(x: 239, y: cy + 22), controlPoint1: NSPoint(x: 218, y: cy - 10),
      controlPoint2: NSPoint(x: 218, y: cy + 10))
    path.close()
    path.lineWidth = 24
    ink(22, 31, 58).setStroke()
    path.stroke()
    NSGradient(starting: start, ending: end)?.draw(in: path, angle: -52)
  }
  let plus = NSBezierPath()
  plus.move(to: NSPoint(x: 434, y: 659))
  plus.line(to: NSPoint(x: 590, y: 659))
  plus.move(to: NSPoint(x: 512, y: 603))
  plus.line(to: NSPoint(x: 512, y: 715))
  plus.lineCapStyle = .round
  plus.lineWidth = 38
  ink(20, 46, 74).setStroke()
  plus.stroke()
  NSGraphicsContext.restoreGraphicsState()
  try rep.representation(using: .png, properties: [:])?.write(to: url)
}
let dir = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
for size in [16, 32, 128, 256, 512] {
  for scale in [1, 2] {
    let suffix = scale == 1 ? "" : "@2x"
    try render(
      edge: size * scale, url: dir.appendingPathComponent("icon_\(size)x\(size)\(suffix).png"))
  }
}
